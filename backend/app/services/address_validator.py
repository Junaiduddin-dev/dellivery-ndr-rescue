
import re


INDIAN_STATE_SUFFIXES = {
    "andhra pradesh",
    "arunachal pradesh",
    "assam",
    "bihar",
    "chhattisgarh",
    "goa",
    "gujarat",
    "haryana",
    "himachal pradesh",
    "jharkhand",
    "karnataka",
    "kerala",
    "madhya pradesh",
    "maharashtra",
    "manipur",
    "meghalaya",
    "mizoram",
    "nagaland",
    "odisha",
    "punjab",
    "rajasthan",
    "sikkim",
    "tamil nadu",
    "telangana",
    "tripura",
    "uttar pradesh",
    "uttarakhand",
    "west bengal",
    "andaman and nicobar islands",
    "chandigarh",
    "dadra and nagar haveli and daman and diu",
    "delhi",
    "jammu and kashmir",
    "ladakh",
    "lakshadweep",
    "puducherry",
}


def clean_address_line1(line1: str, city: str) -> str:
    """Remove duplicated city, state and embedded pincode suffixes."""

    parts = [part.strip() for part in line1.split(",") if part.strip()]

    while parts:
        last = parts[-1].strip()
        normalized = last.casefold()

        if re.fullmatch(r"\d{6}", last):
            parts.pop()
            continue

        if normalized == city.strip().casefold():
            parts.pop()
            continue

        if normalized in INDIAN_STATE_SUFFIXES:
            parts.pop()
            continue

        break

    return ", ".join(parts).strip(" ,")


async def validate_customer_address(
    tms_client,
    address: dict,
) -> dict:
    """
    Validate required address fields and check pincode
    validity and serviceability through the TMS.

    Does not update the shipment.
    """

    if not isinstance(address, dict):
        return {
            "valid": False,
            "serviceable": False,
            "message": "Please provide valid address details.",
        }

    required_fields = ["line1", "landmark", "city", "pincode"]

    for field in required_fields:
        value = address.get(field)

        if not isinstance(value, str) or not value.strip():
            return {
                "valid": False,
                "serviceable": False,
                "message": f"Missing required address field: {field}.",
            }

    city = address["city"].strip()
    line1 = clean_address_line1(address["line1"].strip(), city)
    landmark = address["landmark"].strip()
    pincode = address["pincode"].strip()

    if len(line1) < 5:
        return {
            "valid": False,
            "serviceable": False,
            "message": (
                "Please provide only your house number and street address."
            ),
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

    try:
        pincode_result = await tms_client.check_pincode(pincode)
    except Exception:
        return {
            "valid": False,
            "serviceable": False,
            "message": (
                "We could not verify this pincode right now. "
                "Please try again later."
            ),
        }

    if not isinstance(pincode_result, dict):
        return {
            "valid": False,
            "serviceable": False,
            "message": "We could not verify this pincode right now.",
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
