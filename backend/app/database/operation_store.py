
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


DATABASE_PATH = Path("data/operations.db")


@contextmanager
def get_connection():
    """Open a SQLite connection and always close it."""

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=10,
        isolation_level=None,
    )

    connection.row_factory = sqlite3.Row

    try:
        yield connection
    finally:
        connection.close()


def initialize_database():
    """Create the required database tables and indexes."""

    with get_connection() as connection:

        # Persistent idempotency records
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS operations (
                operation_key TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                status TEXT NOT NULL,
                result_json TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        # Persistent shipment timeline events
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS shipment_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                awb TEXT NOT NULL,
                source TEXT NOT NULL,
                event TEXT NOT NULL,
                status TEXT,
                summary TEXT,
                timestamp TEXT NOT NULL
            )
            """
        )

        # Faster shipment timeline retrieval
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
            idx_shipment_events_awb_timestamp
            ON shipment_events (awb, timestamp)
            """
        )


def create_operation_key(
    awb: str,
    action: str,
    payload: dict,
) -> str:
    """
    Generate a deterministic operation key.

    The key contains a SHA-256 hash, not the raw address.
    """

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    if not isinstance(action, str) or not action.strip():
        raise ValueError("An action is required.")

    if not isinstance(payload, dict):
        raise ValueError("Payload must be a dictionary.")

    normalized_payload = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    )

    raw_value = (
        f"{awb.strip()}|"
        f"{action.strip()}|"
        f"{normalized_payload}"
    )

    return hashlib.sha256(
        raw_value.encode("utf-8")
    ).hexdigest()


def claim_operation(
    operation_key: str,
    action: str,
) -> dict:
    """
    Atomically claim an operation.

    Only the first request can claim it.
    Existing operations are never automatically repeated.
    """

    if not operation_key or not isinstance(operation_key, str):
        raise ValueError("A valid operation key is required.")

    if not action or not isinstance(action, str):
        raise ValueError("A valid action is required.")

    initialize_database()

    with get_connection() as connection:

        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute(
                """
                SELECT operation_key, action, status, result_json
                FROM operations
                WHERE operation_key = ?
                """,
                (operation_key,),
            ).fetchone()

            if existing:

                # Prevent reuse of the same key for a different action.
                if existing["action"] != action:
                    raise ValueError(
                        "Operation key already belongs to another action."
                    )

                connection.execute("COMMIT")

                return {
                    "claimed": False,
                    "status": existing["status"],
                    "result": (
                        json.loads(existing["result_json"])
                        if existing["result_json"]
                        else None
                    ),
                }

            connection.execute(
                """
                INSERT INTO operations (
                    operation_key,
                    action,
                    status
                )
                VALUES (?, ?, 'in_progress')
                """,
                (operation_key, action),
            )

            connection.execute("COMMIT")

            return {
                "claimed": True,
                "status": "in_progress",
                "result": None,
            }

        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")

            raise


def update_operation(
    operation_key: str,
    status: str,
    result: dict | None = None,
):
    """Update the status of an existing operation."""

    allowed_statuses = {
        "in_progress",
        "succeeded",
        "failed",
        "uncertain",
    }

    if status not in allowed_statuses:
        raise ValueError("Invalid operation status.")

    if not isinstance(operation_key, str) or not operation_key.strip():
        raise ValueError("A valid operation key is required.")

    result_json = None

    if result is not None:
        result_json = json.dumps(
            result,
            separators=(",", ":"),
        )

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE operations
            SET status = ?,
                result_json = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE operation_key = ?
            """,
            (
                status,
                result_json,
                operation_key,
            ),
        )

        if cursor.rowcount == 0:
            raise ValueError("Operation record was not found.")


def get_operation(operation_key: str) -> dict | None:
    """Retrieve a previously recorded operation."""

    if not isinstance(operation_key, str) or not operation_key.strip():
        raise ValueError("A valid operation key is required.")

    initialize_database()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT operation_key, action, status, result_json
            FROM operations
            WHERE operation_key = ?
            """,
            (operation_key,),
        ).fetchone()

    if not row:
        return None

    return {
        "operation_key": row["operation_key"],
        "action": row["action"],
        "status": row["status"],
        "result": (
            json.loads(row["result_json"])
            if row["result_json"]
            else None
        ),
    }
