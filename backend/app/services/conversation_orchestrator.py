
from backend.app.agents.conversation_manager import process_message
from backend.app.agents.intent_classifier import classify_intent
from backend.app.agents.llm_intent_classifier import (
    classify_intent_with_gemini,
)

from backend.app.database.operation_store import (
    claim_operation,
    create_operation_key,
    update_operation,
)

from backend.app.services.address_workflow import (
    prepare_address_confirmation,
    confirm_address_update,
)

from backend.app.services.reattempt_workflow import (
    confirm_reattempt,
)


async def execute_tms_operation(
    tms_client,
    state: dict,
    awb: str,
    action: str,
    payload: dict | None = None,
) -> dict:
    """
    Execute a TMS write using persistent operation tracking.

    STOP is handled specially: local opt-out is immediate and permanent
    for this conversation, even if TMS writeback fails.
    """

    payload = payload or {}

    if action == "opt_out":
        state["status"] = "opted_out"
        state["step"] = None
        state["data"] = {}

        opt_out_response = {
            "state": state,
            "action": "opt_out",
            "reply": "You will no longer receive delivery messages from us.",
        }

        if not isinstance(awb, str) or not awb.strip():
            return opt_out_response

        operation_key = None

        try:
            operation_key = create_operation_key(
                awb=awb,
                action=action,
                payload=payload,
            )

            claim = claim_operation(
                operation_key=operation_key,
                action=action,
            )

            if not claim["claimed"]:
                return opt_out_response

            await tms_client.opt_out(
                awb=awb,
                idempotency_key=operation_key,
            )

            update_operation(
                operation_key,
                "succeeded",
                {"status": "success"},
            )

        except Exception:
            if operation_key is not None:
                try:
                    update_operation(
                        operation_key,
                        "uncertain",
                        {"reason": "tms_opt_out_write_exception"},
                    )
                except Exception:
                    pass

        return opt_out_response

    if not isinstance(awb, str) or not awb.strip():
        state["status"] = "human_takeover"
        state["step"] = None

        return {
            "state": state,
            "action": "human_takeover",
            "reply": (
                "We could not verify your shipment. "
                "Our support team will assist you."
            ),
        }

    operation_key = create_operation_key(
        awb=awb,
        action=action,
        payload=payload,
    )

    claim = claim_operation(
        operation_key=operation_key,
        action=action,
    )

    if not claim["claimed"]:
        state["status"] = "human_takeover"
        state["step"] = None

        if claim["status"] == "succeeded":
            return {
                "state": state,
                "action": "already_processed",
                "reply": "This request has already been processed.",
            }

        return {
            "state": state,
            "action": "human_takeover",
            "reply": (
                "Your request needs verification. "
                "Our support team will assist you."
            ),
        }

    try:
        if action == "prepaid":
            await tms_client.switch_to_prepaid(
                awb=awb,
                idempotency_key=operation_key,
            )

        elif action == "rto":
            await tms_client.mark_rto(
                awb=awb,
                reason=payload["reason"],
                idempotency_key=operation_key,
            )

        else:
            raise ValueError("Unsupported TMS operation")

        update_operation(
            operation_key,
            "succeeded",
            {"status": "success"},
        )

        if action == "prepaid":
            state["status"] = "closed"
            return {
                "state": state,
                "action": "prepaid_switched",
                "reply": (
                    "Your payment mode has been changed to prepaid. "
                    "Please use the official payment link sent by the delivery system."
                ),
            }

        if action == "rto":
            state["status"] = "closed"
            return {
                "state": state,
                "action": "rto_marked",
                "reply": "Your return request has been submitted successfully.",
            }

    except Exception:
        update_operation(
            operation_key,
            "uncertain",
            {"reason": "tms_write_exception"},
        )

        state["status"] = "human_takeover"
        state["step"] = None

        return {
            "state": state,
            "action": "human_takeover",
            "reply": (
                "We could not confirm your request. "
                "Our support team will verify it and assist you."
            ),
        }


async def process_customer_message(
    tms_client,
    state: dict,
    message: str,
    awb: str,
) -> dict:
    """
    Connect the conversation manager to persistent TMS workflows.

    Gemini is used only when the deterministic classifier cannot
    identify a new intent. Existing conversation steps and all
    TMS operations remain controlled by deterministic workflows.
    """

    if not isinstance(message, str) or not message.strip():
        return process_message(state, message)

    # Always check STOP locally before any AI call or other workflow.
    detected = classify_intent(message)

    if detected["intent"] == "opt_out":
        result = process_message(state, message)

        if result.get("action") != "opt_out":
            return result

        return await execute_tms_operation(
            tms_client=tms_client,
            state=result["state"],
            awb=awb,
            action="opt_out",
        )

    current_step = state.get("step")

    # Existing confirmation workflows take priority over AI intent detection.
    if current_step == "awaiting_address_confirmation":
        return await confirm_address_update(
            tms_client=tms_client,
            state=state,
            awb=awb,
            customer_answer=message,
        )

    if current_step == "awaiting_reattempt_confirmation":
        return await confirm_reattempt(
            tms_client=tms_client,
            state=state,
            awb=awb,
            customer_answer=message,
        )

    # Only ask Gemini to interpret an unknown message at the start
    # of a conversation, not while collecting workflow details.
    if current_step is None and detected["intent"] == "unknown":
        ai_detected = await classify_intent_with_gemini(message)

        if ai_detected.get("intent") != "unknown":
            detected = ai_detected

    result = process_message(
        state,
        message,
        detected_intent=detected,
    )

    if result.get("action") == "address_validation_required":
        return await prepare_address_confirmation(
            tms_client=tms_client,
            state=result["state"],
            awb=awb,
        )

    if result.get("action") == "prepaid_requested":
        return await execute_tms_operation(
            tms_client=tms_client,
            state=result["state"],
            awb=awb,
            action="prepaid",
        )

    if result.get("action") == "rto_requested":
        original_intent = result["state"].get("intent")

        reason = (
            "customer_not_ordered"
            if original_intent == "not_ordered"
            else "customer_refused_delivery"
        )

        return await execute_tms_operation(
            tms_client=tms_client,
            state=result["state"],
            awb=awb,
            action="rto",
            payload={"reason": reason},
        )

    return result
