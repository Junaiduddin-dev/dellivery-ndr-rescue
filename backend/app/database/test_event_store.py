
import tempfile
from pathlib import Path

from backend.app.database import operation_store
from backend.app.database.event_store import (
    get_shipment_events,
    record_shipment_event,
)


def main():
    passed = 0
    total = 5

    print("PERSISTENT SHIPMENT EVENT TESTS")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as temp_dir:
        operation_store.DATABASE_PATH = (
            Path(temp_dir) / "test_events.db"
        )

        operation_store.initialize_database()

        # Test 1: Store a conversation event.
        record_shipment_event(
            awb="TEST123",
            source="conversation",
            event="CUSTOMER_REPLIED",
            status="RECORDED",
            summary="Customer requested a new delivery attempt.",
        )

        events = get_shipment_events("TEST123")

        success = (
            len(events) == 1
            and events[0]["source"] == "conversation"
        )

        passed += int(success)
        print("Conversation event stored:", "PASS" if success else "FAIL")

        # Test 2: Store an operation event.
        record_shipment_event(
            awb="TEST123",
            source="operation",
            event="ADDRESS_UPDATED",
            status="SUCCEEDED",
            summary="TMS accepted the address update.",
        )

        events = get_shipment_events("TEST123")

        success = len(events) == 2

        passed += int(success)
        print("Operation event stored:", "PASS" if success else "FAIL")

        # Test 3: Different shipments remain separate.
        record_shipment_event(
            awb="OTHER123",
            source="system",
            event="NDR_CREATED",
            summary="New NDR event received.",
        )

        other_events = get_shipment_events("OTHER123")

        success = len(other_events) == 1

        passed += int(success)
        print("Shipment events isolated:", "PASS" if success else "FAIL")

        # Test 4: Invalid source is rejected.
        try:
            record_shipment_event(
                awb="TEST123",
                source="external",
                event="TEST",
            )
            success = False
        except ValueError:
            success = True

        passed += int(success)
        print("Invalid event source rejected:", "PASS" if success else "FAIL")

        # Test 5: Missing AWB is rejected.
        try:
            get_shipment_events("")
            success = False
        except ValueError:
            success = True

        passed += int(success)
        print("Missing AWB rejected:", "PASS" if success else "FAIL")

    print("\n" + "=" * 50)
    print(f"Tests passed: {passed}/{total}")


if __name__ == "__main__":
    main()
