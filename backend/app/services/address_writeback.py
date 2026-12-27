
from backend.app.services.address_validator import (
    validate_customer_address,
)


def _address_matches(actual: dict, expected: dict) -> bool:
    """Compare all address fields returned by the TMS."""

    if not isinstance(actual, dict):
        return False

    for field in ("line1", "landmark", "city", "pincode"):
        actual_value = actual.get(field)

        if actual_value is None:
            return False

        if str(actual_value).strip().casefold() != str(
            expected[field]
        ).strip().casefold():
            return False

    return True


async def process_address_update(
    tms_client,
    awb: str,
    address: dict,
    confirmed: bool = False,
    idempotency_key: str | None = None,
) -> dict:
    """Validate, confirm, write and independently verify an address."""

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
        await tms_client.update_address(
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
                "We could not confirm the address update. "
                "Our support team will verify it and assist you."
            ),
        }

    # A successful POST response alone is not proof that the
    # correct address was saved. Read the shipment back.
    try:
        shipment = await tms_client.get_shipment(awb)

        if not isinstance(shipment, dict):
            raise ValueError("Unexpected shipment response.")

        saved_address = shipment.get("address")

        if not _address_matches(saved_address, verified_address):
            return {
                "status": "verification_failed",
                "action": "human_takeover",
                "message": (
                    "We could not verify the saved delivery address. "
                    "Our support team will check it and assist you."
                ),
            }

    except Exception:
        return {
            "status": "verification_failed",
            "action": "human_takeover",
            "message": (
                "We could not verify the saved delivery address. "
                "Our support team will check it and assist you."
            ),
        }

    return {
        "status": "success",
        "action": "address_updated",
        "address": verified_address,
        "message": "Your delivery address has been updated successfully.",
    }
