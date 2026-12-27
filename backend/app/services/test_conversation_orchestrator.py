
import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

import backend.app.database.operation_store as store

from backend.app.services.conversation_orchestrator import (
    process_customer_message,
)


IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        store,
        "DATABASE_PATH",
        tmp_path / "test_conversations.db",
    )
    store.initialize_database()


def create_mock_tms():
    tms = type("MockTMS", (), {})()

    tms.check_pincode = AsyncMock(
        return_value={
            "valid": True,
            "serviceable": True,
        }
    )

    tms.update_address = AsyncMock(
        return_value={"status": "success"}
    )

    # Added for address read-back verification
    tms.get_shipment = AsyncMock(
        return_value={
            "address": {
                "line1": "House 12, Main Road",
                "landmark": "Near City Park",
                "city": "Hyderabad",
                "pincode": "500001",
            }
        }
    )

    tms.schedule_reattempt = AsyncMock(
        return_value={"status": "success"}
    )

    tms.switch_to_prepaid = AsyncMock(
        return_value={"status": "success"}
    )

    tms.mark_rto = AsyncMock(
        return_value={"status": "success"}
    )

    tms.opt_out = AsyncMock(
        return_value={"status": "success"}
    )

    return tms


def get_valid_date():
    today = datetime.now(IST).date()

    for offset in range(4):
        candidate = today + timedelta(days=offset)

        if candidate.weekday() != 6:
            return candidate.isoformat()

    raise AssertionError("No valid date found.")


def test_address_confirmation_integrated_with_tms(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "address_update",
            "step": "awaiting_address_confirmation",
            "language": "english",
            "data": {
                "line1": "House 12, Main Road",
                "landmark": "Near City Park",
                "city": "Hyderabad",
                "pincode": "500001",
                "address_confirmation_pending": True,
            },
        }

        result = await process_customer_message(
            tms, state, "YES", "TEST123"
        )

        assert result["action"] == "address_updated"
        assert tms.update_address.await_count == 1
        assert tms.get_shipment.await_count == 1

    asyncio.run(run())


def test_reattempt_confirmation_integrated_with_tms(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "reschedule",
            "step": "awaiting_reattempt_confirmation",
            "language": "english",
            "data": {
                "date": get_valid_date(),
                "slot": "morning",
            },
        }

        result = await process_customer_message(
            tms, state, "YES", "TEST124"
        )

        assert result["action"] == "reattempt_scheduled"
        assert tms.schedule_reattempt.await_count == 1

    asyncio.run(run())


def test_stop_calls_tms_opt_out(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "reschedule",
            "step": "awaiting_reattempt_confirmation",
            "language": "english",
            "data": {
                "date": get_valid_date(),
                "slot": "morning",
            },
        }

        result = await process_customer_message(
            tms, state, "STOP", "TEST125"
        )

        assert result["action"] == "opt_out"
        assert result["state"]["status"] == "opted_out"
        assert tms.opt_out.await_count == 1
        assert tms.schedule_reattempt.await_count == 0
        assert tms.update_address.await_count == 0

    asyncio.run(run())


def test_address_validation_requests_confirmation(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "address_update",
            "step": "awaiting_pincode",
            "language": "english",
            "data": {
                "line1": "House 12, Main Road",
                "landmark": "Near City Park",
                "city": "Hyderabad",
            },
        }

        result = await process_customer_message(
            tms,
            state,
            "500001",
            "TEST126",
        )

        assert result["action"] == "ask_customer_confirmation"
        assert (
            result["state"]["step"]
            == "awaiting_address_confirmation"
        )
        assert tms.check_pincode.await_count == 1
        assert tms.update_address.await_count == 0

    asyncio.run(run())


def test_prepaid_confirmation_calls_tms(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "switch_prepaid",
            "step": "awaiting_prepaid_confirmation",
            "language": "english",
            "data": {},
        }

        result = await process_customer_message(
            tms, state, "YES", "TEST127"
        )

        assert result["action"] == "prepaid_switched"
        assert result["state"]["status"] == "closed"
        assert tms.switch_to_prepaid.await_count == 1

    asyncio.run(run())


def test_rto_confirmation_calls_tms(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "refusal",
            "step": "awaiting_rto_confirmation",
            "language": "english",
            "data": {},
        }

        result = await process_customer_message(
            tms, state, "YES", "TEST128"
        )

        assert result["action"] == "rto_marked"
        assert result["state"]["status"] == "closed"
        assert tms.mark_rto.await_count == 1

    asyncio.run(run())


