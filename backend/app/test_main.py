
import asyncio

import httpx
import pytest

from backend.app import main
from backend.app.database import operation_store
from backend.app.database.conversation_store import get_conversation
from backend.app.database.operation_store import initialize_database


class MockTMS:
    async def get_shipment(self, awb):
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
    # Use a separate temporary database for every test.
    test_database = tmp_path / "test_operations.db"

    monkeypatch.setattr(
        operation_store,
        "DATABASE_PATH",
        test_database,
    )

    # Initialize operations and shipment_events tables.
    initialize_database()

    # Initialize the conversations table.
    from backend.app.database.conversation_store import (
        initialize_conversation_table,
    )

    initialize_conversation_table()

    # Configure the application API key for testing.
    monkeypatch.setenv("APP_API_KEY", "test-api-key")

    # Replace the real TMS client with a mock.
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
