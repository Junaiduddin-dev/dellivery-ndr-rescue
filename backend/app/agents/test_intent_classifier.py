
import pytest

from backend.app.agents.intent_classifier import classify_intent


TEST_CASES = [
    # English
    ("Please deliver tomorrow", "reschedule"),
    ("Change delivery date", "reschedule"),

    # Hinglish
    ("Kal dena", "reschedule"),
    ("Kal dopahar ko bhej do", "reschedule"),

    # Hindi
    ("मुझे डिलीवरी की तारीख बदलनी है।", "reschedule"),
    ("डिलीवरी कल कर दीजिए।", "reschedule"),
    ("कृपया कल भेजें।", "reschedule"),
    ("मुझे आज डिलीवरी नहीं मिल सकती। कृपया कल भेजें।", "reschedule"),
    ("कल देना", "reschedule"),

    # Tamil
    ("நாளைக்கு கொடுங்கள்", "reschedule"),

    # Address
    ("My address is wrong", "address_update"),
    ("पता बदलना", "address_update"),

    # Payment
    ("I want to pay online", "switch_prepaid"),
    ("ऑनलाइन भुगतान", "switch_prepaid"),

    # Not ordered
    ("I never ordered this", "not_ordered"),
    ("मैंने यह ऑर्डर नहीं किया", "not_ordered"),

    # Refusal
    ("I don't want this order", "refusal"),
    ("नहीं चाहिए", "refusal"),

    # Opt-out
    ("Please stop messaging me", "opt_out"),
    ("STOP", "opt_out"),

    # Human assistance
    ("I want to talk to a human agent", "human_help"),
    ("कस्टमर केयर", "human_help"),

    # Unknown
    ("Hello, how are you?", "unknown"),
    ("", "unknown"),
]


@pytest.mark.parametrize("message, expected", TEST_CASES)
def test_classify_intent(message, expected):
    result = classify_intent(message)
    assert result["intent"] == expected
