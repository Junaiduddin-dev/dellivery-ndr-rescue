
from datetime import datetime, timezone

from backend.app.database.operation_store import get_connection


ALLOWED_SOURCES = {"conversation", "operation", "system"}


def record_shipment_event(
    awb: str,
    source: str,
    event: str,
    status: str | None = None,
    summary: str | None = None,
) -> int:
    """
    Store a sanitized shipment event.

    Never pass raw customer messages, phone numbers, or addresses here.
    """

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    if source not in ALLOWED_SOURCES:
        raise ValueError("Invalid event source.")

    if not isinstance(event, str) or not event.strip():
        raise ValueError("Event name is required.")

    if summary is not None and not isinstance(summary, str):
        raise ValueError("Summary must be text.")

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO shipment_events (
                awb,
                source,
                event,
                status,
                summary,
                timestamp
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                awb.strip(),
                source,
                event.strip().upper()[:80],
                status.strip().upper()[:40] if status else None,
                summary.strip()[:160] if summary else None,
                timestamp,
            ),
        )

        return cursor.lastrowid


def get_shipment_events(awb: str) -> list[dict]:
    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT source, event, status, summary, timestamp
            FROM shipment_events
            WHERE awb = ?
            ORDER BY timestamp ASC, id ASC
            """,
            (awb.strip(),),
        ).fetchall()

    return [
        {
            "source": row["source"],
            "event": row["event"],
            "status": row["status"],
            "summary": row["summary"],
            "timestamp": row["timestamp"],
        }
        for row in rows
    ]
