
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


@pytest.mark.asyncio
async def test_get_ndr_events_fetches_all_pages(tms_client):
    """All NDR pages should be collected."""

    tms_client.get_ndr_page = AsyncMock(
        side_effect=[
            {
                "data": [{"awb": "AWB001"}],
                "next_page": 2,
            },
            {
                "data": [{"awb": "AWB002"}],
                "next_page": 3,
            },
            {
                "data": [{"awb": "AWB003"}],
                "next_page": None,
            },
        ]
    )

    result = await tms_client.get_ndr_events()

    assert len(result) == 3
    assert [event["awb"] for event in result] == [
        "AWB001",
        "AWB002",
        "AWB003",
    ]
    assert tms_client.get_ndr_page.call_count == 3


@pytest.mark.asyncio
async def test_get_ndr_events_stops_on_empty_final_page(tms_client):
    """Pagination should stop when next_page is None."""

    tms_client.get_ndr_page = AsyncMock(
        side_effect=[
            {
                "data": [{"awb": "AWB001"}],
                "next_page": 2,
            },
            {
                "data": [],
                "next_page": None,
            },
        ]
    )

    result = await tms_client.get_ndr_events()

    assert result == [{"awb": "AWB001"}]
    assert tms_client.get_ndr_page.call_count == 2


@pytest.mark.asyncio
async def test_get_ndr_events_rejects_invalid_next_page(tms_client):
    """Pagination must reject a next_page that does not advance."""

    tms_client.get_ndr_page = AsyncMock(
        return_value={
            "data": [{"awb": "AWB001"}],
            "next_page": 1,
        }
    )

    with pytest.raises(ValueError, match="Invalid pagination"):
        await tms_client.get_ndr_events()

@pytest.mark.asyncio
async def test_rate_limiter_enforces_minimum_interval(monkeypatch):
    """Requests should be separated by at least 2.1 seconds."""

    import asyncio
    import backend.app.integrations.tms_client as tms_module

    client = TMSClient.__new__(TMSClient)
    client._rate_limit_lock = asyncio.Lock()
    client._last_request_time = 10.0
    client._min_request_interval = 2.1

    class FakeLoop:
        current_time = 11.0

        def time(self):
            return self.current_time

    fake_loop = FakeLoop()
    sleep_calls = []

    async def fake_sleep(delay):
        sleep_calls.append(delay)
        fake_loop.current_time += delay

    monkeypatch.setattr(
        tms_module.asyncio,
        "get_running_loop",
        lambda: fake_loop,
    )
    monkeypatch.setattr(
        tms_module.asyncio,
        "sleep",
        fake_sleep,
    )

    await client._wait_for_rate_limit()

    assert sleep_calls == pytest.approx([1.1])
    assert client._last_request_time == pytest.approx(12.1)
@pytest.mark.asyncio
async def test_429_retries_after_retry_header(tms_client):
    """A 429 response should wait and retry."""

    request = httpx.Request(
        "GET",
        "https://example.com/test",
    )

    rate_limited_response = httpx.Response(
        429,
        headers={"Retry-After": "2"},
        request=request,
    )

    successful_response = httpx.Response(
        200,
        json={"status": "ok"},
        request=request,
    )

    tms_client.client.request = AsyncMock(
        side_effect=[
            rate_limited_response,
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

    import backend.app.integrations.tms_client as tms_module
    tms_module.asyncio.sleep.assert_awaited_once_with(2)
