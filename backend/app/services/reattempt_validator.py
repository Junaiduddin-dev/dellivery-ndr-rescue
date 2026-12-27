
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import unicodedata


IST = ZoneInfo("Asia/Kolkata")

ALLOWED_SLOTS = {
    "morning",
    "afternoon",
    "evening",
}

SLOT_ALIASES = {
    # Morning
    "morning": "morning",
    "subah": "morning",
    "सुबह": "morning",
    "प्रातः": "morning",
    "காலை": "morning",
    "காலையில்": "morning",

    # Afternoon
    "afternoon": "afternoon",
    "dopahar": "afternoon",
    "दोपहर": "afternoon",
    "दोपहर में": "afternoon",
    "மதியம்": "afternoon",
    "மதியத்தில்": "afternoon",

    # Evening
    "evening": "evening",
    "shaam": "evening",
    "sham": "evening",
    "शाम": "evening",
    "शाम को": "evening",
    "மாலை": "evening",
    "மாலையில்": "evening",
}


def normalize_slot(slot: str) -> str | None:
    """Convert supported English, Hindi, Hinglish and Tamil slot names."""

    if not isinstance(slot, str):
        return None

    normalized = unicodedata.normalize("NFKC", slot).strip().lower()
    normalized = " ".join(normalized.split())

    return SLOT_ALIASES.get(normalized)


def validate_reattempt(
    date_string: str,
    slot: str,
    today: date | None = None,
) -> dict:
    """
    Validate delivery reattempt date and slot.

    Rules:
    - Today to three days ahead (IST).
    - Sunday is not allowed.
    - Only morning, afternoon and evening slots.
    - Supports English, Hindi, Hinglish and Tamil slot names.
    """

    try:
        requested_date = date.fromisoformat(date_string)

        if requested_date.isoformat() != date_string:
            raise ValueError("Date must use YYYY-MM-DD format")

    except (ValueError, TypeError):
        return {
            "valid": False,
            "message": "Invalid date format. Use YYYY-MM-DD.",
        }

    if today is None:
        today = datetime.now(IST).date()

    latest_date = today + timedelta(days=3)

    if requested_date < today:
        return {
            "valid": False,
            "message": "Past dates are not allowed.",
        }

    if requested_date > latest_date:
        return {
            "valid": False,
            "message": "Delivery can only be scheduled within three days.",
        }

    if requested_date.weekday() == 6:
        return {
            "valid": False,
            "message": "Sunday delivery is not available.",
        }

    normalized_slot = normalize_slot(slot)

    if normalized_slot not in ALLOWED_SLOTS:
        return {
            "valid": False,
            "message": "Choose morning, afternoon or evening.",
        }

    return {
        "valid": True,
        "date": requested_date.isoformat(),
        "slot": normalized_slot,
        "message": "Delivery reattempt details are valid.",
    }
