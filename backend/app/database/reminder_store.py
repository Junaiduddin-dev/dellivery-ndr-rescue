from datetime import datetime, timedelta, timezone

from backend.app.database.operation_store import get_connection

REPLY_LOCK_TIMEOUT_MINUTES = 30


def _utc_now():
    return datetime.now(timezone.utc)


def _validate_awb(awb: str) -> str:
    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")
    return awb.strip()


def initialize_reminder_table():
    """Create reminder storage and the independent customer-reply lock table."""
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversation_reminders (
                awb TEXT PRIMARY KEY,
                due_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN (
                        'pending', 'claimed', 'processing',
                        'sending', 'sent', 'cancelled'
                    )),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_reminders_due
            ON conversation_reminders(status, due_at)
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversation_reply_locks (
                awb TEXT PRIMARY KEY,
                previous_status TEXT,
                previous_due_at TEXT,
                acquired_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_reply_locks_acquired
            ON conversation_reply_locks(acquired_at)
        """)


def schedule_reminder(awb: str, due_at: str):
    """Create or reset a reminder only while it is pending."""
    awb = _validate_awb(awb)
    if not isinstance(due_at, str) or not due_at.strip():
        raise ValueError("A valid reminder time is required.")
    initialize_reminder_table()
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO conversation_reminders (awb, due_at, status)
            VALUES (?, ?, 'pending')
            ON CONFLICT(awb) DO UPDATE SET
                due_at = excluded.due_at,
                updated_at = CURRENT_TIMESTAMP
            WHERE conversation_reminders.status = 'pending'
        """, (awb, due_at.strip()))


def cancel_reminder(awb: str):
    """Cancel reminders that have not entered outbound sending."""
    awb = _validate_awb(awb)
    initialize_reminder_table()
    with get_connection() as connection:
        result = connection.execute("""
            UPDATE conversation_reminders
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE awb = ? AND status IN ('pending', 'claimed', 'processing')
        """, (awb,))
        return result.rowcount == 1


def get_reminder(awb: str):
    """Retrieve reminder information."""
    awb = _validate_awb(awb)
    initialize_reminder_table()
    with get_connection() as connection:
        row = connection.execute("""
            SELECT awb, due_at, status, updated_at
            FROM conversation_reminders WHERE awb = ?
        """, (awb,)).fetchone()
    return dict(row) if row else None


