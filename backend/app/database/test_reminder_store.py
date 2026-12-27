
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.database import operation_store
from backend.app.database.operation_store import get_connection
from backend.app.database.reminder_store import (
    initialize_reminder_table,
    schedule_reminder,
    cancel_reminder,
    get_reminder,
    claim_due_reminders,
    reserve_reminder_for_sending,
    mark_reminder_sent,
    recover_stale_claims,
    begin_reply_processing,
    finish_reply_processing,
    abort_reply_processing,
)


@pytest.fixture(autouse=True)
def temporary_reminder_database(tmp_path, monkeypatch):
    database_path = tmp_path / "test_reminder_operations.db"
    monkeypatch.setattr(operation_store, "DATABASE_PATH", database_path)
    initialize_reminder_table()


def unique_awb():
    return f"TEST-REMINDER-{uuid.uuid4().hex}"


def due_time():
    return (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    ).isoformat()


def test_schedule_reminder():
    initialize_reminder_table()
    awb = unique_awb()
    due_at = (
        datetime.now(timezone.utc) + timedelta(minutes=30)
    ).isoformat()

    schedule_reminder(awb, due_at)

    reminder = get_reminder(awb)
    assert reminder is not None
    assert reminder["status"] == "pending"
    assert reminder["due_at"] == due_at

    cancel_reminder(awb)


def test_cancel_reminder():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert cancel_reminder(awb) is True
    assert get_reminder(awb)["status"] == "cancelled"


def test_reschedule_reminder():
    initialize_reminder_table()
    awb = unique_awb()

    first_due = (
        datetime.now(timezone.utc) + timedelta(minutes=30)
    ).isoformat()
    second_due = (
        datetime.now(timezone.utc) + timedelta(minutes=45)
    ).isoformat()

    schedule_reminder(awb, first_due)
    schedule_reminder(awb, second_due)

    reminder = get_reminder(awb)
    assert reminder["due_at"] == second_due
    assert reminder["status"] == "pending"

    cancel_reminder(awb)


def test_cancelled_reminder_cannot_be_scheduled_again():
    initialize_reminder_table()
    awb = unique_awb()

    first_due = (
        datetime.now(timezone.utc) + timedelta(minutes=30)
    ).isoformat()
    second_due = (
        datetime.now(timezone.utc) + timedelta(minutes=60)
    ).isoformat()

    schedule_reminder(awb, first_due)
    cancel_reminder(awb)
    schedule_reminder(awb, second_due)

    reminder = get_reminder(awb)
    assert reminder["status"] == "cancelled"
    assert reminder["due_at"] == first_due


def test_claim_due_reminder():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())

    claimed = claim_due_reminders()

    assert awb in claimed
    assert get_reminder(awb)["status"] == "claimed"


def test_reserve_reminder_for_sending():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()

    assert reserve_reminder_for_sending(awb) is True
    assert get_reminder(awb)["status"] == "sending"

    assert reserve_reminder_for_sending(awb) is False


def test_cancel_cannot_override_sending():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()
    assert reserve_reminder_for_sending(awb) is True

    assert cancel_reminder(awb) is False
    assert get_reminder(awb)["status"] == "sending"


def test_mark_reminder_sent():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()
    assert reserve_reminder_for_sending(awb) is True

    assert mark_reminder_sent(awb) is True
    assert get_reminder(awb)["status"] == "sent"
    assert mark_reminder_sent(awb) is False


def test_recover_stale_claim():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()

    with get_connection() as connection:
        connection.execute(
            """
            UPDATE conversation_reminders
            SET updated_at = ?
            WHERE awb = ?
            """,
            ("2020-01-01 00:00:00", awb),
        )

    recovered = recover_stale_claims(timeout_minutes=10)

    assert recovered >= 1
    assert get_reminder(awb)["status"] == "pending"

    cancel_reminder(awb)


def test_fresh_claim_is_not_recovered():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()

    recovered = recover_stale_claims(timeout_minutes=10)

    assert recovered == 0
    assert get_reminder(awb)["status"] == "claimed"

    cancel_reminder(awb)


def test_stale_sending_is_cancelled():
    initialize_reminder_table()
    awb = unique_awb()

    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()
    assert reserve_reminder_for_sending(awb) is True

    with get_connection() as connection:
        connection.execute(
            """
            UPDATE conversation_reminders
            SET updated_at = ?
            WHERE awb = ?
            """,
            ("2020-01-01 00:00:00", awb),
        )

    recovered = recover_stale_claims(timeout_minutes=10)

    assert recovered == 1
    assert get_reminder(awb)["status"] == "cancelled"


