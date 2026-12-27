
import pytest

from backend.app.services.address_writeback import (
    process_address_update,
)


class MockTMS:
    def __init__(self):
        self.update_calls = []

    async def check_pincode(self, pincode):
        return {
            "valid": True,
            "serviceable": True,
        }

    async def update_address(self, **kwargs):
        self.update_calls.append(kwargs)
        return {"success": True, **kwargs}

    async def get_shipment(self, awb):
        if not self.update_calls:
            return {"address": {}}

        saved = self.update_calls[-1]

        return {
            "address": {
                "line1": saved["line1"],
                "landmark": saved["landmark"],
                "city": saved["city"],
                "pincode": saved["pincode"],
            }
        }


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
    assert len(tms.update_calls) == 0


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
    assert len(tms.update_calls) == 1
    assert tms.update_calls[0]["idempotency_key"] == (
        "test-address-key"
    )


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
    assert len(tms.update_calls) == 0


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
    assert len(tms.update_calls) == 0


@pytest.mark.asyncio
async def test_missing_awb_blocks_write(valid_address):
    tms = MockTMS()

    result = await process_address_update(
        tms, "", valid_address, confirmed=True
    )

    assert result["status"] == "rejected"
    assert len(tms.update_calls) == 0
