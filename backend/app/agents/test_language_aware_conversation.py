
import pytest
from datetime import date, timedelta

from backend.app.agents.conversation_manager import (
    new_conversation,
    process_message,
)


TEST_CASES = [
    ("Please deliver tomorrow", "english"),
    ("कल देना", "hindi"),
    ("Kal delivery kar do", "hinglish"),
    ("நாளைக்கு கொடுங்கள்", "tamil"),
]


@pytest.mark.parametrize("message, expected_language", TEST_CASES)
def test_conversation_language(message, expected_language):
    state = new_conversation()
    result = process_message(state, message)

    assert result["state"]["language"] == expected_language
    assert result["reply"]


def test_language_memory():
    state = new_conversation()
    result = process_message(state, "कल देना")

    future_date = date.today() + timedelta(days=1)

    while future_date.weekday() == 6:
        future_date += timedelta(days=1)

    result = process_message(
        result["state"],
        future_date.isoformat(),
    )

    assert result["state"]["language"] == "hindi"
    assert any(
        "\u0900" <= char <= "\u097F"
        for char in result["reply"]
    )


def test_hindi_stop_handling():
    state = new_conversation()
    result = process_message(state, "बंद करो")

    assert result["state"]["status"] == "opted_out"
    assert result["action"] == "opt_out"


def test_opt_out_protection():
    state = new_conversation()
    result = process_message(state, "बंद करो")

    result = process_message(
        result["state"],
        "Please deliver tomorrow",
    )

    assert result["action"] == "ignore"


def main():
    passed = 0

    print("LANGUAGE-AWARE CONVERSATION TESTS")
    print("=" * 50)

    for message, expected_language in TEST_CASES:
        state = new_conversation()
        result = process_message(state, message)

        success = (
            result["state"]["language"] == expected_language
            and bool(result["reply"])
        )

        if success:
            passed += 1

        print(f"\nCustomer: {message}")
        print("Expected language:", expected_language)
        print("Detected language:", result["state"]["language"])
        print("Agent reply:", result["reply"])
        print("Result:", "PASS" if success else "FAIL")

    test_language_memory()
    passed += 1
    print("\nLanguage memory: PASS")

    test_hindi_stop_handling()
    passed += 1
    print("Hindi STOP handling: PASS")

    test_opt_out_protection()
    passed += 1
    print("Opt-out protection: PASS")

    print("\n" + "=" * 50)
    print(f"Tests passed: {passed}/7")


if __name__ == "__main__":
    main()
