
import asyncio
import logging
import os

from twilio.rest import Client

from backend.app.database.whatsapp_session_store import (
    get_verified_phone_for_awb,
)

logger = logging.getLogger(__name__)


class TwilioMessagingAdapter:
    """Send WhatsApp messages using Twilio Account SID authentication."""

    def __init__(self):
        account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        whatsapp_from = os.getenv("TWILIO_WHATSAPP_FROM")

        missing = [
            name
            for name, value in {
                "TWILIO_ACCOUNT_SID": account_sid,
                "TWILIO_AUTH_TOKEN": auth_token,
                "TWILIO_WHATSAPP_FROM": whatsapp_from,
            }.items()
            if not value
        ]

        if missing:
            raise ValueError(
                "Missing Twilio configuration: "
                + ", ".join(missing)
            )

        if not whatsapp_from.startswith("whatsapp:+"):
            raise ValueError(
                "TWILIO_WHATSAPP_FROM must use whatsapp:+countrycode format."
            )

        # Use the authentication method verified successfully.
        self.client = Client(account_sid, auth_token)
        self.whatsapp_from = whatsapp_from

        logger.info("Twilio Messaging adapter initialized successfully.")

    async def send_message(
        self,
        phone_number: str,
        body: str,
    ) -> str:
        """Send an immediate WhatsApp reply to a customer."""

        if not phone_number or not body:
            raise ValueError("Phone number and message body are required.")

        to_number = phone_number.strip()

        if not to_number.startswith("whatsapp:"):
            to_number = f"whatsapp:{to_number}"

        try:
            message = await asyncio.to_thread(
                self.client.messages.create,
                from_=self.whatsapp_from,
                to=to_number,
                body=body,
            )

            logger.info(
                "Twilio accepted WhatsApp message. SID: %s",
                message.sid,
            )

            return message.sid

        except Exception as error:
            logger.error(
                "Twilio WhatsApp send failed. Error type: %s; "
                "status: %s; code: %s",
                type(error).__name__,
                getattr(error, "status", None),
                getattr(error, "code", None),
            )
            raise

    @staticmethod
    def build_reminder_message(language: str) -> str:
        messages = {
            "english": (
                "Hello! We are following up about your delivery. "
                "Please reply if you need help with your delivery."
            ),
            "en": (
                "Hello! We are following up about your delivery. "
                "Please reply if you need help with your delivery."
            ),
            "hindi": (
                "नमस्ते! हम आपकी डिलीवरी के बारे में जानकारी ले रहे हैं। "
                "यदि आपको सहायता चाहिए, तो कृपया जवाब दें।"
            ),
            "hi": (
                "नमस्ते! हम आपकी डिलीवरी के बारे में जानकारी ले रहे हैं। "
                "यदि आपको सहायता चाहिए, तो कृपया जवाब दें।"
            ),
            "tamil": (
                "வணக்கம்! உங்கள் டெலிவரி குறித்து தொடர்பு கொள்கிறோம். "
                "உதவி தேவைப்பட்டால் பதிலளிக்கவும்."
            ),
            "ta": (
                "வணக்கம்! உங்கள் டெலிவரி குறித்து தொடர்பு கொள்கிறோம். "
                "உதவி தேவைப்பட்டால் பதிலளிக்கவும்."
            ),
        }

        normalized = (language or "english").strip().lower()
        return messages.get(normalized, messages["english"])

    async def send_reminder(
        self,
        awb: str,
        language: str,
    ) -> bool:
        """Send a reminder only to a verified WhatsApp recipient."""

        phone_number = get_verified_phone_for_awb(awb)

        if not phone_number:
            logger.warning(
                "No verified WhatsApp recipient found for AWB %s.",
                awb,
            )
            return False

        body = self.build_reminder_message(language)

        try:
            await self.send_message(phone_number, body)
            return True

        except Exception:
            logger.exception(
                "Twilio reminder delivery failed for AWB %s.",
                awb,
            )
            raise