
import os
import logging
import secrets
import json
import sqlite3
import hashlib
import uuid

from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Header
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from backend.app.integrations.tms_client import TMSClient
from backend.app.services.shipment_timeline import (
    get_shipment_timeline,
)
from backend.app.agents.conversation_manager import new_conversation
from backend.app.agents.intent_classifier import classify_intent
from backend.app.services.conversation_orchestrator import (
    process_customer_message,
)
from backend.app.database.conversation_store import (
    initialize_conversation_table,
    get_conversation,
    save_conversation,
)
from backend.app.database.event_store import record_shipment_event
from backend.app.database.operation_store import initialize_database
from backend.app.database.whatsapp_session_store import (
    initialize_whatsapp_session_table,
    create_pending_session,
    get_whatsapp_session,
    set_pending_awb,
    verify_whatsapp_session,
)
from backend.app.database.reminder_store import (
    initialize_reminder_table,
    schedule_reminder,
    cancel_reminder,
    get_reminder,
    begin_reply_processing,
    finish_reply_processing,
    abort_reply_processing,
)

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

REMINDER_DELAY_MINUTES = 30
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application resources."""

    initialize_database()
    initialize_conversation_table()
    initialize_message_history_table()
    initialize_reminder_table()
    initialize_whatsapp_session_table()
    initialize_twilio_inbound_table()

    tms_client = TMSClient()
    app.state.tms_client = tms_client
    app.state.eval_sessions = {}
    app.state.eval_clients = {}

    try:
        yield
    finally:
        for eval_client in app.state.eval_clients.values():
            await eval_client.close()

        await tms_client.close()


app = FastAPI(
    title="Dellivery NDR Rescue",
    description="AI-powered failed delivery recovery platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        # Deployed dashboard origins, comma-separated.
        *[
            origin.strip().rstrip("/")
            for origin in os.getenv("FRONTEND_ORIGINS", "").split(",")
            if origin.strip()
        ],
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
)


class CustomerMessage(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class EvalStartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=100)
    tms_api_key: str = Field(min_length=1, max_length=512)


class EvalCustomerMessage(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def get_tms_client(request: Request) -> TMSClient:
    """Retrieve the application TMS client."""

    client = getattr(request.app.state, "tms_client", None)

    if client is None:
        raise HTTPException(
            status_code=503,
            detail="TMS service is not initialized.",
        )

    return client


def verify_application_key(api_key: str | None):
    """Protect the development API with an application key."""

    expected_key = os.getenv("APP_API_KEY")

    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Application API authentication is not configured.",
        )

    if not api_key or not secrets.compare_digest(
        api_key,
        expected_key,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid application API key.",
        )


def handle_tms_error(error: Exception):
    """Convert upstream TMS errors into safe API responses."""

    if isinstance(error, httpx.TimeoutException):
        raise HTTPException(
            status_code=504,
            detail="TMS request timed out. Please try again.",
        )

    if isinstance(error, httpx.HTTPStatusError):
        raise HTTPException(
            status_code=502,
            detail="TMS service returned an unsuccessful response.",
        )

    if isinstance(error, httpx.RequestError):
        raise HTTPException(
            status_code=502,
            detail="Unable to communicate with TMS.",
        )

    raise HTTPException(
        status_code=502,
        detail="Unable to complete the TMS request.",
    )


def get_database_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "operations.db"


def initialize_message_history_table():
    """Create a local table for persisted conversation message history."""

    database_path = get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(database_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversation_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                awb TEXT NOT NULL,
                sender TEXT NOT NULL
                    CHECK(sender IN ('customer', 'agent')),
                message TEXT NOT NULL,
                action TEXT,
                conversation_status TEXT,
                current_step TEXT,
                created_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_conversation_messages_awb_id
            ON conversation_messages (awb, id)
            """
        )

        conn.commit()


