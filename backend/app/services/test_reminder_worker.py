
import pytest

from backend.app.services import reminder_worker


class FakeAdapter:
    def __init__(self, result=True):
        self.result = result
        self.messages = []

    async def send_reminder(self, awb: str, language: str) -> bool:
        self.messages.append({
            "awb": awb,
            "language": language,
        })
        return self.result


@pytest.mark.asyncio
async def test_active_conversation_receives_reminder(monkeypatch):
    adapter = FakeAdapter()

    monkeypatch.setattr(
        reminder_worker,
        "claim_due_reminders",
        lambda limit: ["TEST-AWB-001"],
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_reminder",
        lambda awb: {"status": "claimed"},
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_conversation",
        lambda awb: {
            "status": "active",
            "language": "hindi",
        },
    )
    monkeypatch.setattr(
        reminder_worker,
        "reserve_reminder_for_sending",
        lambda awb: True,
    )
    monkeypatch.setattr(
        reminder_worker,
        "mark_reminder_sent",
        lambda awb: True,
    )

    result = await reminder_worker.process_due_reminders(adapter)

    assert result["sent"] == 1
    assert result["failed"] == 0
    assert adapter.messages[0]["language"] == "hindi"


@pytest.mark.asyncio
async def test_closed_conversation_is_cancelled(monkeypatch):
    adapter = FakeAdapter()
    cancelled = []

    monkeypatch.setattr(
        reminder_worker,
        "claim_due_reminders",
        lambda limit: ["TEST-AWB-002"],
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_reminder",
        lambda awb: {"status": "claimed"},
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_conversation",
        lambda awb: {"status": "closed"},
    )
    monkeypatch.setattr(
        reminder_worker,
        "cancel_reminder",
        lambda awb: cancelled.append(awb),
    )

    result = await reminder_worker.process_due_reminders(adapter)

    assert result["cancelled"] == 1
    assert cancelled == ["TEST-AWB-002"]
    assert adapter.messages == []


@pytest.mark.asyncio
async def test_cancelled_claim_is_not_sent(monkeypatch):
    adapter = FakeAdapter()

    monkeypatch.setattr(
        reminder_worker,
        "claim_due_reminders",
        lambda limit: ["TEST-AWB-003"],
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_reminder",
        lambda awb: {"status": "cancelled"},
    )

    result = await reminder_worker.process_due_reminders(adapter)

    assert result["skipped"] == 1
    assert adapter.messages == []


@pytest.mark.asyncio
async def test_failed_delivery_is_not_marked_sent(monkeypatch):
    adapter = FakeAdapter(result=False)
    marked = []

    monkeypatch.setattr(
        reminder_worker,
        "claim_due_reminders",
        lambda limit: ["TEST-AWB-004"],
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_reminder",
        lambda awb: {"status": "claimed"},
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_conversation",
        lambda awb: {
            "status": "active",
            "language": "english",
        },
    )
    monkeypatch.setattr(
        reminder_worker,
        "reserve_reminder_for_sending",
        lambda awb: True,
    )
    monkeypatch.setattr(
        reminder_worker,
        "mark_reminder_sent",
        lambda awb: marked.append(awb),
    )

    result = await reminder_worker.process_due_reminders(adapter)

    assert result["failed"] == 1
    assert marked == []
    assert adapter.messages[0]["awb"] == "TEST-AWB-004"


@pytest.mark.asyncio
async def test_customer_reply_after_claim_prevents_send(monkeypatch):
    adapter = FakeAdapter()
    reminder_state = {"status": "claimed"}
    cancelled = []

    monkeypatch.setattr(
        reminder_worker,
        "claim_due_reminders",
        lambda limit: ["TEST-AWB-005"],
    )

    def customer_reply_cancels_reminder(awb):
        reminder_state["status"] = "cancelled"
        cancelled.append(awb)
        return reminder_state.copy()

    monkeypatch.setattr(
        reminder_worker,
        "get_reminder",
        customer_reply_cancels_reminder,
    )

    result = await reminder_worker.process_due_reminders(adapter)

    assert cancelled == ["TEST-AWB-005"]
    assert result["skipped"] == 1
    assert result["sent"] == 0
    assert adapter.messages == []


@pytest.mark.asyncio
async def test_failed_reservation_prevents_send(monkeypatch):
    adapter = FakeAdapter()

    monkeypatch.setattr(
        reminder_worker,
        "claim_due_reminders",
        lambda limit: ["TEST-AWB-006"],
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_reminder",
        lambda awb: {"status": "claimed"},
    )
    monkeypatch.setattr(
        reminder_worker,
        "get_conversation",
        lambda awb: {
            "status": "active",
            "language": "english",
        },
    )
    monkeypatch.setattr(
        reminder_worker,
        "reserve_reminder_for_sending",
        lambda awb: False,
    )

    result = await reminder_worker.process_due_reminders(adapter)

    assert result["skipped"] == 1
    assert result["sent"] == 0
    assert adapter.messages == []
