
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock

from backend.app.database import operation_store
from backend.app.services.address_workflow import (
    prepare_address_confirmation,
    confirm_address_update,
)


VALID_STATE = {
    "status": "active",
    "intent": "address_update",
    "step": "address_ready_for_validation",
    "language": "english",
    "data": {
        "line1": "House 12, Main Road",
        "landmark": "Near City Park",
        "city": "Hyderabad",
        "pincode": "500001",
    },
}


def create_mock_tms():
    tms = type("MockTMS", (), {})()

    tms.check_pincode = AsyncMock(
        return_value={
            "valid": True,
            "serviceable": True,
        }
    )

    tms.update_address = AsyncMock(
        return_value={
            "status": "success",
        }
    )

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

    return tms


def run_isolated(coroutine):
    """Run a workflow test using a temporary operation database."""

    original_path = operation_store.DATABASE_PATH

    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            operation_store.DATABASE_PATH = (
                Path(temp_dir) / "test_address_workflow.db"
            )
            return asyncio.run(coroutine)
        finally:
            operation_store.DATABASE_PATH = original_path


def test_prepare_address_confirmation():
    async def run():
        tms = create_mock_tms()

        result = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST123",
        )

        assert result["action"] == "ask_customer_confirmation"
        assert result["state"]["step"] == "awaiting_address_confirmation"
        assert tms.update_address.await_count == 0
        assert tms.get_shipment.await_count == 0

    run_isolated(run())


def test_confirmed_address_write():
    async def run():
        tms = create_mock_tms()

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST123",
        )

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST123",
            "YES",
        )

        assert result["action"] == "address_updated"
        assert result["state"]["status"] == "closed"
        assert tms.update_address.await_count == 1
        assert tms.get_shipment.await_count == 1

    run_isolated(run())


def test_duplicate_confirmation_blocked():
    async def run():
        tms = create_mock_tms()

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST123",
        )

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST123",
            "YES",
        )

        assert result["action"] == "address_updated"
        assert tms.update_address.await_count == 1

        repeated = await confirm_address_update(
            tms,
            result["state"],
            "TEST123",
            "YES",
        )

        assert repeated["action"] == "rejected"
        assert tms.update_address.await_count == 1

    run_isolated(run())


def test_customer_cancellation():
    async def run():
        tms = create_mock_tms()

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST124",
        )

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST124",
            "NO",
        )

        assert result["action"] == "address_update_cancelled"
        assert tms.update_address.await_count == 0
        assert tms.get_shipment.await_count == 0

    run_isolated(run())


def test_failed_write_escalated_to_human():
    async def run():
        tms = create_mock_tms()

        tms.update_address = AsyncMock(
            side_effect=TimeoutError("Mock timeout")
        )

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST125",
        )

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST125",
            "YES",
        )

        assert result["action"] == "human_takeover"
        assert result["state"]["status"] == "human_takeover"
        assert tms.get_shipment.await_count == 0

    run_isolated(run())


def test_lost_address_write_response_does_not_duplicate():
    async def run():
        tms = create_mock_tms()
        successful_writes = []

        async def write_succeeds_but_response_is_lost(**kwargs):
            successful_writes.append(kwargs)
            raise TimeoutError(
                "TMS processed address update but response was lost."
            )

        tms.update_address = AsyncMock(
            side_effect=write_succeeds_but_response_is_lost
        )

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST126",
        )

        first = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST126",
            "YES",
        )

        assert first["action"] == "human_takeover"
        assert len(successful_writes) == 1

        retry_state = prepared["state"].copy()
        retry_state["data"] = prepared["state"]["data"].copy()

        second = await confirm_address_update(
            tms,
            retry_state,
            "TEST126",
            "YES",
        )

        assert second["action"] in {"rejected", "human_takeover"}
        assert tms.update_address.await_count == 1
        assert len(successful_writes) == 1

    run_isolated(run())


def test_address_mismatch_escalated_to_human():
    async def run():
        tms = create_mock_tms()

        tms.get_shipment = AsyncMock(
            return_value={
                "address": {
                    "line1": "Wrong Street",
                    "landmark": "Near City Park",
                    "city": "Hyderabad",
                    "pincode": "500001",
                }
            }
        )

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST127",
        )

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST127",
            "YES",
        )

        assert result["action"] == "human_takeover"
        assert result["state"]["status"] == "human_takeover"
        assert tms.update_address.await_count == 1
        assert tms.get_shipment.await_count == 1

    run_isolated(run())


def test_corrected_address_is_written_without_old_pincode():
    async def run():
        tms = create_mock_tms()

        state = {
            **VALID_STATE,
            "data": {
                **VALID_STATE["data"],
                "line1": (
                    "House No. 12, Green Street, "
                    "Hyderabad, Telangana, 500001"
                ),
                "landmark": "Near City Library, Green Street",
                "pincode": "500081",
            },
        }

        tms.get_shipment = AsyncMock(
            return_value={
                "address": {
                    "line1": "House No. 12, Green Street",
                    "landmark": "Near City Library, Green Street",
                    "city": "Hyderabad",
                    "pincode": "500081",
                }
            }
        )

        prepared = await prepare_address_confirmation(
            tms,
            state,
            "TEST128",
        )

        assert "500001" not in prepared["reply"]
        assert "500081" in prepared["reply"]

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST128",
            "YES",
        )

        print("\nRESULT:", result)
        print(
            "\nUPDATE CALL:",
            tms.update_address.await_args,
        )
        print(
            "\nREADBACK CALL:",
            tms.get_shipment.await_args,
        )

        assert result["action"] == "address_updated"

        written_address = tms.update_address.await_args.kwargs

        assert written_address["line1"] == "House No. 12, Green Street"
        assert written_address["landmark"] == (
            "Near City Library, Green Street"
        )
        assert written_address["pincode"] == "500081"

    run_isolated(run())


def test_readback_failure_escalated_to_human():
    async def run():
        tms = create_mock_tms()

        tms.get_shipment = AsyncMock(
            side_effect=TimeoutError("Readback timeout")
        )

        prepared = await prepare_address_confirmation(
            tms,
            VALID_STATE,
            "TEST129",
        )

        result = await confirm_address_update(
            tms,
            prepared["state"],
            "TEST129",
            "YES",
        )

        assert result["action"] == "human_takeover"
        assert result["state"]["status"] == "human_takeover"
        assert tms.update_address.await_count == 1
        assert tms.get_shipment.await_count == 1

    run_isolated(run())
