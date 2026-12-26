
import pytest

from backend.app.agents.language_detector import detect_language


TEST_CASES = [
    ("Please deliver tomorrow", "english"),
    ("I want to pay online", "english"),
    ("कल देना", "hindi"),
    ("मैंने ऑर्डर नहीं किया", "hindi"),
    ("Kal delivery kar do", "hinglish"),
    ("Maine order nahi kiya", "hinglish"),
    ("நாளைக்கு கொடுங்கள்", "tamil"),
    ("நான் ஆர்டர் செய்யவில்லை", "tamil"),
    ("", "unknown"),
]


@pytest.mark.parametrize("message, expected", TEST_CASES)
def test_detect_language(message, expected):
    result = detect_language(message)
    assert result["language"] == expected


def main():
    passed = 0

    print("LANGUAGE DETECTION TESTS")
    print("=" * 45)

    for message, expected in TEST_CASES:
        result = detect_language(message)
        success = result["language"] == expected

        if success:
            passed += 1

        print(f"\nMessage: {message or '[Empty message]'}")
        print("Expected:", expected)
        print("Detected:", result["language"])
        print("Confidence:", result["confidence"])
        print("Result:", "PASS" if success else "FAIL")

    print("\n" + "=" * 45)
    print(f"Tests passed: {passed}/{len(TEST_CASES)}")


if __name__ == "__main__":
    main()