def begin_reply_processing(awb: str) -> bool:
    """
    Acquire an AWB-level reply lock atomically.

    The lock is independent of reminder status, so customers can still reply
    after a reminder is sent/cancelled. Worker claim and send reservation both
    check this lock inside their own SQLite write transaction.
    """
    awb = _validate_awb(awb)
    initialize_reminder_table()
    now = _utc_now()
    cutoff = (now - timedelta(minutes=REPLY_LOCK_TIMEOUT_MINUTES)).isoformat()
    with get_connection() as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            # Expire abandoned reply locks. The 30-minute lease is deliberately
            # longer than ordinary TMS/conversation processing.
            connection.execute(
                "DELETE FROM conversation_reply_locks WHERE acquired_at <= ?",
                (cutoff,),
            )
            existing_lock = connection.execute(
                "SELECT awb FROM conversation_reply_locks WHERE awb = ?",
                (awb,),
            ).fetchone()
            if existing_lock:
                connection.execute("COMMIT")
                return False

            reminder = connection.execute("""
                SELECT status, due_at FROM conversation_reminders WHERE awb = ?
            """, (awb,)).fetchone()

            connection.execute("""
                INSERT INTO conversation_reply_locks
                    (awb, previous_status, previous_due_at, acquired_at)
                VALUES (?, ?, ?, ?)
            """, (
                awb,
                reminder["status"] if reminder else None,
                reminder["due_at"] if reminder else None,
                now.isoformat(),
            ))
            connection.execute("COMMIT")
            return True
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def finish_reply_processing(awb: str, active: bool, due_at: str) -> bool:
    """Atomically finalize reminder state and release the reply lock."""
    awb = _validate_awb(awb)
    if not isinstance(due_at, str) or not due_at.strip():
        raise ValueError("A valid reminder time is required.")
    initialize_reminder_table()
    with get_connection() as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            lock = connection.execute("""
                SELECT previous_status, previous_due_at
                FROM conversation_reply_locks WHERE awb = ?
            """, (awb,)).fetchone()
            if lock is None:
                connection.execute("COMMIT")
                return False

            reminder = connection.execute("""
                SELECT status FROM conversation_reminders WHERE awb = ?
            """, (awb,)).fetchone()

            # A reminder already sending/sent/cancelled is terminal for the
            # one-time reminder policy; never turn it into a second reminder.
            current_status = reminder["status"] if reminder else None
            if current_status not in {"sending", "sent", "cancelled"}:
                if active:
                    if reminder is None:
                        connection.execute("""
                            INSERT INTO conversation_reminders (awb, due_at, status)
                            VALUES (?, ?, 'pending')
                        """, (awb, due_at.strip()))
                    else:
                        connection.execute("""
                            UPDATE conversation_reminders
                            SET status = 'pending', due_at = ?,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE awb = ?
                        """, (due_at.strip(), awb))
                elif reminder is not None:
                    connection.execute("""
                        UPDATE conversation_reminders
                        SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
                        WHERE awb = ?
                    """, (awb,))

            connection.execute(
                "DELETE FROM conversation_reply_locks WHERE awb = ?", (awb,)
            )
            connection.execute("COMMIT")
            return True
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def abort_reply_processing(awb: str) -> bool:
    """Release a failed reply lock and restore its prior reminder safely."""
    awb = _validate_awb(awb)
    initialize_reminder_table()
    with get_connection() as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            lock = connection.execute("""
                SELECT previous_status, previous_due_at
                FROM conversation_reply_locks WHERE awb = ?
            """, (awb,)).fetchone()
            if lock is None:
                connection.execute("COMMIT")
                return False

            previous_status = lock["previous_status"]
            previous_due_at = lock["previous_due_at"]
            current = connection.execute("""
                SELECT status FROM conversation_reminders WHERE awb = ?
            """, (awb,)).fetchone()

            # Restore only non-terminal states. A send that already won the
            # race must not be rolled back or retried.
            if current and current["status"] not in {"sending", "sent", "cancelled"}:
                if previous_status in {"pending", "claimed", "processing"}:
                    connection.execute("""
                        UPDATE conversation_reminders
                        SET status = 'pending', due_at = ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE awb = ?
                    """, (previous_due_at or _utc_now().isoformat(), awb))

            connection.execute(
                "DELETE FROM conversation_reply_locks WHERE awb = ?", (awb,)
            )
            connection.execute("COMMIT")
            return True
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def recover_stale_claims(timeout_minutes: int = 10):
    """
    Recover abandoned claims and stale reply locks.

    Uncertain 'sending' attempts are cancelled, never retried automatically.
    """
    if (
        not isinstance(timeout_minutes, int)
        or isinstance(timeout_minutes, bool)
        or timeout_minutes < 1
    ):
        raise ValueError("Timeout must be a positive integer.")
    initialize_reminder_table()
    cutoff = (_utc_now() - timedelta(minutes=timeout_minutes)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    # Reply processing has its own 30-minute lease; do not expire it using
    # the shorter reminder-claim recovery timeout.
    lock_cutoff = (
        _utc_now() - timedelta(minutes=REPLY_LOCK_TIMEOUT_MINUTES)
    ).isoformat()
    with get_connection() as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            result = connection.execute("""
                UPDATE conversation_reminders
                SET status = CASE
                    WHEN status = 'sending' THEN 'cancelled'
                    ELSE 'pending'
                END,
                updated_at = CURRENT_TIMESTAMP
                WHERE status IN ('claimed', 'processing', 'sending')
                  AND updated_at <= ?
            """, (cutoff,))
            connection.execute("""
                DELETE FROM conversation_reply_locks WHERE acquired_at <= ?
            """, (lock_cutoff,))
            count = result.rowcount
            connection.execute("COMMIT")
            return count
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def claim_due_reminders(limit: int = 50):
    """Atomically claim due reminders only when no reply is being processed."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("Limit must be a positive integer.")
    initialize_reminder_table()
    now = _utc_now().isoformat()
    claimed = []
    with get_connection() as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute("""
                SELECT r.awb
                FROM conversation_reminders AS r
                WHERE r.status = 'pending'
                  AND r.due_at <= ?
                  AND NOT EXISTS (
                      SELECT 1 FROM conversation_reply_locks AS l
                      WHERE l.awb = r.awb
                  )
                ORDER BY r.due_at
                LIMIT ?
            """, (now, limit)).fetchall()
            for row in rows:
                awb = row["awb"]
                result = connection.execute("""
                    UPDATE conversation_reminders
                    SET status = 'claimed', updated_at = CURRENT_TIMESTAMP
                    WHERE awb = ? AND status = 'pending'
                      AND NOT EXISTS (
                          SELECT 1 FROM conversation_reply_locks
                          WHERE conversation_reply_locks.awb = ?
                      )
                """, (awb, awb))
                if result.rowcount == 1:
                    claimed.append(awb)
            connection.execute("COMMIT")
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
    return claimed


def reserve_reminder_for_sending(awb: str):
    """Reserve a claimed reminder only if no customer reply lock exists."""
    awb = _validate_awb(awb)
    initialize_reminder_table()
    with get_connection() as connection:
        result = connection.execute("""
            UPDATE conversation_reminders
            SET status = 'sending', updated_at = CURRENT_TIMESTAMP
            WHERE awb = ? AND status = 'claimed'
              AND NOT EXISTS (
                  SELECT 1 FROM conversation_reply_locks
                  WHERE conversation_reply_locks.awb = ?
              )
        """, (awb, awb))
        return result.rowcount == 1


def mark_reminder_sent(awb: str):
    """Mark a reserved reminder as successfully delivered."""
    awb = _validate_awb(awb)
    initialize_reminder_table()
    with get_connection() as connection:
        result = connection.execute("""
            UPDATE conversation_reminders
            SET status = 'sent', updated_at = CURRENT_TIMESTAMP
            WHERE awb = ? AND status = 'sending'
        """, (awb,))
        return result.rowcount == 1


def fail_reminder_delivery(awb: str):
    """Cancel an uncertain outbound attempt to avoid duplicate delivery."""
    awb = _validate_awb(awb)
    initialize_reminder_table()
    with get_connection() as connection:
        result = connection.execute("""
            UPDATE conversation_reminders
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE awb = ? AND status IN ('claimed', 'processing', 'sending')
        """, (awb,))
        return result.rowcount == 1