def test_address_rejection_does_not_call_tms(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "address_update",
            "step": "awaiting_address_confirmation",
            "language": "english",
            "data": {
                "line1": "House 12, Main Road",
                "landmark": "Near City Park",
                "city": "Hyderabad",
                "pincode": "500001",
                "address_confirmation_pending": True,
            },
        }

        result = await process_customer_message(
            tms, state, "NO", "TEST129"
        )

        assert result["action"] == "address_update_cancelled"
        assert result["state"]["status"] == "closed"
        assert (
            result["state"]["data"]["address_confirmation_pending"]
            is False
        )
        assert tms.update_address.await_count == 0

    asyncio.run(run())


def test_reattempt_rejection_does_not_call_tms(test_database):
    async def run():
        tms = create_mock_tms()

        state = {
            "status": "active",
            "intent": "reschedule",
            "step": "awaiting_reattempt_confirmation",
            "language": "english",
            "data": {
                "date": get_valid_date(),
                "slot": "morning",
            },
        }

        result = await process_customer_message(
            tms, state, "NO", "TEST130"
        )

        assert result["action"] == "reattempt_cancelled"
        assert result["state"]["status"] == "closed"
        assert result["state"]["step"] is None
        assert tms.schedule_reattempt.await_count == 0

    asyncio.run(run())


def test_duplicate_reattempt_confirmation_does_not_call_tms_twice(
    test_database,
):
    async def run():
        tms = create_mock_tms()
        requested_date = get_valid_date()

        state = {
            "status": "active",
            "intent": "reschedule",
            "step": "awaiting_reattempt_confirmation",
            "language": "english",
            "data": {
                "date": requested_date,
                "slot": "morning",
            },
        }

        first_result = await process_customer_message(
            tms, state, "YES", "TEST131"
        )

        assert first_result["action"] == "reattempt_scheduled"
        assert tms.schedule_reattempt.await_count == 1

        second_result = await process_customer_message(
            tms, state, "YES", "TEST131"
        )

        assert second_result["action"] == "already_scheduled"
        assert tms.schedule_reattempt.await_count == 1

    asyncio.run(run())



def test_prepaid_rejection_does_not_call_tms(test_database):
    async def run():
        tms = create_mock_tms()
        state = {
            "status": "active",
            "intent": "switch_prepaid",
            "step": "awaiting_prepaid_confirmation",
            "language": "english",
            "data": {},
        }

        result = await process_customer_message(
            tms, state, "NO", "TEST132"
        )

        assert result["action"] == "closed"
        assert result["state"]["status"] == "closed"
        assert tms.switch_to_prepaid.await_count == 0

    asyncio.run(run())


def test_duplicate_prepaid_confirmation_does_not_call_tms_twice(
    test_database,
):
    async def run():
        tms = create_mock_tms()
        state = {
            "status": "active",
            "intent": "switch_prepaid",
            "step": "awaiting_prepaid_confirmation",
            "language": "english",
            "data": {},
        }

        first_result = await process_customer_message(
            tms, state, "YES", "TEST133"
        )
        second_result = await process_customer_message(
            tms, state, "YES", "TEST133"
        )

        assert first_result["action"] == "prepaid_switched"
        assert second_result["action"] == "already_processed"
        assert tms.switch_to_prepaid.await_count == 1

    asyncio.run(run())


def test_prepaid_tms_failure_escalates_to_human_takeover(test_database):
    async def run():
        tms = create_mock_tms()
        tms.switch_to_prepaid.side_effect = TimeoutError(
            "simulated timeout"
        )

        state = {
            "status": "active",
            "intent": "switch_prepaid",
            "step": "awaiting_prepaid_confirmation",
            "language": "english",
            "data": {},
        }

        result = await process_customer_message(
            tms, state, "YES", "TEST134"
        )

        assert result["action"] == "human_takeover"
        assert result["state"]["status"] == "human_takeover"
        assert tms.switch_to_prepaid.await_count == 1

        operation_key = store.create_operation_key(
            awb="TEST134",
            action="prepaid",
            payload={},
        )
        operation = store.get_operation(operation_key)

        assert operation is not None
        assert operation["status"] == "uncertain"

    asyncio.run(run())
