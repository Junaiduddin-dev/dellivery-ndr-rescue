
import re


DEVANAGARI_PATTERN = re.compile(r"[\u0900-\u097F]")
TAMIL_PATTERN = re.compile(r"[\u0B80-\u0BFF]")

HINGLISH_PHRASES = [
    "nahi chahiye",
    "kal dena",
    "kal bhejna",
    "kal dopahar",
    "maine order nahi kiya",
    "address galat hai",
    "pata galat hai",
    "online payment karna hai",
    "haan",
    "nahi",
    "bhai",
    "ghar par",
    "ghar pe",
    "delivery kar do",
    "bhej do",
    "phone band",
    "band tha",
    "ghar ka number",
    "number missing",
    "kar sakta hoon",
    "kar sakti hoon",
]

HINGLISH_MARKERS = {
    "nahi", "nahin", "haan", "han", "hai", "tha", "thi",
    "bhej", "bhejo", "dena", "do", "kar", "karo",
    "chahiye", "ghar", "bhai", "kal", "parso",
    "mera", "meri", "aap", "sakta", "sakti",
    "lunga", "lengi", "raha", "rahi", "toh",
    "mein", "nahi", "pe", "ko",
}



def detect_language(message: str) -> dict:
    """
    Detect English, Hindi, Hinglish or Tamil.

    This is a lightweight rule-based detector.
    """

    if not isinstance(message, str) or not message.strip():
        return {
            "language": "unknown",
            "confidence": 0.0,
        }

    text = message.lower().strip()

    # Tamil script detection
    if TAMIL_PATTERN.search(text):
        return {
            "language": "tamil",
            "confidence": 0.99,
        }

    # Devanagari script detection
    if DEVANAGARI_PATTERN.search(text):
        return {
            "language": "hindi",
            "confidence": 0.99,
        }

    # Hinglish phrase and vocabulary detection
    words = set(re.findall(r"[a-z]+", text))

    for phrase in HINGLISH_PHRASES:
        if phrase in text:
            return {
                "language": "hinglish",
                "confidence": 0.90,
            }

    marker_count = len(words.intersection(HINGLISH_MARKERS))

    if marker_count >= 2:
        return {
            "language": "hinglish",
            "confidence": 0.85,
        }

    # Basic English detection
    if words:
        return {
            "language": "english",
            "confidence": 0.75,
        }

    return {
        "language": "unknown",
        "confidence": 0.0,
    }
