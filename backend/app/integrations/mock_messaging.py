
class MockMessagingAdapter:
    """
    Development-only messaging adapter.

    It records simulated deliveries in memory.
    It does not send real WhatsApp or SMS messages.
    """

    def __init__(self):
        self.sent_messages = []

    async def send_reminder(self, awb: str, language: str) -> bool:
        message = {
            "awb": awb,
            "language": language,
            "message_type": "delivery_reminder",
            "status": "simulated",
        }

        self.sent_messages.append(message)

        print(
            f"[MOCK REMINDER] AWB={awb} "
            f"Language={language}"
        )

        return True
