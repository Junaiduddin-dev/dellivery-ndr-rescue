
from concurrent.futures import ThreadPoolExecutor

import pytest

import backend.app.database.operation_store as store


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    """Give every test its own isolated SQLite database."""
    database_path = tmp_path / "test_operations.db"

    monkeypatch.setattr(
        store,
        "DATABASE_PATH",
        database_path,
    )

    store.initialize_database()

    return database_path


@pytest.fixture
def address_payload():
    return {
        "line1": "House 12, Main Road",
        "landmark": "Near City Park",
        "city": "Hyderabad",
        "pincode": "500001",
    }


def test_first_operation_claim(test_database, address_payload):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    result = store.claim_operation(
        key,
        "address_update",
    )

    assert result["claimed"] is True
    assert result["status"] == "in_progress"


def test_duplicate_operation_claim_blocked(
    test_database,
    address_payload,
):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    first = store.claim_operation(key, "address_update")
    second = store.claim_operation(key, "address_update")

    assert first["claimed"] is True
    assert second["claimed"] is False
    assert second["status"] == "in_progress"


def test_success_status_persisted(test_database, address_payload):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    store.claim_operation(key, "address_update")

    store.update_operation(
        key,
        "succeeded",
        {"status": "success"},
    )

    saved = store.get_operation(key)

    assert saved is not None
    assert saved["status"] == "succeeded"
    assert saved["result"] == {"status": "success"}


def test_completed_operation_cannot_be_repeated(
    test_database,
    address_payload,
):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    store.claim_operation(key, "address_update")

    store.update_operation(
        key,
        "succeeded",
        {"status": "success"},
    )

    repeated = store.claim_operation(
        key,
        "address_update",
    )

    assert repeated["claimed"] is False
    assert repeated["status"] == "succeeded"


def test_different_payload_creates_different_key(
    test_database,
    address_payload,
):
    first_key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    changed_payload = {
        **address_payload,
        "pincode": "500002",
    }

    second_key = store.create_operation_key(
        "TEST123",
        "address_update",
        changed_payload,
    )

    assert first_key != second_key


def test_operation_survives_database_reinitialization(
    test_database,
    address_payload,
):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    store.claim_operation(key, "address_update")

    store.update_operation(
        key,
        "succeeded",
        {"status": "success"},
    )

    # Simulate reopening the database after an application restart.
    store.initialize_database()

    saved = store.get_operation(key)

    assert saved is not None
    assert saved["status"] == "succeeded"


def test_concurrent_claims_allow_only_one_winner(
    test_database,
    address_payload,
):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    def attempt_claim():
        return store.claim_operation(
            key,
            "address_update",
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(
                lambda _: attempt_claim(),
                range(8),
            )
        )

    successful_claims = sum(
        1 for result in results if result["claimed"]
    )

    assert successful_claims == 1


def test_operation_key_cannot_be_reused_for_another_action(
    test_database,
    address_payload,
):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    store.claim_operation(key, "address_update")

    with pytest.raises(ValueError):
        store.claim_operation(key, "reattempt")


def test_operation_key_does_not_expose_address(
    test_database,
    address_payload,
):
    key = store.create_operation_key(
        "TEST123",
        "address_update",
        address_payload,
    )

    assert address_payload["line1"] not in key
    assert address_payload["landmark"] not in key
    assert address_payload["pincode"] not in key
