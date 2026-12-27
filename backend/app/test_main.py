
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi import HTTPException

from backend.app import main
from backend.app.database import operation_store
from backend.app.database.conversation_store import get_conversation
from backend.app.database.operation_store import initialize_database
from backend.app.database.reminder_store import (
    get_reminder,
    schedule_reminder,
)


class MockTMS:
    def __init__(self):
        self.shipment_calls = []

    async def get_shipment(self, awb):
        self.shipment_calls.append(awb)

        return {
            "awb": awb,
            "status": "NDR",
            "payment_mode": "COD",
            "timeline": [],
        }

    async def opt_out(self, awb, idempotency_key=None):
        return {
            "success": True,
            "awb": awb,
        }


@pytest.fixture
def setup_api(tmp_path, monkeypatch):
    test_database = tmp_path / "test_operations.db"

    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        test_database,
    )

    monkeypatch.setattr(
        main,
        "get_database_path",
        lambda: test_database,
    )

    initialize_database()

    from backend.app.database.conversation_store import (
        initialize_conversation_table,
    )

    initialize_conversation_table()
    main.initialize_message_history_table()

    monkeypatch.setenv(
        "APP_API_KEY",
        "test-api-key",
    )

    mock_tms = MockTMS()

    monkeypatch.setattr(
        main,
        "get_tms_client",
        lambda request: mock_tms,
    )

    return mock_tms


def test_message_endpoint_requires_api_key(setup_api):
    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/conversations/TEST123/messages",
                json={"message": "Hello"},
            )

        assert response.status_code == 401

    asyncio.run(run())


def test_message_endpoint_processes_customer_message(setup_api):
    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/conversations/TEST123/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "Hello"},
            )

        assert response.status_code == 200

        body = response.json()

        assert body["awb"] == "TEST123"
        assert body["reply"]
        assert body["conversation_status"] == "active"

        saved_state = get_conversation("TEST123")

        assert saved_state is not None
        assert saved_state["status"] == "active"

    asyncio.run(run())


def test_customer_reply_resets_pending_reminder(setup_api):
    awb = "TEST-REPLY-REMINDER"

    original_due = (
        datetime.now(timezone.utc)
        + timedelta(minutes=10)
    ).isoformat()

    schedule_reminder(awb, original_due)

    before_request = datetime.now(timezone.utc)

    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/conversations/{awb}/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "Hello"},
            )

        assert response.status_code == 200

        assert (
            response.json()["conversation_status"]
            == "active"
        )

    asyncio.run(run())

    after_request = datetime.now(timezone.utc)

    reminder = get_reminder(awb)

    assert reminder is not None
    assert reminder["status"] == "pending"
    assert reminder["due_at"] != original_due

    new_due = datetime.fromisoformat(reminder["due_at"])

    assert (
        before_request + timedelta(minutes=30)
        <= new_due
        <= after_request + timedelta(minutes=30)
    )


def test_non_ndr_shipment_is_rejected(setup_api):
    async def run():
        async def delivered_shipment(awb):
            return {
                "awb": awb,
                "status": "DELIVERED",
                "payment_mode": "COD",
                "timeline": [],
            }

        setup_api.get_shipment = delivered_shipment

        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/conversations/TEST123/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "Hello"},
            )

        assert response.status_code == 409

    asyncio.run(run())


def test_stop_message_persists_opt_out(setup_api):
    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/conversations/TEST123/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "STOP"},
            )

        assert response.status_code == 200
        assert response.json()["action"] == "opt_out"

        saved_state = get_conversation("TEST123")

        assert saved_state is not None
        assert saved_state["status"] == "opted_out"

    asyncio.run(run())


def test_stop_succeeds_when_tms_is_unavailable(
    setup_api,
    monkeypatch,
):
    def unavailable_tms(request):
        raise HTTPException(
            status_code=503,
            detail="TMS service is not initialized.",
        )

    monkeypatch.setattr(
        main,
        "get_tms_client",
        unavailable_tms,
    )

    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/conversations/STOP-NO-TMS/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "STOP"},
            )

        assert response.status_code == 200
        assert response.json()["action"] == "opt_out"

        assert (
            response.json()["conversation_status"]
            == "opted_out"
        )

    asyncio.run(run())

    saved_state = get_conversation("STOP-NO-TMS")

    assert saved_state is not None
    assert saved_state["status"] == "opted_out"


def test_stop_does_not_check_shipment_eligibility(setup_api):
    shipment_calls = []

    async def should_not_fetch_shipment(awb):
        shipment_calls.append(awb)

        raise AssertionError(
            "STOP must not request shipment details from TMS."
        )

    setup_api.get_shipment = should_not_fetch_shipment

    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/conversations/STOP-NON-NDR/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "STOP"},
            )

        assert response.status_code == 200
        assert response.json()["action"] == "opt_out"

        assert (
            response.json()["conversation_status"]
            == "opted_out"
        )

    asyncio.run(run())

    assert shipment_calls == []


def test_stop_cancels_pending_reminder(setup_api):
    awb = "STOP-CANCEL-REMINDER"

    due_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=20)
    ).isoformat()

    schedule_reminder(awb, due_at)

    async def run():
        transport = httpx.ASGITransport(app=main.app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/conversations/{awb}/messages",
                headers={"X-API-Key": "test-api-key"},
                json={"message": "STOP"},
            )

        assert response.status_code == 200

        body = response.json()

        assert body["action"] == "opt_out"
        assert body["conversation_status"] == "opted_out"
        assert body["reminder_status"] == "cancelled"

    asyncio.run(run())

    reminder = get_reminder(awb)

    assert reminder is not None
    assert reminder["status"] == "cancelled"

    saved_state = get_conversation(awb)

    assert saved_state is not None
    assert saved_state["status"] == "opted_out"


def test_hindi_message_succeeds_on_a_fresh_database(setup_api, monkeypatch):
    """Startup alone must create every table a message send writes to."""
    operation_store.DATABASE_PATH.unlink()

    class StartupTMS:
        async def close(self):
            pass

    monkeypatch.setattr(main, "TMSClient", StartupTMS)

    async def run():
        async with main.lifespan(main.app):
            transport = httpx.ASGITransport(app=main.app)

            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
            ) as client:
                response = await client.post(
                    "/api/conversations/TEST123/messages",
                    headers={"X-API-Key": "test-api-key"},
                    json={"message": "मुझे कल डिलीवरी चाहिए"},
                )
                metrics = await client.get("/api/metrics")

        assert response.status_code == 200
        assert response.json()["reply"]
        assert metrics.status_code == 200

    asyncio.run(run())
