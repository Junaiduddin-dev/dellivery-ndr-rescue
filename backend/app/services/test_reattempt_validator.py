from datetime import date, timedelta

from backend.app.services.reattempt_validator import (
    validate_reattempt,
)


def main():
    today = date(2026, 12, 25)  # Friday: fixed test date

    test_cases = [
        ("Today", today.isoformat(), "morning", True),
        (
            "Tomorrow",
            (today + timedelta(days=1)).isoformat(),
            "afternoon",
            True,
        ),
        (
            "Three days ahead",
            (today + timedelta(days=3)).isoformat(),
            "evening",
            True,
        ),
        (
            "Four days ahead",
            (today + timedelta(days=4)).isoformat(),
            "morning",
            False,
        ),
        (
            "Sunday delivery",
            "2026-12-27",
            "morning",
            False,
        ),
        (
            "Invalid slot",
            "2026-12-26",
            "night",
            False,
        ),
        (
            "Invalid date",
            "2026-99-99",
            "morning",
            False,
        ),
        (
            "Invalid date format",
            "27-12-2026",
            "morning",
            False,
        ),
    ]

    passed = 0

    print("REATTEMPT VALIDATION TESTS")
    print("=" * 45)

    for name, date_value, slot, expected in test_cases:
        result = validate_reattempt(
            date_value,
            slot,
            today=today,
        )

        success = result["valid"] == expected

        if success:
            passed += 1

        print(f"\nTest: {name}")
        print("Expected:", expected)
        print("Actual:", result["valid"])
        print("Message:", result["message"])
        print("Result:", "PASS" if success else "FAIL")

    print("\n" + "=" * 45)
    print(f"Tests passed: {passed}/{len(test_cases)}")


if __name__ == "__main__":
    main()