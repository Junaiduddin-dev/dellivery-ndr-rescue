
from backend.app.agents.conversation_manager import (
    new_conversation,
    process_message,
)


def main():
    passed = 0

    print("CONVERSATION MANAGER TESTS")
    print("=" * 50)

    # Test 1: Rescheduling starts correctly.
    state = new_conversation()
    result = process_message(state, "Please deliver tomorrow")

    assert result["state"]["step"] == "awaiting_date"
    print("Reschedule intent: PASS")
    passed += 1

    # Test 2: Customer date is collected.
    result = process_message(
        result["state"],
        "2026-12-26",
    )

    assert result["state"]["step"] == "awaiting_slot"
    print("Date collection: PASS")
    passed += 1

    # Test 3: Valid slot produces confirmation.
    result = process_message(
        result["state"],
        "afternoon",
    )

    assert result["state"]["step"] == "awaiting_reattempt_confirmation"
    print("Slot validation: PASS")
    passed += 1

    # Test 4: Customer confirms reattempt.
    result = process_message(
        result["state"],
        "YES",
    )

    assert result["action"] == "reattempt_requested"
    print("Customer confirmation: PASS")
    passed += 1

    # Test 5: Address collection.
    state = new_conversation()
    result = process_message(state, "My address is wrong")

    result = process_message(result["state"], "House 12, Main Road")
    result = process_message(result["state"], "Near City Park")
    result = process_message(result["state"], "Hyderabad")
    result = process_message(result["state"], "500001")

    assert result["action"] == "address_validation_required"
    assert result["state"]["data"]["pincode"] == "500001"

    print("Address collection: PASS")
    passed += 1

    # Test 6: Invalid pincode is rejected.
    state = new_conversation()
    result = process_message(state, "My address is wrong")
    result = process_message(result["state"], "House 12")
    result = process_message(result["state"], "Near City Park")
    result = process_message(result["state"], "Hyderabad")
    result = process_message(result["state"], "123")

    assert result["state"]["step"] == "awaiting_pincode"
    print("Invalid pincode rejection: PASS")
    passed += 1

    # Test 7: STOP immediately opts out.
    state = new_conversation()
    result = process_message(state, "STOP")

    assert result["state"]["status"] == "opted_out"
    assert result["action"] == "opt_out"

    print("STOP opt-out: PASS")
    passed += 1

    # Test 8: No messages after opt-out are processed.
    result = process_message(
        result["state"],
        "Please deliver tomorrow",
    )

    assert result["action"] == "ignore"
    assert result["state"]["status"] == "opted_out"

    print("Opt-out protection: PASS")
    passed += 1

    # Test 9: Human assistance.
    state = new_conversation()
    result = process_message(state, "I want to talk to a human agent")

    assert result["action"] == "human_takeover"
    print("Human escalation: PASS")
    passed += 1

    print("\n" + "=" * 50)
    print(f"Tests passed: {passed}/9")


if __name__ == "__main__":
    main()
