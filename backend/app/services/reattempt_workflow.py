
import logging
from copy import deepcopy

from backend.app.database.operation_store import (
    claim_operation,
    create_operation_key,
    update_operation,
)
from backend.app.services.reattempt_validator import validate_reattempt


logger = logging.getLogger(__name__)


YES_ANSWERS = {
    "yes",
    "yes please",
    "haan",
    "han",
    "ji haan",
}

NO_ANSWERS = {
    "no",
    "no thanks",
    "nahi",
    "na",
}


async def confirm_reattempt(
    tms_client,
    state: dict,
    awb: str,
    customer_answer: str,
) -> dict:
    """
    Confirm and schedule a delivery reattempt.

    Persistent idempotency prevents duplicate TMS writes.
    Uncertain TMS outcomes are escalated to human support.
    """

    state = deepcopy(state)

    if state.get("status") != "active":
        return {
            "state": state,
            "action": "rejected",
            "reply": "This conversation is not active.",
        }

    if state.get("step") != "awaiting_reattempt_confirmation":
        return {
            "state": state,
            "action": "rejected",
            "reply": "There is no pending reattempt confirmation.",
        }

    if not isinstance(customer_answer, str):
        return {
            "state": state,
            "action": "ask_customer_confirmation",
            "reply": "Please reply YES to confirm or NO to cancel.",
        }

    answer = customer_answer.strip().lower()

    if answer in NO_ANSWERS:
        state["status"] = "closed"
        state["step"] = None

        return {
            "state": state,
            "action": "reattempt_cancelled",
            "reply": "Understood. Your delivery reattempt was not scheduled.",
        }

    if answer not in YES_ANSWERS:
        return {
            "state": state,
            "action": "ask_customer_confirmation",
            "reply": "Please reply YES to confirm or NO to cancel.",
        }

    data = state.get("data", {})

    requested_date = data.get("date")
    requested_slot = data.get("slot")

    validation = validate_reattempt(
        requested_date,
        requested_slot,
    )

    if not validation["valid"]:
        return {
            "state": state,
            "action": "reattempt_rejected",
            "reply": validation["message"],
        }

    if not isinstance(awb, str) or not awb.strip():
        state["status"] = "human_takeover"
        state["step"] = None

        return {
            "state": state,
            "action": "human_takeover",
            "reply": "We could not verify your shipment. Our support team will assist you.",
        }

    normalized_date = validation["date"]
    normalized_slot = validation["slot"]

    # The operation key contains a hash, not customer PII.
    operation_key = create_operation_key(
        awb=awb,
        action="reattempt",
        payload={
            "date": normalized_date,
            "slot": normalized_slot,
        },
    )

    claim = claim_operation(
        operation_key=operation_key,
        action="reattempt",
    )

    # Never repeat an operation that has already been claimed.
    if not claim["claimed"]:
        state["status"] = "human_takeover"
        state["step"] = None

        if claim["status"] == "succeeded":
            return {
                "state": state,
                "action": "already_scheduled",
                "reply": "This delivery reattempt has already been processed.",
            }

        return {
            "state": state,
            "action": "human_takeover",
            "reply": (
                "Your delivery request is already being processed "
                "or needs verification. Our support team will assist you."
            ),
        }

    try:
        result = await tms_client.schedule_reattempt(
            awb=awb,
            date=normalized_date,
            slot=normalized_slot,
            note="Customer confirmed delivery reattempt.",
            idempotency_key=operation_key,
        )

        update_operation(
            operation_key,
            "succeeded",
            {"status": "success"},
        )

        state["status"] = "closed"
        state["step"] = None
        state["data"]["reattempt_scheduled"] = True

        return {
            "state": state,
            "action": "reattempt_scheduled",
            "reply": "Your delivery reattempt has been scheduled successfully.",
            "result": result,
        }

    except Exception as error:
        # Log the actual exception for backend diagnosis.
        logger.exception(
            "Reattempt TMS write failed. Error type: %s",
            type(error).__name__,
        )

        # A timeout may happen after TMS has already accepted the write.
        # Never automatically retry an uncertain operation.
        update_operation(
            operation_key,
            "uncertain",
            {"reason": "write_result_uncertain"},
        )

        state["status"] = "human_takeover"
        state["step"] = None

        return {
            "state": state,
            "action": "human_takeover",
            "reply": (
                "We could not confirm your delivery booking. "
                "Our support team will verify it and assist you."
            ),
        }
