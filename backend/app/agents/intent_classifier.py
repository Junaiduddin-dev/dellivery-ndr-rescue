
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
        "संदेश मत भेजें",
        "நிறுத்து",
    ],

    "reschedule": [
        # English
        "reschedule",
        "another day",
        "deliver tomorrow",
        "deliver later",
        "change delivery date",
        "come tomorrow",
        "deliver it tomorrow",
        "please deliver tomorrow",

        # Hinglish
        "kal dopahar ko bhej do",
        "kal dopahar mein aa jao",
        "kal dopahar",
        "kal dena",
        "kal bhejna",
        "kal deliver karna",
        "kal delivery kar do",
        "parso",
        "day after tomorrow",

        # Hindi
        "कल",
        "कल देना",
        "कल भेजना",
        "कल भेज दीजिए",
        "कल भेजें",
        "कल डिलीवरी कर दीजिए",
        "कल डिलीवरी कर देना",
        "डिलीवरी कल कर दीजिए",
        "कृपया कल भेजें",
        "मुझे डिलीवरी की तारीख बदलनी है",
        "डिलीवरी की तारीख बदलनी है",
        "डिलीवरी की तारीख बदल दो",
        "आज डिलीवरी नहीं मिल सकती",
        "आज डिलीवरी नहीं हो सकती",
        "आज नहीं, कल डिलीवरी करें",
        "कल डिलीवर करें",
        "कल आ जाइए",
        "परसों",
        "परसों शाम को भेज दीजिए",

        # Tamil
        "நாளைக்கு கொடுங்கள்",
        "நாளை மறுநாள் மாலை வாருங்கள்",
        "நாளை மறுநாள் மதியம் அனுப்புங்கள்",
        "நாளை மதியம் வாருங்கள்",
        "நாளை மாலை வாருங்கள்",
        "நாளை காலை வாருங்கள்",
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

        # Hindi
        "पता गलत",
        "पता बदलना",
        "नया पता",
        "मेरा पता बदलना",
        "मेरा पता ठीक करना",

        # Tamil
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

        # Hindi
        "ऑनलाइन पेमेंट",
        "यूपीआई से पेमेंट",
        "ऑनलाइन भुगतान",

        # Tamil
        "ஆன்லைனில் பணம் செலுத்த",
    ],

    "not_ordered": [
        "i never ordered this",
        "i did not order",
        "i didn't order",
        "not my order",
        "मैंने ऑर्डर नहीं किया",
        "मैंने यह ऑर्डर नहीं किया",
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
        "मुझे किसी से बात करनी है",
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

    if contains_phrase(normalized, INTENT_KEYWORDS["opt_out"]):
        return {
            "intent": "opt_out",
            "confidence": 1.0,
            "message": "Customer requested no further messages.",
        }

    if contains_phrase(normalized, INTENT_KEYWORDS["human_help"]):
        return {
            "intent": "human_help",
            "confidence": 0.95,
            "message": "Customer requested human assistance.",
        }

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

    if contains_phrase(normalized, ABUSIVE_WORDS):
        return {
            "intent": "abusive",
            "confidence": 0.85,
            "message": "Customer message requires human review.",
        }

    return {
        "intent": "unknown",
        "confidence": 0.0,
        "message": "Customer intent could not be identified.",
    }
