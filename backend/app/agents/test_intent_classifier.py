
import pytest

from backend.app.agents.intent_classifier import classify_intent


TEST_CASES = [
    ("Please deliver tomorrow", "reschedule"),
    ("कल देना", "reschedule"),
    ("நாளைக்கு கொடுங்கள்", "reschedule"),

    ("My address is wrong", "address_update"),
    ("पता बदलना है", "address_update"),
    ("முகவரி தவறு", "address_update"),

    ("I want to pay online", "switch_prepaid"),
    ("ऑनलाइन पेमेंट करना है", "switch_prepaid"),
    ("யுபிஐ மூலம் பணம் செலுத்த வேண்டும்", "switch_prepaid"),

    ("I never ordered this", "not_ordered"),
    ("मैंने ऑर्डर नहीं किया", "not_ordered"),
    ("நான் ஆர்டர் செய்யவில்லை", "not_ordered"),

    ("I don't want this order", "refusal"),
    ("नहीं चाहिए", "refusal"),
    ("வேண்டாம்", "refusal"),

    ("Please stop messaging me", "opt_out"),
    ("STOP", "opt_out"),

    ("I want to talk to a human agent", "human_help"),
    ("कस्टमर केयर से बात कराओ", "human_help"),

    ("Hello, how are you?", "unknown"),
    ("", "unknown"),
]


@pytest.mark.parametrize("message, expected", TEST_CASES)
def test_classify_intent(message, expected):
    result = classify_intent(message)
    assert result["intent"] == expected


def main():
    passed = 0

    print("MULTILINGUAL INTENT CLASSIFIER TESTS")
    print("=" * 50)

    for message, expected in TEST_CASES:
        result = classify_intent(message)
        success = result["intent"] == expected

        if success:
            passed += 1

        print(f"\nCustomer: {message or '[Empty message]'}")
        print("Expected:", expected)
        print("Detected:", result["intent"])
        print("Result:", "PASS" if success else "FAIL")

    print("\n" + "=" * 50)
    print(f"Tests passed: {passed}/{len(TEST_CASES)}")


if __name__ == "__main__":
    main()
