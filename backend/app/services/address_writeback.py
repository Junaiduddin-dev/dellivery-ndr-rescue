
from backend.app.services.address_validator import (
    validate_customer_address,
)


async def process_address_update(
    tms_client,
    awb: str,
    address: dict,
    confirmed: bool = False,
    idempotency_key: str | None = None,
) -> dict:
    """
    Safely validate and update a shipment address.
    """

    if not isinstance(awb, str) or not awb.strip():
        return {
            "status": "rejected",
            "action": "none",
            "message": "A valid shipment reference is required.",
        }

    validation = await validate_customer_address(
        tms_client,
        address,
    )

    if not validation["valid"]:
        return {
            "status": "rejected",
            "action": "none",
            "message": validation["message"],
        }

    verified_address = validation["address"]

    if not confirmed:
        return {
            "status": "awaiting_confirmation",
            "action": "ask_customer_confirmation",
            "address": verified_address,
            "message": (
                "Please confirm your updated delivery address: "
                f"{verified_address['line1']}, "
                f"{verified_address['landmark']}, "
                f"{verified_address['city']}, "
                f"{verified_address['pincode']}. "
                "Reply YES to confirm or NO to cancel."
            ),
        }

    try:
        result = await tms_client.update_address(
            awb=awb,
            line1=verified_address["line1"],
            landmark=verified_address["landmark"],
            city=verified_address["city"],
            pincode=verified_address["pincode"],
            idempotency_key=idempotency_key,
        )

    except Exception:
        return {
            "status": "failed",
            "action": "human_takeover",
            "message": (
                "We could not update your address right now. "
                "Our support team will assist you."
            ),
        }

    return {
        "status": "success",
        "action": "address_updated",
        "address": verified_address,
        "tms_result": result,
        "message": "Your delivery address has been updated successfully.",
    }