def test_recovery_timeout_must_be_positive():
    with pytest.raises(ValueError):
        recover_stale_claims(timeout_minutes=0)


def test_recovery_rejects_boolean_timeout():
    with pytest.raises(ValueError):
        recover_stale_claims(timeout_minutes=True)


def test_concurrent_reply_processing_has_one_owner():
    awb = unique_awb()
    schedule_reminder(awb, due_time())

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(lambda _: begin_reply_processing(awb), range(8))
        )

    assert sum(results) == 1
    # Reply ownership is held in conversation_reply_locks; the reminder
    # row keeps its previous state while the lock is active.
    assert get_reminder(awb)["status"] == "pending"


def test_worker_claim_cannot_use_processing_reminder():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert begin_reply_processing(awb) is True

    assert awb not in claim_due_reminders()
    # Reply ownership is held in conversation_reply_locks; the reminder
    # row keeps its previous state while the lock is active.
    assert get_reminder(awb)["status"] == "pending"


def test_failed_reply_processing_restores_original_pending_deadline():
    awb = unique_awb()
    original_due = due_time()

    schedule_reminder(awb, original_due)
    assert begin_reply_processing(awb) is True

    assert abort_reply_processing(awb) is True

    reminder = get_reminder(awb)

    assert reminder["status"] == "pending"
    assert reminder["due_at"] == original_due


def test_finish_reply_processing_resets_active_reminder():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert begin_reply_processing(awb) is True

    new_due = (
        datetime.now(timezone.utc) + timedelta(minutes=30)
    ).isoformat()
    assert finish_reply_processing(awb, active=True, due_at=new_due) is True
    assert get_reminder(awb)["status"] == "pending"
    assert get_reminder(awb)["due_at"] == new_due



def test_worker_cannot_reserve_after_reply_lock_wins():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()

    assert begin_reply_processing(awb) is True
    assert reserve_reminder_for_sending(awb) is False
    assert get_reminder(awb)["status"] == "claimed"

    assert finish_reply_processing(
        awb,
        active=True,
        due_at=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(),
    ) is True
    assert get_reminder(awb)["status"] == "pending"


def test_reply_lock_can_be_acquired_after_reminder_is_sent_without_resending():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()
    assert reserve_reminder_for_sending(awb) is True
    assert mark_reminder_sent(awb) is True

    assert begin_reply_processing(awb) is True
    assert finish_reply_processing(
        awb,
        active=True,
        due_at=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(),
    ) is True
    assert get_reminder(awb)["status"] == "sent"


def test_reply_lock_can_be_acquired_while_reminder_is_sending_but_send_is_not_rolled_back():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()
    assert reserve_reminder_for_sending(awb) is True

    assert begin_reply_processing(awb) is True
    assert finish_reply_processing(
        awb,
        active=True,
        due_at=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(),
    ) is True
    assert get_reminder(awb)["status"] == "sending"


def test_abort_restores_original_pending_deadline():
    awb = unique_awb()
    original_due = due_time()
    schedule_reminder(awb, original_due)
    assert begin_reply_processing(awb) is True
    assert abort_reply_processing(awb) is True

    reminder = get_reminder(awb)
    assert reminder["status"] == "pending"
    assert reminder["due_at"] == original_due


def test_abort_does_not_change_already_sending_reminder():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert awb in claim_due_reminders()
    assert reserve_reminder_for_sending(awb) is True
    assert begin_reply_processing(awb) is True

    assert abort_reply_processing(awb) is True
    assert get_reminder(awb)["status"] == "sending"


def test_reply_lock_is_not_expired_by_short_claim_recovery_timeout():
    awb = unique_awb()
    schedule_reminder(awb, due_time())
    assert begin_reply_processing(awb) is True

    with get_connection() as connection:
        connection.execute(
            "UPDATE conversation_reply_locks SET acquired_at = ? WHERE awb = ?",
            ((datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(), awb),
        )

    recover_stale_claims(timeout_minutes=10)

    with get_connection() as connection:
        lock = connection.execute(
            "SELECT awb FROM conversation_reply_locks WHERE awb = ?", (awb,)
        ).fetchone()

    assert lock is not None
    assert awb not in claim_due_reminders()
    assert abort_reply_processing(awb) is True
