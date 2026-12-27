
from datetime import datetime, timedelta, timezone

from backend.app.database.operation_store import get_connection


def initialize_whatsapp_session_table():
    """Create persistent WhatsApp verification sessions."""

    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS whatsapp_sessions (
                phone_number TEXT PRIMARY KEY,
                awb TEXT,
                verification_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (verification_status IN ('pending', 'verified')),
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_whatsapp_sessions_awb
            ON whatsapp_sessions (awb)
            """
        )


def create_pending_session(
    phone_number: str,
    ttl_minutes: int = 30,
) -> None:
    """Create or reset a pending WhatsApp verification session."""

    if not isinstance(phone_number, str) or not phone_number.strip():
        raise ValueError("A valid phone number is required.")

    if (
        not isinstance(ttl_minutes, int)
        or isinstance(ttl_minutes, bool)
        or ttl_minutes <= 0
    ):
        raise ValueError("Session expiry must be positive.")

    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=ttl_minutes)
    ).isoformat()

    initialize_whatsapp_session_table()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO whatsapp_sessions (
                phone_number,
                awb,
                verification_status,
                expires_at
            )
            VALUES (?, NULL, 'pending', ?)
            ON CONFLICT(phone_number)
            DO UPDATE SET
                awb = NULL,
                verification_status = 'pending',
                expires_at = excluded.expires_at,
                updated_at = CURRENT_TIMESTAMP
            """,
            (phone_number.strip(), expires_at),
        )


def get_whatsapp_session(phone_number: str) -> dict | None:
    """Retrieve a non-expired WhatsApp session."""

    if not isinstance(phone_number, str) or not phone_number.strip():
        raise ValueError("A valid phone number is required.")

    initialize_whatsapp_session_table()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT phone_number, awb, verification_status,
                   expires_at, created_at, updated_at
            FROM whatsapp_sessions
            WHERE phone_number = ?
            """,
            (phone_number.strip(),),
        ).fetchone()

    if row is None:
        return None

    try:
        expiry = datetime.fromisoformat(row["expires_at"])

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

    except (TypeError, ValueError):
        return None

    if expiry <= datetime.now(timezone.utc):
        delete_whatsapp_session(phone_number)
        return None

    return dict(row)


def set_pending_awb(phone_number: str, awb: str) -> bool:
    """Save AWB while awaiting the customer's delivery pincode."""

    if not isinstance(phone_number, str) or not phone_number.strip():
        raise ValueError("A valid phone number is required.")

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    initialize_whatsapp_session_table()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE whatsapp_sessions
            SET awb = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE phone_number = ?
              AND verification_status = 'pending'
              AND expires_at > ?
            """,
            (
                awb.strip(),
                phone_number.strip(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    return cursor.rowcount == 1


def verify_whatsapp_session(
    phone_number: str,
    awb: str,
) -> bool:
    """
    Mark a pending session verified.

    The caller must independently validate the shipment pincode.
    Supports pending sessions where the AWB has not yet been stored.
    """

    if not isinstance(phone_number, str) or not phone_number.strip():
        raise ValueError("A valid phone number is required.")

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    initialize_whatsapp_session_table()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE whatsapp_sessions
            SET awb = ?,
                verification_status = 'verified',
                updated_at = CURRENT_TIMESTAMP
            WHERE phone_number = ?
              AND verification_status = 'pending'
              AND (awb IS NULL OR awb = ?)
              AND expires_at > ?
            """,
            (
                awb.strip(),
                phone_number.strip(),
                awb.strip(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    return cursor.rowcount == 1


def get_verified_phone_for_awb(awb: str) -> str | None:
    """Return the unique active verified WhatsApp number for an AWB."""

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    initialize_whatsapp_session_table()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT phone_number
            FROM whatsapp_sessions
            WHERE awb = ?
              AND verification_status = 'verified'
              AND expires_at > ?
            """,
            (
                awb.strip(),
                datetime.now(timezone.utc).isoformat(),
            ),
        ).fetchall()

    if not rows:
        return None

    if len(rows) > 1:
        raise ValueError(
            "Multiple verified WhatsApp recipients exist for this AWB."
        )

    return rows[0]["phone_number"]


def delete_whatsapp_session(phone_number: str) -> None:
    """Delete a WhatsApp session."""

    if not isinstance(phone_number, str) or not phone_number.strip():
        raise ValueError("A valid phone number is required.")

    with get_connection() as connection:
        connection.execute(
            """
            DELETE FROM whatsapp_sessions
            WHERE phone_number = ?
            """,
            (phone_number.strip(),),
        )
