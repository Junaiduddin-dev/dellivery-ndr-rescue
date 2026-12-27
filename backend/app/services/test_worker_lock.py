
from backend.app.services.worker_lock import (
    acquire_worker_lock,
    release_worker_lock,
    reminder_worker_lock,
)


def test_worker_lock_can_be_acquired():
    token = acquire_worker_lock()

    assert token is not None
    assert release_worker_lock(token) is True


def test_second_worker_cannot_acquire_existing_lock():
    first_token = acquire_worker_lock()

    try:
        assert first_token is not None
        assert acquire_worker_lock() is None

    finally:
        if first_token:
            release_worker_lock(first_token)


def test_only_owner_can_release_lock():
    first_token = acquire_worker_lock()

    try:
        assert first_token is not None
        assert release_worker_lock("invalid-token") is False
        assert acquire_worker_lock() is None

    finally:
        if first_token:
            release_worker_lock(first_token)


def test_context_manager_releases_lock():
    with reminder_worker_lock() as acquired:
        assert acquired is True
        assert acquire_worker_lock() is None

    # Verify another worker can acquire the released lock.
    token = acquire_worker_lock()

    assert token is not None
    assert release_worker_lock(token) is True
