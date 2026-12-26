
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")

ALLOWED_SLOTS = {
    "morning",
    "afternoon",
    "evening",
}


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

    if not isinstance(slot, str):
        return {
            "valid": False,
            "message": "Choose morning, afternoon or evening.",
        }

    normalized_slot = slot.strip().lower()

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
