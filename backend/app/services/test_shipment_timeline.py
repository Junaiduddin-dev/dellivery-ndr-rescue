
import asyncio

from backend.app.services.shipment_timeline import (
    build_shipment_timeline,
    get_shipment_timeline,
)


class FakeTMSClient:
    async def get_shipment(self, awb):
        return {
            "awb": awb,
            "status": "NDR",
            "timeline": [
                {
                    "at": "2026-12-22T01:56:41.975Z",
                    "event": "DELIVERY_FAILED",
                    "detail": "CUSTOMER_NOT_REACHABLE",
                }
            ],
        }


async def main():
    passed = 0
    total = 7

    print("SHIPMENT TIMELINE TESTS")
    print("=" * 50)

    shipment = {
        "awb": "TEST123",
        "status": "NDR",
        "timeline": [
            {
                "at": "2026-12-22T01:56:41Z",
                "event": "DELIVERY_FAILED",
                "detail": "CUSTOMER_NOT_REACHABLE",
            }
        ],
    }

    conversations = [
        {
            "timestamp": "2026-12-22T02:00:00Z",
            "event": "CUSTOMER_REPLIED",
            "summary": "Customer requested another delivery attempt.",
            "message": "Raw customer message should not appear.",
        }
    ]

    operations = [
        {
            "timestamp": "2026-12-22T02:05:00Z",
            "action": "REATTEMPT",
            "status": "SUCCEEDED",
        }
    ]

    # Test 1: TMS event is included.
    result = build_shipment_timeline(shipment)

    success = (
        result["event_count"] == 1
        and result["events"][0]["event"] == "DELIVERY_FAILED"
    )

    passed += int(success)
    print("TMS event included:", "PASS" if success else "FAIL")

    # Test 2: Conversation event is included.
    result = build_shipment_timeline(
        shipment,
        conversation_events=conversations,
    )

    success = (
        result["event_count"] == 2
        and result["events"][1]["source"] == "conversation"
    )

    passed += int(success)
    print("Conversation event included:", "PASS" if success else "FAIL")

    # Test 3: Operation event is included.
    result = build_shipment_timeline(
        shipment,
        operation_events=operations,
    )

    success = any(
        event["source"] == "operation"
        for event in result["events"]
    )

    passed += int(success)
    print("Operation event included:", "PASS" if success else "FAIL")

    # Test 4: Events are chronological.
    result = build_shipment_timeline(
        shipment,
        conversations,
        operations,
    )

    timestamps = [
        event["timestamp"]
        for event in result["events"]
    ]

    success = timestamps == sorted(timestamps)

    passed += int(success)
    print("Events sorted chronologically:", "PASS" if success else "FAIL")

    # Test 5: Raw customer message is not exposed.
    serialized = str(result)

    success = "Raw customer message" not in serialized

    passed += int(success)
    print("Raw customer message excluded:", "PASS" if success else "FAIL")

    # Test 6: Missing AWB is rejected.
    try:
        build_shipment_timeline({"status": "NDR"})
        success = False
    except ValueError:
        success = True

    passed += int(success)
    print("Missing AWB rejected:", "PASS" if success else "FAIL")

    # Test 7: TMS fetch integration works.
    fetched = await get_shipment_timeline(
        FakeTMSClient(),
        "TEST123",
    )

    success = (
        fetched["awb"] == "TEST123"
        and fetched["event_count"] == 1
    )

    passed += int(success)
    print("TMS timeline fetch:", "PASS" if success else "FAIL")

    print("\n" + "=" * 50)
    print(f"Tests passed: {passed}/{total}")


if __name__ == "__main__":
    asyncio.run(main())
