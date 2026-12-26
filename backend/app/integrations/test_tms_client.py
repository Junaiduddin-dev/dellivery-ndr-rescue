
import pytest
import httpx
from unittest.mock import AsyncMock

from backend.app.integrations.tms_client import TMSClient


@pytest.fixture
def tms_client(monkeypatch):
    """Create a TMS client without connecting to the real TMS."""

    client = TMSClient.__new__(TMSClient)

    client.client = AsyncMock()
    client._wait_for_rate_limit = AsyncMock()

    monkeypatch.setattr(
        "backend.app.integrations.tms_client.asyncio.sleep",
        AsyncMock(),
    )

    return client


@pytest.mark.asyncio
async def test_post_500_is_not_retried(tms_client):
    """A POST receiving HTTP 500 must not be repeated."""

    request = httpx.Request(
        "POST",
        "https://example.com/test",
    )

    response = httpx.Response(
        500,
        request=request,
    )

    tms_client.client.request = AsyncMock(
        return_value=response
    )

    with pytest.raises(httpx.HTTPStatusError):
        await tms_client.request(
            "POST",
            "/test",
            max_attempts=4,
        )

    assert tms_client.client.request.call_count == 1


@pytest.mark.asyncio
async def test_get_500_is_retried(tms_client):
    """A GET receiving HTTP 500 should retry and succeed."""

    request = httpx.Request(
        "GET",
        "https://example.com/test",
    )

    failed_response = httpx.Response(
        500,
        request=request,
    )

    successful_response = httpx.Response(
        200,
        json={"status": "ok"},
        request=request,
    )

    tms_client.client.request = AsyncMock(
        side_effect=[
            failed_response,
            successful_response,
        ]
    )

    result = await tms_client.request(
        "GET",
        "/test",
        max_attempts=3,
    )

    assert result == {"status": "ok"}
    assert tms_client.client.request.call_count == 2


@pytest.mark.asyncio
async def test_post_timeout_is_not_retried(tms_client):
    """A POST timeout must not trigger another write."""

    tms_client.client.request = AsyncMock(
        side_effect=httpx.ReadTimeout("Request timed out")
    )

    with pytest.raises(httpx.ReadTimeout):
        await tms_client.request(
            "POST",
            "/test",
            max_attempts=4,
        )

    assert tms_client.client.request.call_count == 1


@pytest.mark.asyncio
async def test_get_timeout_is_retried(tms_client):
    """A GET timeout should retry and succeed."""

    request = httpx.Request(
        "GET",
        "https://example.com/test",
    )

    successful_response = httpx.Response(
        200,
        json={"status": "ok"},
        request=request,
    )

    tms_client.client.request = AsyncMock(
        side_effect=[
            httpx.ReadTimeout("Request timed out"),
            successful_response,
        ]
    )

    result = await tms_client.request(
        "GET",
        "/test",
        max_attempts=3,
    )

    assert result == {"status": "ok"}
    assert tms_client.client.request.call_count == 2
