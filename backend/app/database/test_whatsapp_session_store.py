import pytest

from backend.app.database import operation_store
from backend.app.database import whatsapp_session_store as store


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        tmp_path / "test.db",
    )


def test_create_pending_session(isolated_database):
    store.create_pending_session("+919999999999")

    session = store.get_whatsapp_session("+919999999999")

    assert session is not None
    assert session["verification_status"] == "pending"
    assert session["awb"] is None


def test_verify_pending_session(isolated_database):
    store.create_pending_session("+919999999999")

    result = store.verify_whatsapp_session(
        "+919999999999",
        "TEST001",
    )

    assert result is True

    session = store.get_whatsapp_session("+919999999999")

    assert session["verification_status"] == "verified"
    assert session["awb"] == "TEST001"


def test_unknown_session_cannot_be_verified(isolated_database):
    result = store.verify_whatsapp_session(
        "+919999999999",
        "TEST001",
    )

    assert result is False


def test_verified_session_cannot_be_reassigned(isolated_database):
    store.create_pending_session("+919999999999")

    assert store.verify_whatsapp_session(
        "+919999999999",
        "TEST001",
    )

    assert not store.verify_whatsapp_session(
        "+919999999999",
        "TEST002",
    )

    session = store.get_whatsapp_session("+919999999999")

    assert session["awb"] == "TEST001"


def test_delete_session(isolated_database):
    store.create_pending_session("+919999999999")

    store.delete_whatsapp_session("+919999999999")

    assert store.get_whatsapp_session("+919999999999") is None


def test_invalid_phone_number():
    with pytest.raises(ValueError):
        store.create_pending_session("")


def test_invalid_awb(isolated_database):
    store.create_pending_session("+919999999999")

    with pytest.raises(ValueError):
        store.verify_whatsapp_session("+919999999999", "")
