
import asyncio

import httpx
import pytest

from backend.app import main


class MockEvalTMS:
    def __init__(self, api_key=None, status="NDR"):
        self.api_key = api_key
        self.status = status

    async def get_shipment(self, awb):
        return {
            "awb": awb,
            "status": self.status,
            "payment_mode": "COD",
            "timeline": [],
        }

    async def close(self):
        pass


@pytest.fixture
def setup_eval_api(monkeypatch):
    monkeypatch.setenv("ENABLE_EVAL_ENDPOINTS", "true")

    main.app.state.eval_sessions = {}
    main.app.state.eval_clients = {}

    monkeypatch.setattr(
        main,
        "TMSClient",
        MockEvalTMS,
    )

    return main.app


def test_eval_start_conversation(setup_eval_api):
    async def run():
        transport = httpx.ASGITransport(app=setup_eval_api)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/eval/conversations",
                json={
                    "awb": "TEST123",
                    "tms_api_key": "test-tms-key",
                },
            )

        assert response.status_code == 200

        body = response.json()

        assert body["conversation_id"]
        assert body["messages"]
        assert body["messages"][0]["text"]

        assert body["conversation_id"] in (
            setup_eval_api.state.eval_sessions
        )

    asyncio.run(run())


def test_eval_rejects_non_ndr_shipment(
    setup_eval_api,
    monkeypatch,
):
    class DeliveredMockTMS(MockEvalTMS):
        def __init__(self, api_key=None):
            super().__init__(
                api_key=api_key,
                status="DELIVERED",
            )

    monkeypatch.setattr(
        main,
        "TMSClient",
        DeliveredMockTMS,
    )

    async def run():
        transport = httpx.ASGITransport(app=setup_eval_api)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/eval/conversations",
                json={
                    "awb": "TEST123",
                    "tms_api_key": "test-tms-key",
                },
            )

        assert response.status_code == 409
        assert (
            response.json()["detail"]
            == "Shipment is not eligible for NDR rescue."
        )

    asyncio.run(run())


def test_eval_endpoint_disabled(
    setup_eval_api,
    monkeypatch,
):
    monkeypatch.setenv("ENABLE_EVAL_ENDPOINTS", "false")

    async def run():
        transport = httpx.ASGITransport(app=setup_eval_api)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/eval/conversations",
                json={
                    "awb": "TEST123",
                    "tms_api_key": "test-tms-key",
                },
            )

        assert response.status_code == 404
        assert response.json()["detail"] == (
            "Evaluation endpoints are disabled."
        )

    asyncio.run(run())


def test_eval_send_customer_message(
    setup_eval_api,
    monkeypatch,
):
    conversation_id = "test-conversation-123"

    setup_eval_api.state.eval_sessions[conversation_id] = {
        "awb": "TEST123",
        "state": {
            "status": "active",
            "step": None,
            "language": "english",
            "data": {},
        },
        "tms_client": MockEvalTMS(),
    }

    async def mock_process_customer_message(
        tms_client,
        state,
        message,
        awb,
    ):
        updated_state = dict(state)
        updated_state["last_message"] = message

        return {
            "state": updated_state,
            "reply": "Which date would you prefer?",
        }

    monkeypatch.setattr(
        main,
        "process_customer_message",
        mock_process_customer_message,
    )

    async def run():
        transport = httpx.ASGITransport(app=setup_eval_api)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/eval/conversations/{conversation_id}/messages",
                json={"text": "I want to reschedule my delivery"},
            )

        assert response.status_code == 200

        body = response.json()

        assert body["messages"][0]["text"] == (
            "Which date would you prefer?"
        )

        assert (
            setup_eval_api.state.eval_sessions[
                conversation_id
            ]["state"]["last_message"]
            == "I want to reschedule my delivery"
        )

    asyncio.run(run())


def test_eval_unknown_conversation(setup_eval_api):
    async def run():
        transport = httpx.ASGITransport(app=setup_eval_api)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/eval/conversations/unknown-id/messages",
                json={"text": "Hello"},
            )

        assert response.status_code == 404
        assert response.json()["detail"] == (
            "Evaluation conversation not found or expired."
        )

    asyncio.run(run())
def test_eval_stop_message_opts_out_customer(
    setup_eval_api,
    monkeypatch,
):
    conversation_id = "test-stop-conversation"

    setup_eval_api.state.eval_sessions[conversation_id] = {
        "awb": "TEST_STOP_123",
        "state": {
            "status": "active",
            "step": "awaiting_reattempt_confirmation",
            "language": "english",
            "data": {
                "date": "2026-12-28",
                "slot": "morning",
            },
        },
        "tms_client": MockEvalTMS(),
    }

    async def mock_process_customer_message(
        tms_client,
        state,
        message,
        awb,
    ):
        assert message == "STOP"
        assert awb == "TEST_STOP_123"

        updated_state = dict(state)
        updated_state["status"] = "opted_out"
        updated_state["step"] = None
        updated_state["data"] = {}

        return {
            "state": updated_state,
            "reply": "You will no longer receive delivery messages from us.",
        }

    monkeypatch.setattr(
        main,
        "process_customer_message",
        mock_process_customer_message,
    )

    async def run():
        transport = httpx.ASGITransport(app=setup_eval_api)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/eval/conversations/{conversation_id}/messages",
                json={"text": "STOP"},
            )

        assert response.status_code == 200

        body = response.json()

        assert "no longer receive" in (
            body["messages"][0]["text"]
        )

        saved_state = setup_eval_api.state.eval_sessions[
            conversation_id
        ]["state"]

        assert saved_state["status"] == "opted_out"
        assert saved_state["step"] is None
        assert saved_state["data"] == {}

    asyncio.run(run())
