
from typing import Protocol

from backend.app.database.conversation_store import get_conversation
from backend.app.database.reminder_store import (
    claim_due_reminders,
    get_reminder,
    cancel_reminder,
    reserve_reminder_for_sending,
    mark_reminder_sent,
    fail_reminder_delivery,
)


class ReminderAdapter(Protocol):
    """Interface for an outbound customer messaging provider."""

    async def send_reminder(self, awb: str, language: str) -> bool:
        """Send a reminder and return whether delivery was accepted."""
        ...


async def process_due_reminders(
    adapter: ReminderAdapter,
    limit: int = 50,
) -> dict:
    """
    Process reminders whose 30-minute inactivity deadline has passed.

    A reminder must be claimed and atomically reserved for sending
    before the outbound adapter is called.

    Uncertain sending records are never automatically retried.
    """

    claimed_awbs = claim_due_reminders(limit=limit)

    results = {
        "claimed": len(claimed_awbs),
        "sent": 0,
        "cancelled": 0,
        "skipped": 0,
        "failed": 0,
        "details": [],
    }

    for awb in claimed_awbs:
        try:
            reminder = get_reminder(awb)

            if not reminder or reminder["status"] != "claimed":
                results["skipped"] += 1
                continue

            conversation = get_conversation(awb)

            if not conversation or conversation.get("status") != "active":
                cancel_reminder(awb)
                results["cancelled"] += 1
                continue

            # Atomically reserve the reminder before outbound delivery.
            # A customer cancellation that wins before this transition
            # prevents the message from being sent.
            reserved = reserve_reminder_for_sending(awb)

            if not reserved:
                results["skipped"] += 1
                results["details"].append({
                    "awb": awb,
                    "status": "reservation_lost",
                })
                continue

            language = conversation.get("language") or "english"

            delivered = await adapter.send_reminder(
                awb=awb,
                language=language,
            )

            if delivered is not True:
                fail_reminder_delivery(awb)
                results["failed"] += 1
                results["details"].append({
                    "awb": awb,
                    "status": "delivery_uncertain",
                })
                continue

            marked_sent = mark_reminder_sent(awb)

            if marked_sent:
                results["sent"] += 1
                results["details"].append({
                    "awb": awb,
                    "status": "sent",
                })
            else:
                fail_reminder_delivery(awb)
                results["failed"] += 1
                results["details"].append({
                    "awb": awb,
                    "status": "sent_but_status_update_failed",
                })

        except Exception as error:
            # Do not retry automatically: the provider may have
            # accepted the message before the exception occurred.
            fail_reminder_delivery(awb)
            results["failed"] += 1
            results["details"].append({
                "awb": awb,
                "status": "delivery_uncertain",
                "error_type": type(error).__name__,
            })

    return results
