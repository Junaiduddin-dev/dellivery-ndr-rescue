
from datetime import datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

from backend.app.integrations.tms_client import TMSClient


IST = ZoneInfo("Asia/Kolkata")


def get_next_valid_delivery_date():
    today = datetime.now(IST).date()

    for days_ahead in range(1, 4):
        candidate = today + timedelta(days=days_ahead)

        if candidate.weekday() != 6:
            return candidate.isoformat()

    raise AssertionError("No valid delivery date found")


def create_mock_tms():
    tms = TMSClient.__new__(TMSClient)

    tms.request = AsyncMock(
        return_value={
            "status": "success",
            "message": "Mock booking",
        }
    )

    return tms


@pytest.mark.asyncio
async def test_past_date_is_rejected_without_tms_write():
    tms = create_mock_tms()

    yesterday = (
        datetime.now(IST).date() - timedelta(days=1)
    ).isoformat()

    with pytest.raises(ValueError, match="Past dates"):
        await tms.schedule_reattempt(
            awb="TEST123",
            date=yesterday,
            slot="morning",
        )

    tms.request.assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_slot_is_rejected_without_tms_write():
    tms = create_mock_tms()

    future_date = get_next_valid_delivery_date()

    with pytest.raises(
        ValueError,
        match="morning, afternoon or evening",
    ):
        await tms.schedule_reattempt(
            awb="TEST123",
            date=future_date,
            slot="night",
        )

    tms.request.assert_not_awaited()


@pytest.mark.asyncio
async def test_valid_reattempt_calls_mock_tms():
    tms = create_mock_tms()

    future_date = get_next_valid_delivery_date()

    result = await tms.schedule_reattempt(
        awb="TEST123",
        date=future_date,
        slot="morning",
        idempotency_key="test-reattempt-123",
    )

    assert result["status"] == "success"
    tms.request.assert_awaited_once()

    call = tms.request.await_args

    # Verify HTTP method and endpoint.
    assert call.args[0] == "POST"
    assert call.args[1].endswith("/reattempt")

    # Verify idempotency protection.
    assert call.kwargs["headers"]["Idempotency-Key"] == (
        "test-reattempt-123"
    )

    # Verify request payload.
    assert call.kwargs["json"]["date"] == future_date
    assert call.kwargs["json"]["slot"] == "morning"
