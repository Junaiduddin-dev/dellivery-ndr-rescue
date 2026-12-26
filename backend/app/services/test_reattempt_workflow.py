
import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

import backend.app.database.operation_store as store
from backend.app.services.reattempt_workflow import confirm_reattempt


IST = ZoneInfo("Asia/Kolkata")


def get_valid_delivery_date():
    today = datetime.now(IST).date()

    for offset in range(4):
        candidate = today + timedelta(days=offset)

        if candidate.weekday() != 6:
            return candidate.isoformat()

    raise AssertionError("No valid delivery date found.")


def create_state(date_string=None, slot="morning"):
    return {
        "status": "active",
        "intent": "reschedule",
        "step": "awaiting_reattempt_confirmation",
        "language": "english",
        "data": {
            "date": date_string or get_valid_delivery_date(),
            "slot": slot,
        },
    }


def create_mock_tms():
    tms = type("MockTMS", (), {})()

    tms.schedule_reattempt = AsyncMock(
        return_value={
            "status": "success",
        }
    )

    return tms


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    database_path = tmp_path / "test_reattempt.db"

    monkeypatch.setattr(
        store,
        "DATABASE_PATH",
        database_path,
    )

    store.initialize_database()


def test_confirmed_reattempt_schedules_once(test_database):
    async def run():
        tms = create_mock_tms()
        state = create_state()

        result = await confirm_reattempt(
            tms,
            state,
            "TEST123",
            "YES",
        )

        assert result["action"] == "reattempt_scheduled"
        assert result["state"]["status"] == "closed"
        assert tms.schedule_reattempt.await_count == 1

        call = tms.schedule_reattempt.await_args

        assert call.kwargs["date"] == state["data"]["date"]
        assert call.kwargs["slot"] == "morning"
        assert call.kwargs["idempotency_key"]

    asyncio.run(run())


def test_duplicate_reattempt_is_blocked(test_database):
    async def run():
        tms = create_mock_tms()
        state = create_state()

        first = await confirm_reattempt(
            tms,
            state,
            "TEST123",
            "YES",
        )

        second = await confirm_reattempt(
            tms,
            state,
            "TEST123",
            "YES",
        )

        assert first["action"] == "reattempt_scheduled"
        assert second["action"] == "already_scheduled"
        assert tms.schedule_reattempt.await_count == 1

    asyncio.run(run())


def test_customer_can_cancel_reattempt(test_database):
    async def run():
        tms = create_mock_tms()

        result = await confirm_reattempt(
            tms,
            create_state(),
            "TEST123",
            "NO",
        )

        assert result["action"] == "reattempt_cancelled"
        assert result["state"]["status"] == "closed"
        assert tms.schedule_reattempt.await_count == 0

    asyncio.run(run())


def test_invalid_date_blocks_tms_write(test_database):
    async def run():
        tms = create_mock_tms()

        yesterday = (
            datetime.now(IST).date() - timedelta(days=1)
        ).isoformat()

        result = await confirm_reattempt(
            tms,
            create_state(date_string=yesterday),
            "TEST123",
            "YES",
        )

        assert result["action"] == "reattempt_rejected"
        assert tms.schedule_reattempt.await_count == 0

    asyncio.run(run())


def test_tms_failure_triggers_human_takeover(test_database):
    async def run():
        tms = create_mock_tms()

        tms.schedule_reattempt = AsyncMock(
            side_effect=TimeoutError("Mock TMS timeout")
        )

        state = create_state()

        result = await confirm_reattempt(
            tms,
            state,
            "TEST123",
            "YES",
        )

        assert result["action"] == "human_takeover"
        assert result["state"]["status"] == "human_takeover"

    asyncio.run(run())


def test_lost_tms_response_does_not_duplicate_reattempt(test_database):
    async def run():
        tms = create_mock_tms()

        # Simulate the TMS processing the write successfully,
        # but the response getting lost before reaching our backend.
        successful_tms_writes = []

        async def write_succeeds_but_response_is_lost(**kwargs):
            successful_tms_writes.append(kwargs)

            raise TimeoutError(
                "TMS processed the write, but response was lost."
            )

        tms.schedule_reattempt = AsyncMock(
            side_effect=write_succeeds_but_response_is_lost
        )

        original_state = create_state()

        first = await confirm_reattempt(
            tms,
            original_state,
            "TEST123",
            "YES",
        )

        # The first request reached the TMS, but its response was lost.
        assert len(successful_tms_writes) == 1
        assert first["action"] == "human_takeover"

        original_key = successful_tms_writes[0]["idempotency_key"]

        # Simulate a retry with the same shipment and requested slot.
        retry_state = create_state(
            date_string=original_state["data"]["date"],
            slot=original_state["data"]["slot"],
        )

        second = await confirm_reattempt(
            tms,
            retry_state,
            "TEST123",
            "YES",
        )

        # The existing uncertain operation must block another write.
        assert second["action"] == "human_takeover"
        assert tms.schedule_reattempt.await_count == 1
        assert len(successful_tms_writes) == 1

        # The attempted write used a stable idempotency key.
        assert original_key

    asyncio.run(run())
