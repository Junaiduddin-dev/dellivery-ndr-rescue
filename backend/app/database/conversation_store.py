
import json

from backend.app.database.operation_store import get_connection


def initialize_conversation_table():
    """Create persistent conversation storage."""

    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                awb TEXT PRIMARY KEY,
                state_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def get_conversation(awb: str) -> dict | None:
    """Retrieve a conversation state using its AWB."""

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    initialize_conversation_table()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT state_json
            FROM conversations
            WHERE awb = ?
            """,
            (awb.strip(),),
        ).fetchone()

    if row is None:
        return None

    try:
        state = json.loads(row["state_json"])
    except (json.JSONDecodeError, TypeError):
        raise ValueError("Stored conversation state is invalid.")

    if not isinstance(state, dict):
        raise ValueError("Stored conversation state is invalid.")

    return state


def save_conversation(awb: str, state: dict) -> None:
    """Create or update a conversation state."""

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    if not isinstance(state, dict):
        raise ValueError("Conversation state must be a dictionary.")

    required_fields = {
        "status",
        "intent",
        "step",
        "language",
        "data",
    }

    if not required_fields.issubset(state.keys()):
        raise ValueError("Conversation state is missing required fields.")

    if not isinstance(state["data"], dict):
        raise ValueError("Conversation data must be a dictionary.")

    state_json = json.dumps(
        state,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    initialize_conversation_table()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO conversations (
                awb,
                state_json
            )
            VALUES (?, ?)
            ON CONFLICT(awb)
            DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                awb.strip(),
                state_json,
            ),
        )


def delete_conversation(awb: str) -> None:
    """Delete a conversation after its retention period."""

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    with get_connection() as connection:
        connection.execute(
            """
            DELETE FROM conversations
            WHERE awb = ?
            """,
            (awb.strip(),),
        )