def save_conversation_messages(
    awb: str,
    customer_message: str,
    agent_reply: str,
    action: str,
    conversation_status: str,
    current_step: str,
):
    """Persist both sides of a successfully processed conversation."""

    now = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(get_database_path()) as conn:
        conn.executemany(
            """
            INSERT INTO conversation_messages
                (
                    awb,
                    sender,
                    message,
                    action,
                    conversation_status,
                    current_step,
                    created_at
                )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    awb,
                    "customer",
                    customer_message,
                    None,
                    conversation_status,
                    current_step,
                    now,
                ),
                (
                    awb,
                    "agent",
                    agent_reply,
                    action,
                    conversation_status,
                    current_step,
                    now,
                ),
            ],
        )

        conn.commit()


def update_conversation_reminder(awb: str, state: dict):
    """Finalize the one-time reminder while releasing the AWB reply lock."""

    status = state.get("status")

    due_at = (
        datetime.now(timezone.utc)
        + timedelta(minutes=REMINDER_DELAY_MINUTES)
    ).isoformat()

    if not finish_reply_processing(
        awb,
        active=(status == "active"),
        due_at=due_at,
    ):
        raise RuntimeError(
            "Customer reply lock was lost before finalization."
        )


@app.get("/")
async def home():
    return {
        "message": "Dellivery NDR Rescue API is running",
        "status": "healthy",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "dellivery-ndr-rescue",
    }


@app.get("/api/metrics")
async def get_dashboard_metrics():
    """Return operational metrics calculated from the local project database."""

    database_path = get_database_path()

    if not database_path.exists():
        raise HTTPException(
            status_code=503,
            detail="Metrics database is not available.",
        )

    try:
        with sqlite3.connect(database_path) as conn:
            conn.row_factory = sqlite3.Row

            operation_rows = conn.execute(
                """
                SELECT action, status, COUNT(*) AS total
                FROM operations
                GROUP BY action, status
                """
            ).fetchall()

            conversation_rows = conn.execute(
                """
                SELECT state_json
                FROM conversations
                """
            ).fetchall()

            successful_by_action = {
                "address_update": 0,
                "reattempt": 0,
                "prepaid": 0,
            }

            recovery_actions_completed = 0
            uncertain_operations = 0

            for row in operation_rows:
                action = row["action"]
                status = row["status"]
                total = row["total"]

                if (
                    status == "succeeded"
                    and action in successful_by_action
                ):
                    successful_by_action[action] += total
                    recovery_actions_completed += total

                if status == "uncertain":
                    uncertain_operations += total

            awaiting_resolution = 0

            for row in conversation_rows:
                try:
                    state = json.loads(row["state_json"])

                    if state.get("status") == "active":
                        awaiting_resolution += 1

                except (ValueError, TypeError):
                    continue

            rto_row = conn.execute(
                """
                SELECT COUNT(DISTINCT awb) AS total
                FROM shipment_events
                WHERE event = 'RTO_PREVENTED'
                """
            ).fetchone()

        return {
            "recovery_actions_completed": recovery_actions_completed,
            "address_updates_completed": successful_by_action["address_update"],
            "reattempts_scheduled": successful_by_action["reattempt"],
            "prepaid_conversions": successful_by_action["prepaid"],
            "awaiting_resolution": awaiting_resolution,
            "total_conversations": len(conversation_rows),
            "uncertain_operations": uncertain_operations,
            "rto_prevented": rto_row["total"],
            "rto_data_available": True,
        }

    except sqlite3.Error:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve dashboard metrics.",
        )


@app.get("/api/ndr")
async def list_ndr_events(
    request: Request,
    status: str = Query(
        default="open",
        pattern="^(open|closed)$",
    ),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=50),
):
    """Retrieve one sanitized, paginated page of NDR events."""

    tms_client = get_tms_client(request)

    try:
        result = await tms_client.get_ndr_page(
            status=status,
            page=page,
            per_page=per_page,
        )

        if not isinstance(result, dict):
            raise HTTPException(
                status_code=502,
                detail="TMS returned an invalid NDR page response.",
            )

        events = result.get("data", [])

        if not isinstance(events, list):
            raise HTTPException(
                status_code=502,
                detail="TMS returned invalid NDR event data.",
            )

        conversation_status_by_awb = {}
        database_path = get_database_path()

        if database_path.exists():
            try:
                with sqlite3.connect(database_path) as conn:
                    rows = conn.execute(
                        "SELECT awb, state_json FROM conversations"
                    ).fetchall()

                for saved_awb, state_json in rows:
                    try:
                        saved_state = json.loads(state_json)
                        conversation_status_by_awb[saved_awb] = (
                            saved_state.get("status", "active")
                        )
                    except (ValueError, TypeError):
                        continue

            except sqlite3.Error:
                conversation_status_by_awb = {}

        safe_events = []

        for event in events:
            if not isinstance(event, dict):
                continue

            customer = event.get("customer")

            if not isinstance(customer, dict):
                customer = {}

            awb = event.get("awb") or event.get("tracking_number")
            saved_conversation_status = conversation_status_by_awb.get(awb)

            if saved_conversation_status == "active":
                display_status = "Awaiting resolution"
            elif saved_conversation_status == "closed":
                display_status = "Closed"
            else:
                display_status = "Open"

            safe_events.append(
                {
                    "awb": awb,
                    "status": display_status,
                    "ndr_filter_status": status,
                    "conversation_status": saved_conversation_status,
                    "reason_code": event.get("reason_code"),
                    "language": (
                        customer.get("preferred_language")
                        or event.get("language")
                    ),
                    "payment_mode": event.get("payment_mode"),
                    "attempt_no": event.get("attempt_no"),
                    "attempted_at": event.get("attempted_at"),
                    "cod_amount": event.get("cod_amount"),
                }
            )

        return {
            "status": status,
            "count": len(safe_events),
            "total": result.get("total", len(safe_events)),
            "page": result.get("page", page),
            "per_page": result.get("per_page", per_page),
            "next_page": result.get("next_page"),
            "events": safe_events,
        }

    except HTTPException:
        raise

    except Exception as error:
        handle_tms_error(error)


@app.get("/api/shipments/{awb}")
async def get_shipment_details(
    awb: str,
    request: Request,
):
    """Retrieve safe shipment details and normalized timeline."""

    if not awb.strip():
        raise HTTPException(
            status_code=400,
            detail="AWB is required.",
        )

    tms_client = get_tms_client(request)

    try:
        timeline = await get_shipment_timeline(
            tms_client=tms_client,
            awb=awb,
        )

        return {
            "awb": timeline["awb"],
            "shipment_status": timeline["shipment_status"],
            "event_count": timeline["event_count"],
            "timeline": timeline["events"],
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except HTTPException:
        raise

    except Exception as error:
        handle_tms_error(error)


@app.get("/api/shipments/{awb}/timeline")
async def get_shipment_timeline_endpoint(
    awb: str,
    request: Request,
):
    """Retrieve the normalized shipment recovery timeline."""

    if not awb.strip():
        raise HTTPException(
            status_code=400,
            detail="AWB is required.",
        )

    tms_client = get_tms_client(request)

    try:
        return await get_shipment_timeline(
            tms_client=tms_client,
            awb=awb,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except HTTPException:
        raise

    except Exception as error:
        handle_tms_error(error)


@app.get("/api/conversations/{awb}/history")
async def get_conversation_history(awb: str):
    """Return persisted message history for one shipment."""

    normalized_awb = awb.strip()

    if not normalized_awb:
        raise HTTPException(
            status_code=400,
            detail="AWB is required.",
        )

    database_path = get_database_path()

    if not database_path.exists():
        return {"awb": normalized_awb, "messages": []}

    try:
        with sqlite3.connect(database_path) as conn:
            conn.row_factory = sqlite3.Row

            rows = conn.execute(
                """
                SELECT sender, message, action, conversation_status,
                       current_step, created_at
                FROM conversation_messages
                WHERE awb = ?
                ORDER BY id ASC
                """,
                (normalized_awb,),
            ).fetchall()

        return {
            "awb": normalized_awb,
            "messages": [dict(row) for row in rows],
        }

    except sqlite3.Error as error:
        if "no such table" in str(error).lower():
            return {"awb": normalized_awb, "messages": []}

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve conversation history.",
        )


@app.post("/api/conversations/{awb}/messages")
async def send_customer_message(
    awb: str,
    payload: CustomerMessage,
    request: Request,
    x_api_key: str | None = Header(
        default=None,
        alias="X-API-Key",
    ),
):
    """
    Process a customer message for an eligible NDR shipment.

    Opt-out requests are processed locally before checking TMS eligibility.
    This ensures STOP is honoured even when TMS is unavailable.
    """

    verify_application_key(x_api_key)

    normalized_awb = awb.strip()

    if not normalized_awb:
        raise HTTPException(
            status_code=400,
            detail="AWB is required.",
        )

    # Acquire the reply lock before processing the customer message.
    reply_processing_started = begin_reply_processing(normalized_awb)

    if not reply_processing_started:
        raise HTTPException(
            status_code=409,
            detail="A reply is already being processed for this AWB.",
        )

    try:
        # Detect opt-out before requiring a TMS connection.
        detected = classify_intent(payload.message)
        is_opt_out = detected.get("intent") == "opt_out"

        # STOP is processed locally. Normal messages require TMS.
        tms_client = None

        if not is_opt_out:
            tms_client = get_tms_client(request)

            shipment = await tms_client.get_shipment(normalized_awb)

            if not isinstance(shipment, dict):
                raise HTTPException(
                    status_code=502,
                    detail="TMS returned an invalid shipment response.",
                )

            if shipment.get("status") != "NDR":
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "This shipment is not currently eligible "
                        "for NDR rescue."
                    ),
                )

        state = get_conversation(normalized_awb)

        if state is None:
            state = new_conversation()

        result = await process_customer_message(
            tms_client=tms_client,
            state=state,
            message=payload.message,
            awb=normalized_awb,
        )

        updated_state = result.get("state")

        if not isinstance(updated_state, dict):
            raise HTTPException(
                status_code=500,
                detail="Conversation processing returned an invalid state.",
            )

        save_conversation(normalized_awb, updated_state)

        action = result.get("action", "continue")
        agent_reply = result.get("reply") or "No response was returned."

        save_conversation_messages(
            awb=normalized_awb,
            customer_message=payload.message,
            agent_reply=agent_reply,
            action=action,
            conversation_status=updated_state.get("status"),
            current_step=updated_state.get("step"),
        )

        # Schedule or cancel the reminder and release the reply lock.
        update_conversation_reminder(
            normalized_awb,
            updated_state,
        )

        reply_processing_started = False

        safe_event_names = {
            "opt_out": "CUSTOMER_OPTED_OUT",
            "ignore": "CUSTOMER_MESSAGE_IGNORED",
            "address_updated": "ADDRESS_UPDATED",
            "reattempt_scheduled": "REATTEMPT_SCHEDULED",
            "human_takeover": "HUMAN_TAKEOVER",
            "address_validation_required": "ADDRESS_VALIDATION_STARTED",
            "ask_customer_confirmation": "CUSTOMER_CONFIRMATION_REQUESTED",
            "continue": "CUSTOMER_MESSAGE_PROCESSED",
        }

        record_shipment_event(
            awb=normalized_awb,
            source="conversation",
            event=safe_event_names.get(
                action,
                "CUSTOMER_INTERACTION",
            ),
            status=updated_state.get("status"),
            summary="Customer interaction processed.",
        )

        reminder = get_reminder(normalized_awb)

        return {
            "awb": normalized_awb,
            "reply": agent_reply,
            "action": action,
            "conversation_status": updated_state.get("status"),
            "current_step": updated_state.get("step"),
            "reminder_status": (
                reminder["status"] if reminder else None
            ),
            "reminder_delay_minutes": REMINDER_DELAY_MINUTES,
        }

    except HTTPException:
        if reply_processing_started:
            abort_reply_processing(normalized_awb)
        raise

    except ValueError as error:
        if reply_processing_started:
            abort_reply_processing(normalized_awb)

        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        if reply_processing_started:
            abort_reply_processing(normalized_awb)

        handle_tms_error(error)



def initialize_twilio_inbound_table():
    """Create a table that prevents duplicate processing of Twilio messages."""

    database_path = get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(database_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS twilio_inbound_messages (
                message_sid TEXT PRIMARY KEY,
                received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def claim_twilio_message(message_sid: str) -> bool:
    """Return True only for the first delivery of a Twilio MessageSid."""

    if not message_sid:
        return False

    with sqlite3.connect(get_database_path()) as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO twilio_inbound_messages (message_sid)
            VALUES (?)
            """,
            (message_sid,),
        )
        conn.commit()

    return cursor.rowcount == 1


