
import re
import unicodedata


INTENT_KEYWORDS = {
    "opt_out": [
        "stop",
        "unsubscribe",
        "don't message",
        "do not message",
        "dont message",
        "remove my number",
        "बंद करो",
        "मैसेज मत करो",
        "செய்தி அனுப்பாதே",
        "நிறுத்து",
    ],

    "reschedule": [
        "reschedule",
        "another day",
        "deliver tomorrow",
        "deliver later",
        "change delivery date",
        "come tomorrow",
        "kal dopahar ko bhej do",
        "kal dopahar mein aa jao",
        "kal dopahar",
        "\u0ba8\u0bbe\u0bb3\u0bc8 \u0bae\u0bb1\u0bc1\u0ba8\u0bbe\u0bb3\u0bcd \u0bae\u0bbe\u0bb2\u0bc8 \u0bb5\u0bbe\u0bb0\u0bc1\u0b99\u0bcd\u0b95\u0bb3",
        "\u0ba8\u0bbe\u0bb3\u0bc8 \u0bae\u0bb1\u0bc1\u0ba8\u0bbe\u0bb3\u0bcd \u0bae\u0ba4\u0bbf\u0baf\u0bae\u0bcd \u0b85\u0ba9\u0bc1\u0baa\u0bcd\u0baa\u0bc1\u0b99\u0bcd\u0b95\u0bb3",
        "\u0ba8\u0bbe\u0bb3\u0bc8 \u0bae\u0ba4\u0bbf\u0baf\u0bae\u0bcd \u0bb5\u0bbe\u0bb0\u0bc1\u0b99\u0bcd\u0b95\u0bb3",
        "\u092a\u0930\u0938\u094b\u0902",
        "\u0915\u0932 \u0936\u093e\u092e \u0915\u094b \u092d\u0947\u091c \u0926\u0940\u091c\u093f\u090f",
        "\u092a\u0930\u0938\u094b\u0902 \u0936\u093e\u092e \u092e\u0947\u0902 \u0906 \u091c\u093e\u0907\u090f",
        "\u0ba8\u0bbe\u0bb3\u0bc8 \u0bae\u0bbe\u0bb2\u0bc8 \u0bb5\u0bbe\u0bb0\u0bc1\u0b99\u0bcd\u0b95\u0bb3",
        "\u0ba8\u0bbe\u0bb3\u0bc8 \u0bae\u0bb1\u0bc1\u0ba8\u0bbe\u0bb3\u0bcd \u0bae\u0bbe\u0bb2\u0bc8 \u0b85\u0ba9\u0bc1\u0baa\u0bcd\u0baa\u0bc1\u0b99\u0bcd\u0b95\u0bb3",
        "\u0ba8\u0bbe\u0bb3\u0bc8 \u0b95\u0bbe\u0bb2\u0bc8 \u0bb5\u0bbe\u0bb0\u0bc1\u0b99\u0bcd\u0b95\u0bb3",
        "parso",
        "day after tomorrow",
        "कल देना",
        "कल भेजना",
        "बाद में देना",
        "நாளைக்கு கொடுங்கள்",
        "பிறகு வாருங்கள்",
    ],

    "address_update": [
        "wrong address",
        "change address",
        "correct address",
        "update address",
        "new address",
        "address is wrong",
        "address galat hai",
        "address galat",
        "ghar ka number missing",
        "mera address change karna hai",
        "address correction",
        "delivery address correction",
        "correct my address",
        "correct my delivery address",
        "change my address",
        "change my delivery address",
        "update my address",
        "update my delivery address",
        "i want to change my address",
        "i want to correct my address",
        "i want to correct my delivery address",
        "i need to change my address",
        "i need to update my address",
        "my address is incorrect",
        "my delivery address is incorrect",
        "the address is incorrect",
        "पता गलत",
        "पता बदलना",
        "नया पता",
        "मेरा पता बदलना",
        "मेरा पता ठीक करना",
        "சரியான முகவரி",
        "முகவரி தவறு",
        "முகவரியை மாற்ற",
    ],

    "switch_prepaid": [
        "pay online",
        "online payment",
        "pay by upi",
        "upi link bhej do",
        "online pay kar sakta hoon",
        "online pay karna hai",
        "upi payment",
        "prepaid",
        "i want to pay online",
        "ऑनलाइन पेमेंट",
        "यूपीआई से पेमेंट",
        "ऑनलाइन भुगतान",
        "ஆன்லைனில் பணம் செலுத்த",
        "யுபிஐ",
    ],

    "not_ordered": [
        "i did not order",
        "i never ordered",
        "not my order",
        "i haven't ordered",
        "i have not ordered",
        "maine order nahi kiya",
        "maine nahi mangaya",
        "मैंने ऑर्डर नहीं किया",
        "मैंने नहीं मंगाया",
        "நான் ஆர்டர் செய்யவில்லை",
    ],

    "refusal": [
        "i don't want it",
        "i do not want it",
        "i don't want this order",
        "i do not want this order",
        "i dont want this order",
        "i don't need this order",
        "i do not need this order",
        "cancel my order",
        "reject the order",
        "return the order",
        "nahi chahiye",
        "नहीं चाहिए",
        "ऑर्डर नहीं चाहिए",
        "வேண்டாம்",
        "ஆர்டர் வேண்டாம்",
    ],

    "human_help": [
        "talk to human",
        "human agent",
        "customer care",
        "call me",
        "talk to support",
        "representative",
        "किसी से बात कराओ",
        "कस्टमर केयर",
        "மனிதரிடம் பேச வேண்டும்",
        "வாடிக்கையாளர் சேவை",
    ],
}


