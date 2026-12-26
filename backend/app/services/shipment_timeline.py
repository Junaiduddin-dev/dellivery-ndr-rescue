
from datetime import datetime, timezone
import re


def _parse_timestamp(value):
    """Convert supported timestamp strings into sortable datetimes."""

    if not isinstance(value, str) or not value.strip():
        return None

    try:
        parsed = datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed

    except ValueError:
        return None


def _safe_event_code(value):
    """
    Keep only simple event codes.
    Do not expose arbitrary text that might contain customer PII.
    """

    if not isinstance(value, str):
        return None

    cleaned = value.strip().upper()

    if re.fullmatch(r"[A-Z0-9_ -]{1,80}", cleaned):
        return cleaned

    return None


def _normalize_tms_event(event):
    if not isinstance(event, dict):
        return None

    timestamp = (
        event.get("at")
        or event.get("timestamp")
        or event.get("created_at")
    )

    event_name = (
        event.get("event")
        or event.get("event_type")
        or "UNKNOWN_EVENT"
    )

    detail = _safe_event_code(event.get("detail"))

    normalized = {
        "source": "tms",
        "timestamp": timestamp if _parse_timestamp(timestamp) else None,
        "event": _safe_event_code(event_name) or "UNKNOWN_EVENT",
    }

    if detail:
        normalized["detail"] = detail

    return normalized


def _normalize_conversation_event(event):
    """
    Conversation events must contain an application-generated summary.
    Raw customer messages are deliberately not included.
    """

    if not isinstance(event, dict):
        return None

    timestamp = (
        event.get("timestamp")
        or event.get("created_at")
    )

    event_name = _safe_event_code(
        event.get("event") or event.get("event_type")
    )

    summary = event.get("summary")

    if not isinstance(summary, str):
        summary = None

    # Keep summaries short and reject suspiciously formatted content.
    if summary:
        summary = summary.strip()[:160]

        if re.search(r"\b\d{10}\b", summary):
            summary = "Customer interaction recorded."

    return {
        "source": "conversation",
        "timestamp": timestamp if _parse_timestamp(timestamp) else None,
        "event": event_name or "CUSTOMER_INTERACTION",
        "summary": summary or "Customer interaction recorded.",
    }


def _normalize_operation_event(event):
    if not isinstance(event, dict):
        return None

    timestamp = (
        event.get("timestamp")
        or event.get("created_at")
    )

    action = _safe_event_code(event.get("action"))
    status = _safe_event_code(event.get("status"))

    return {
        "source": "operation",
        "timestamp": timestamp if _parse_timestamp(timestamp) else None,
        "event": action or "OPERATION",
        "status": status or "UNKNOWN",
    }


def build_shipment_timeline(
    shipment: dict,
    conversation_events: list | None = None,
    operation_events: list | None = None,
) -> dict:
    """
    Build one chronological timeline from TMS and application events.

    Customer messages, phone numbers, and address fields are not copied.
    """

    if not isinstance(shipment, dict):
        raise ValueError("Shipment data must be a dictionary.")

    awb = shipment.get("awb") or shipment.get("tracking_number")

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("Shipment AWB is missing.")

    events = []

    tms_events = shipment.get("timeline", [])

    if isinstance(tms_events, list):
        for event in tms_events:
            normalized = _normalize_tms_event(event)

            if normalized:
                events.append(normalized)

    for event in conversation_events or []:
        normalized = _normalize_conversation_event(event)

        if normalized:
            events.append(normalized)

    for event in operation_events or []:
        normalized = _normalize_operation_event(event)

        if normalized:
            events.append(normalized)

    # Valid timestamps first, in chronological order.
    events.sort(
        key=lambda event: (
            _parse_timestamp(event["timestamp"]) is None,
            _parse_timestamp(event["timestamp"])
            or datetime.max.replace(tzinfo=timezone.utc),
        )
    )

    return {
        "awb": awb,
        "shipment_status": shipment.get("status", "unknown"),
        "event_count": len(events),
        "events": events,
    }


async def get_shipment_timeline(
    tms_client,
    awb: str,
    conversation_events: list | None = None,
    operation_events: list | None = None,
) -> dict:
    """Fetch shipment details from TMS and build its timeline."""

    if not isinstance(awb, str) or not awb.strip():
        raise ValueError("A valid AWB is required.")

    shipment = await tms_client.get_shipment(awb.strip())

    if not isinstance(shipment, dict):
        raise ValueError("TMS returned an invalid shipment response.")

    return build_shipment_timeline(
        shipment=shipment,
        conversation_events=conversation_events,
        operation_events=operation_events,
    )