def twiml_response(message: str = "") -> Response:
    """Build a Twilio-compatible TwiML response for an inbound message."""
    twiml = MessagingResponse()
    if message:
        twiml.message(message)

    return Response(
        content=str(twiml),
        media_type="text/xml",
        status_code=200,
    )


async def send_whatsapp_reply(
    request: Request,
    recipient: str,
    message: str,
) -> Response:
    """Reply directly to the inbound WhatsApp message using TwiML.

    This deliberately bypasses the REST Messages API while we diagnose
    Twilio error 21654. Twilio sends the TwiML message as the webhook reply.
    """
    logger.info(
        "Sending WhatsApp webhook reply using TwiML (recipient: %s).",
        recipient,
    )
    return twiml_response(message)


@app.post("/api/webhooks/twilio/whatsapp")
async def twilio_whatsapp_webhook(request: Request):
    """
    Handle incoming WhatsApp messages from Twilio.

    TWILIO_WEBHOOK_URL must exactly match the public HTTPS URL configured
    in the Twilio Sandbox, including its path.
    """

    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    canonical_url = os.getenv("TWILIO_WEBHOOK_URL")

    if not auth_token or not canonical_url:
        return Response(
            content="Webhook authentication is not configured.",
            status_code=503,
        )

    form = await request.form()
    form_data = {key: str(value) for key, value in form.items()}
    signature = request.headers.get("X-Twilio-Signature", "")

    validator = RequestValidator(auth_token)
    if not validator.validate(canonical_url, form_data, signature):
        return Response(status_code=403)

    sender = form_data.get("From", "").strip()
    body = form_data.get("Body", "").strip()
    message_sid = form_data.get("MessageSid", "").strip()

    if (
        not sender.startswith("whatsapp:+")
        or not body
        or not message_sid
    ):
        return twiml_response(
            "Sorry, I couldn't read your message. Please send it again."
        )

    # A duplicate webhook delivery must never execute a customer action twice.
    if not claim_twilio_message(message_sid):
        return twiml_response()

    session = get_whatsapp_session(sender)

    if session is None:
        create_pending_session(sender)
        return await send_whatsapp_reply(request, sender,
            "Hello! I can help with your delivery. "
            "Please enter your AWB (tracking number) to get started."
        )

    if session["verification_status"] != "verified":
        pending_awb = session.get("awb")

        # Step 1: receive AWB and retrieve the shipment's registered pincode.
        if not pending_awb:
            # A pending session may already exist when the customer sends
            # their first greeting. Do not mistake greetings for an AWB.
            normalized_message = body.strip().lower().strip(".,!?;:")
            greeting_messages = {
                "hi", "hello", "hey", "hii", "hiii",
                "good morning", "good afternoon", "good evening",
                "start", "namaste", "नमस्ते", "வணக்கம்",
            }

            if normalized_message in greeting_messages:
                return await send_whatsapp_reply(request, sender,
                    "Hello! I can help with your delivery. "
                    "Please enter your AWB (tracking number) to get started."
                )

            awb = body.strip()

            if (
                len(awb) < 5
                or len(awb) > 100
                or any(character.isspace() for character in awb)
            ):
                return await send_whatsapp_reply(request, sender,
                    "That tracking number doesn't look valid. "
                    "Please enter your AWB (tracking number)."
                )

            tms_client = get_tms_client(request)

            try:
                shipment = await tms_client.get_shipment(awb)
            except Exception:
                return await send_whatsapp_reply(request, sender,
                    "I can't check that tracking number right now. "
                    "Please try again shortly."
                )

            if (
                not isinstance(shipment, dict)
                or shipment.get("status") != "NDR"
            ):
                return await send_whatsapp_reply(request, sender,
                    "I couldn't find an eligible failed delivery for that AWB. "
                    "Please check the number and try again."
                )

            address = shipment.get("address")
            expected_pincode = (
                address.get("pincode")
                if isinstance(address, dict)
                else None
            )

            if (
                expected_pincode is None
                or not str(expected_pincode).strip().isdigit()
                or len(str(expected_pincode).strip()) != 6
            ):
                return await send_whatsapp_reply(request, sender,
                    "I can't verify this shipment automatically. "
                    "Please contact delivery support."
                )

            if not set_pending_awb(sender, awb):
                return await send_whatsapp_reply(request, sender,
                    "Your verification session expired. "
                    "Please send START to begin again."
                )

            return await send_whatsapp_reply(request, sender,
                "Thank you. Please enter the 6-digit delivery pincode "
                "registered with this shipment."
            )

        # Step 2: compare the entered pincode with the shipment address.
        submitted_pincode = "".join(body.split())

        if (
            not submitted_pincode.isdigit()
            or len(submitted_pincode) != 6
        ):
            return await send_whatsapp_reply(request, sender,
                "Please enter the 6-digit delivery pincode."
            )

        tms_client = get_tms_client(request)

        try:
            shipment = await tms_client.get_shipment(pending_awb)
        except Exception:
            return await send_whatsapp_reply(request, sender,
                "I can't verify the pincode right now. "
                "Please try again shortly."
            )

        address = (
            shipment.get("address")
            if isinstance(shipment, dict)
            else None
        )
        expected_pincode = (
            str(address.get("pincode", "")).strip()
            if isinstance(address, dict)
            else ""
        )

        if (
            not expected_pincode
            or not secrets.compare_digest(
                submitted_pincode,
                expected_pincode,
            )
        ):
            return await send_whatsapp_reply(request, sender,
                "That pincode doesn't match the delivery details. "
                "Please check and enter the correct 6-digit pincode."
            )

        if not verify_whatsapp_session(sender, pending_awb):
            return await send_whatsapp_reply(request, sender,
                "Your verification session expired. "
                "Please send START to begin again."
            )

        return await send_whatsapp_reply(request, sender,
            "Your delivery details have been verified. "
            "How can I help you with your delivery?"
        )

    # Verified sender: process the message using the existing AI workflow.
    normalized_awb = session.get("awb")

    if not normalized_awb:
        return await send_whatsapp_reply(request, sender,
            "Your session needs to be restarted. Please send START."
        )

    if not begin_reply_processing(normalized_awb):
        return await send_whatsapp_reply(request, sender,
            "I'm already processing your previous message. "
            "Please wait a moment."
        )

    try:
        detected = classify_intent(body)
        is_opt_out = detected.get("intent") == "opt_out"
        tms_client = None

        if not is_opt_out:
            tms_client = get_tms_client(request)
            shipment = await tms_client.get_shipment(normalized_awb)

            if (
                not isinstance(shipment, dict)
                or shipment.get("status") != "NDR"
            ):
                abort_reply_processing(normalized_awb)
                return await send_whatsapp_reply(request, sender,
                    "This shipment is no longer eligible for NDR rescue."
                )

        state = get_conversation(normalized_awb)
        if state is None:
            state = new_conversation()

        result = await process_customer_message(
            tms_client=tms_client,
            state=state,
            message=body,
            awb=normalized_awb,
        )

        updated_state = result.get("state")
        if not isinstance(updated_state, dict):
            raise RuntimeError(
                "Conversation processing returned an invalid state."
            )

        save_conversation(normalized_awb, updated_state)

        action = result.get("action", "continue")
        agent_reply = result.get("reply") or "No response was returned."

        save_conversation_messages(
            awb=normalized_awb,
            customer_message=body,
            agent_reply=agent_reply,
            action=action,
            conversation_status=updated_state.get("status"),
            current_step=updated_state.get("step"),
        )

        update_conversation_reminder(normalized_awb, updated_state)

        safe_event_names = {
            "opt_out": "CUSTOMER_OPTED_OUT",
            "ignore": "CUSTOMER_MESSAGE_IGNORED",
            "address_updated": "ADDRESS_UPDATED",
            "reattempt_scheduled": "REATTEMPT_SCHEDULED",
            "human_takeover": "HUMAN_TAKEOVER",
            "address_validation_required": "ADDRESS_VALIDATION_STARTED",
            "ask_customer_confirmation": "CUSTOMER_CONFIRMATION_REQUESTED",
            "continue": "CUSTOMER_MESSAGE_PROCESSED",
        }

        record_shipment_event(
            awb=normalized_awb,
            source="whatsapp",
            event=safe_event_names.get(
                action,
                "CUSTOMER_INTERACTION",
            ),
            status=updated_state.get("status"),
            summary="WhatsApp customer interaction processed.",
        )

        return await send_whatsapp_reply(request, sender, agent_reply)

    except Exception:
        abort_reply_processing(normalized_awb)
        return await send_whatsapp_reply(request, sender,
            "Sorry, I'm having trouble processing your request. "
            "Please try again or contact delivery support."
        )