ABUSIVE_WORDS = [
    "idiot",
    "stupid",
    "shut up",
    "मूर्ख",
    "முட்டாள்",
]


def normalize_message(message: str) -> str:
    if not isinstance(message, str):
        return ""

    message = unicodedata.normalize("NFKC", message)
    message = message.lower().strip()
    message = re.sub(r"\s+", " ", message)

    return message


def contains_phrase(message: str, phrases: list[str]) -> bool:
    for phrase in phrases:
        phrase = normalize_message(phrase)

        if not phrase:
            continue

        pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"

        if re.search(pattern, message):
            return True

    return False


def classify_intent(message: str) -> dict:
    """
    Identify the customer's likely intent.

    Priority:
    1. Opt-out
    2. Human assistance
    3. Address update
    4. Reschedule
    5. Prepaid
    6. Not ordered
    7. Refusal
    8. Abuse
    9. Unknown
    """

    normalized = normalize_message(message)

    if not normalized:
        return {
            "intent": "unknown",
            "confidence": 0.0,
            "message": "Empty or invalid message.",
        }

    # Always prioritize opt-out requests.
    if contains_phrase(normalized, INTENT_KEYWORDS["opt_out"]):
        return {
            "intent": "opt_out",
            "confidence": 1.0,
            "message": "Customer requested no further messages.",
        }

    # Human assistance takes priority over other intents.
    if contains_phrase(normalized, INTENT_KEYWORDS["human_help"]):
        return {
            "intent": "human_help",
            "confidence": 0.95,
            "message": "Customer requested human assistance.",
        }

    # Detect customer intents.
    for intent in [
        "address_update",
        "reschedule",
        "switch_prepaid",
        "not_ordered",
        "refusal",
    ]:
        if contains_phrase(normalized, INTENT_KEYWORDS[intent]):
            return {
                "intent": intent,
                "confidence": 0.90,
                "message": f"Detected customer intent: {intent}.",
            }

    # Check abusive language.
    if contains_phrase(normalized, ABUSIVE_WORDS):
        return {
            "intent": "abusive",
            "confidence": 0.85,
            "message": "Customer message requires human review.",
        }

    # No matching intent.
    return {
        "intent": "unknown",
        "confidence": 0.0,
        "message": "Customer intent could not be identified.",
    }
