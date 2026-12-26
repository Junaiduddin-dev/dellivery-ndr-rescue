
import backend.app.database.conversation_store as store


def test_save_and_retrieve_conversation(tmp_path, monkeypatch):
    from backend.app.database import operation_store

    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        tmp_path / "test.db",
    )

    state = {
        "status": "active",
        "intent": "reschedule",
        "step": "awaiting_date",
        "language": "english",
        "data": {},
    }

    store.save_conversation("TEST001", state)

    retrieved = store.get_conversation("TEST001")

    assert retrieved == state


def test_update_existing_conversation(tmp_path, monkeypatch):
    from backend.app.database import operation_store

    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        tmp_path / "test.db",
    )

    first_state = {
        "status": "active",
        "intent": None,
        "step": None,
        "language": "english",
        "data": {},
    }

    second_state = {
        "status": "active",
        "intent": "reschedule",
        "step": "awaiting_date",
        "language": "english",
        "data": {},
    }

    store.save_conversation("TEST002", first_state)
    store.save_conversation("TEST002", second_state)

    assert store.get_conversation("TEST002") == second_state


def test_missing_conversation_returns_none(tmp_path, monkeypatch):
    from backend.app.database import operation_store

    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        tmp_path / "test.db",
    )

    assert store.get_conversation("UNKNOWN") is None


def test_delete_conversation(tmp_path, monkeypatch):
    from backend.app.database import operation_store

    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        tmp_path / "test.db",
    )

    state = {
        "status": "active",
        "intent": None,
        "step": None,
        "language": "english",
        "data": {},
    }

    store.save_conversation("TEST003", state)
    store.delete_conversation("TEST003")

    assert store.get_conversation("TEST003") is None
