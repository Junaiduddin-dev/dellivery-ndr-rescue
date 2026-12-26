
import re


async def validate_customer_address(
    tms_client,
    address: dict,
) -> dict:
    """
    Validate required address fields and check pincode
    validity and serviceability through the TMS.

    Does not update the shipment.
    """

    required_fields = [
        "line1",
        "landmark",
        "city",
        "pincode",
    ]

    # Check that all required fields are present.
    for field in required_fields:
        value = address.get(field)

        if not isinstance(value, str) or not value.strip():
            return {
                "valid": False,
                "serviceable": False,
                "message": f"Missing required address field: {field}.",
            }

    line1 = address["line1"].strip()
    landmark = address["landmark"].strip()
    city = address["city"].strip()
    pincode = address["pincode"].strip()

    # Basic address checks.
    if len(line1) < 5:
        return {
            "valid": False,
            "serviceable": False,
            "message": "Please provide a more complete house and street address.",
        }

    if len(landmark) < 2:
        return {
            "valid": False,
            "serviceable": False,
            "message": "Please provide a nearby landmark.",
        }

    if len(city) < 2:
        return {
            "valid": False,
            "serviceable": False,
            "message": "Please provide a valid city name.",
        }

    if not re.fullmatch(r"\d{6}", pincode):
        return {
            "valid": False,
            "serviceable": False,
            "message": "Pincode must contain exactly six digits.",
        }

    # Check pincode with the TMS.
    try:
        pincode_result = await tms_client.check_pincode(pincode)

    except Exception:
        return {
            "valid": False,
            "serviceable": False,
            "message": "We could not verify this pincode right now. Please try again later.",
        }

    if not pincode_result.get("valid", False):
        return {
            "valid": False,
            "serviceable": False,
            "message": "This pincode is not valid. Please check it.",
        }

    if not pincode_result.get("serviceable", False):
        return {
            "valid": False,
            "serviceable": False,
            "message": "Delivery is not available at this pincode.",
        }

    return {
        "valid": True,
        "serviceable": True,
        "address": {
            "line1": line1,
            "landmark": landmark,
            "city": city,
            "pincode": pincode,
        },
        "message": "Address details and pincode serviceability verified.",
    }