def ensure_eval_enabled():
    enabled = os.getenv(
        "ENABLE_EVAL_ENDPOINTS",
        "false",
    ).strip().lower()

    if enabled not in {"true", "1", "yes"}:
        raise HTTPException(
            status_code=404,
            detail="Evaluation endpoints are disabled.",
        )


@app.post("/api/eval/conversations")
async def start_eval_conversation(
    payload: EvalStartRequest,
    request: Request,
):
    ensure_eval_enabled()

    awb = payload.awb.strip()

    if not awb:
        raise HTTPException(
            status_code=400,
            detail="AWB is required.",
        )

    key_fingerprint = hashlib.sha256(
        payload.tms_api_key.encode("utf-8")
    ).hexdigest()

    eval_clients = request.app.state.eval_clients
    tms_client = eval_clients.get(key_fingerprint)

    if tms_client is None:
        try:
            tms_client = TMSClient(api_key=payload.tms_api_key)

        except ValueError:
            raise HTTPException(
                status_code=503,
                detail="TMS configuration is incomplete.",
            )

        eval_clients[key_fingerprint] = tms_client

    try:
        shipment = await tms_client.get_shipment(awb)

        if not isinstance(shipment, dict):
            raise HTTPException(
                status_code=502,
                detail="TMS returned an invalid shipment response.",
            )

        if shipment.get("status") != "NDR":
            raise HTTPException(
                status_code=409,
                detail="Shipment is not eligible for NDR rescue.",
            )

        conversation_id = str(uuid.uuid4())

        request.app.state.eval_sessions[conversation_id] = {
            "awb": awb,
            "state": new_conversation(),
            "tms_client": tms_client,
        }

        return {
            "conversation_id": conversation_id,
            "messages": [
                {
                    "text": (
                        "Hello! I'm here to help with your delivery. "
                        "Would you like to reschedule your delivery, "
                        "update your address, or switch to prepaid?"
                    )
                }
            ],
        }

    except HTTPException:
        raise

    except Exception as error:
        handle_tms_error(error)


@app.post("/api/eval/conversations/{conversation_id}/messages")
async def send_eval_message(
    conversation_id: str,
    payload: EvalCustomerMessage,
    request: Request,
):
    ensure_eval_enabled()

    session = request.app.state.eval_sessions.get(conversation_id)

    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Evaluation conversation not found or expired.",
        )

    try:
        result = await process_customer_message(
            tms_client=session["tms_client"],
            state=session["state"],
            message=payload.text,
            awb=session["awb"],
        )

        updated_state = result.get("state")

        if not isinstance(updated_state, dict):
            raise HTTPException(
                status_code=500,
                detail="Conversation processing returned an invalid state.",
            )

        session["state"] = updated_state
        reply = result.get("reply") or "No response was returned."

        return {"messages": [{"text": reply}]}

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )

    except Exception as error:
        handle_tms_error(error)
