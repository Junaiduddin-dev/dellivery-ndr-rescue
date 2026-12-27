
from copy import deepcopy

from backend.app.database.operation_store import (
    claim_operation,
    create_operation_key,
    update_operation,
)
from backend.app.services.address_writeback import (
    process_address_update,
)


async def prepare_address_confirmation(
    tms_client,
    state: dict,
    awb: str,
) -> dict:
    state = deepcopy(state)

    if state.get("status") != "active":
        return {
            "state": state,
            "action": "rejected",
            "reply": "This conversation is not active.",
        }

    if state.get("step") != "address_ready_for_validation":
        return {
            "state": state,
            "action": "rejected",
            "reply": "Address details have not been collected yet.",
        }

    result = await process_address_update(
        tms_client=tms_client,
        awb=awb,
        address=state.get("data", {}),
        confirmed=False,
    )

    if result["status"] != "awaiting_confirmation":
        state["step"] = "awaiting_address_correction"

        return {
            "state": state,
            "action": result["action"],
            "reply": result["message"],
        }

    # IMPORTANT:
    # Save the validated and cleaned address into conversation state.
    # The confirmation step must use these exact values.
    state["data"].update(result["address"])

    state["step"] = "awaiting_address_confirmation"
    state["data"]["address_confirmation_pending"] = True

    return {
        "state": state,
        "action": "ask_customer_confirmation",
        "reply": result["message"],
    }


async def confirm_address_update(
    tms_client,
    state: dict,
    awb: str,
    customer_answer: str,
) -> dict:
    state = deepcopy(state)

    if state.get("status") != "active":
        return {
            "state": state,
            "action": "rejected",
            "reply": "This conversation is not active.",
        }

    if state.get("step") != "awaiting_address_confirmation":
        return {
            "state": state,
            "action": "rejected",
            "reply": "There is no pending address confirmation.",
        }

    if not state.get("data", {}).get("address_confirmation_pending"):
        return {
            "state": state,
            "action": "rejected",
            "reply": "No address confirmation is pending.",
        }

    if not isinstance(customer_answer, str):
        return {
            "state": state,
            "action": "ask_customer_confirmation",
            "reply": "Please reply YES to confirm the address or NO to cancel.",
        }

    answer = customer_answer.strip().casefold()

    yes_answers = {
        "yes",
        "yes please",
        "haan",
        "han",
        "ji haan",
        "हाँ",
        "हां",
        "ஆம்",
    }

    no_answers = {
        "no",
        "no thanks",
        "nahi",
        "na",
        "नहीं",
        "இல்லை",
    }

    if answer in no_answers:
        state["step"] = None
        state["data"]["address_confirmation_pending"] = False
        state["status"] = "closed"

        return {
            "state": state,
            "action": "address_update_cancelled",
            "reply": "Understood. Your delivery address has not been changed.",
        }

    if answer not in yes_answers:
        return {
            "state": state,
            "action": "ask_customer_confirmation",
            "reply": "Please reply YES to confirm the address or NO to cancel.",
        }

    address = {
        "line1": state["data"]["line1"].strip(),
        "landmark": state["data"]["landmark"].strip(),
        "city": state["data"]["city"].strip(),
        "pincode": state["data"]["pincode"].strip(),
    }

    operation_key = create_operation_key(
        awb=awb,
        action="address_update",
        payload=address,
    )

    claim = claim_operation(
        operation_key=operation_key,
        action="address_update",
    )

    if not claim["claimed"]:
        state["status"] = "human_takeover"
        state["step"] = None
        state["data"]["address_confirmation_pending"] = False

        if claim["status"] == "succeeded":
            return {
                "state": state,
                "action": "already_updated",
                "reply": "This address update has already been processed.",
            }

        return {
            "state": state,
            "action": "human_takeover",
            "reply": (
                "This address update is already being processed "
                "or needs verification. Our support team will assist you."
            ),
        }

    state["data"]["address_confirmation_pending"] = False

    try:
        result = await process_address_update(
            tms_client=tms_client,
            awb=awb,
            address=address,
            confirmed=True,
            idempotency_key=operation_key,
        )

        if result["status"] == "success":
            update_operation(
                operation_key,
                "succeeded",
                {"status": "success"},
            )

            state["status"] = "closed"
            state["step"] = None
            state["data"]["address_updated"] = True

            return {
                "state": state,
                "action": "address_updated",
                "reply": result["message"],
            }

        if result["status"] in {"rejected", "verification_failed"}:
            update_operation(
                operation_key,
                "uncertain",
                {"reason": result["status"]},
            )

            state["status"] = "human_takeover"
            state["step"] = None

            return {
                "state": state,
                "action": "human_takeover",
                "reply": result["message"],
            }

        update_operation(
            operation_key,
            "uncertain",
            {"reason": "write_result_uncertain"},
        )

    except Exception:
        update_operation(
            operation_key,
            "uncertain",
            {"reason": "write_exception"},
        )

    state["status"] = "human_takeover"
    state["step"] = None

    return {
        "state": state,
        "action": "human_takeover",
        "reply": (
            "We could not confirm the address update. "
            "Our support team will verify it and assist you."
        ),
    }
