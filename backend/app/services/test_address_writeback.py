
import pytest

from backend.app.services.address_writeback import (
    process_address_update,
)


class MockTMS:
    async def check_pincode(self, pincode):
        return {
            "valid": True,
            "serviceable": True,
        }

    async def update_address(self, **kwargs):
        return {"success": True, **kwargs}


@pytest.fixture
def valid_address():
    return {
        "line1": "House 12",
        "landmark": "Near Main Road",
        "city": "Hyderabad",
        "pincode": "500001",
    }


@pytest.mark.asyncio
async def test_confirmation_required_before_write(valid_address):
    tms = MockTMS()

    result = await process_address_update(
        tms, "AWB123", valid_address
    )

    assert result["status"] == "awaiting_confirmation"


@pytest.mark.asyncio
async def test_confirmed_update_forwards_idempotency_key(valid_address):
    tms = MockTMS()

    result = await process_address_update(
        tms,
        "AWB123",
        valid_address,
        confirmed=True,
        idempotency_key="test-address-key",
    )

    assert result["status"] == "success"
    assert result["tms_result"]["idempotency_key"] == "test-address-key"


@pytest.mark.asyncio
async def test_invalid_pincode_blocks_write(valid_address):
    class InvalidPincodeTMS(MockTMS):
        async def check_pincode(self, pincode):
            return {
                "valid": True,
                "serviceable": False,
            }

    tms = InvalidPincodeTMS()

    result = await process_address_update(
        tms, "AWB123", valid_address, confirmed=True
    )

    assert result["status"] == "rejected"


@pytest.mark.asyncio
async def test_missing_landmark_blocks_write():
    tms = MockTMS()
    address = {
        "line1": "House 12",
        "landmark": "",
        "city": "Hyderabad",
        "pincode": "500001",
    }

    result = await process_address_update(
        tms, "AWB123", address, confirmed=True
    )

    assert result["status"] == "rejected"


@pytest.mark.asyncio
async def test_missing_awb_blocks_write(valid_address):
    tms = MockTMS()

    result = await process_address_update(
        tms, "", valid_address, confirmed=True
    )

    assert result["status"] == "rejected"
