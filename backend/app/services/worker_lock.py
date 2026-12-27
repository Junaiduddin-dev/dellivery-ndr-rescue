
import sqlite3
import uuid
from contextlib import contextmanager

from backend.app.database.operation_store import get_connection


def initialize_worker_lock_table():
    """Create persistent worker-lock storage."""

    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS worker_locks (
                lock_name TEXT PRIMARY KEY,
                owner_token TEXT NOT NULL,
                acquired_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def acquire_worker_lock(lock_name="reminder_worker"):
    """
    Acquire a lock only if no other worker owns it.

    Returns an owner token when successful, otherwise None.
    """

    initialize_worker_lock_table()
    owner_token = str(uuid.uuid4())

    with get_connection() as connection:
        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute(
                """
                SELECT owner_token
                FROM worker_locks
                WHERE lock_name = ?
                """,
                (lock_name,),
            ).fetchone()

            if existing:
                connection.execute("COMMIT")
                return None

            connection.execute(
                """
                INSERT INTO worker_locks (lock_name, owner_token)
                VALUES (?, ?)
                """,
                (lock_name, owner_token),
            )

            connection.execute("COMMIT")
            return owner_token

        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise


def release_worker_lock(owner_token, lock_name="reminder_worker"):
    """Release a lock only when owned by the caller."""

    if not owner_token:
        return False

    initialize_worker_lock_table()

    with get_connection() as connection:
        result = connection.execute(
            """
            DELETE FROM worker_locks
            WHERE lock_name = ?
              AND owner_token = ?
            """,
            (lock_name, owner_token),
        )

        return result.rowcount == 1


@contextmanager
def reminder_worker_lock():
    """Context manager for exclusive reminder-worker execution."""

    owner_token = acquire_worker_lock()

    if owner_token is None:
        yield False
        return

    try:
        yield True
    finally:
        release_worker_lock(owner_token)
