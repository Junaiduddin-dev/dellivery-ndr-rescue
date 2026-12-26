
import asyncio
from unittest.mock import AsyncMock

from backend.app.integrations.tms_client import TMSClient


async def main():
    # Create a client without initializing a real HTTP connection.
    tms = TMSClient.__new__(TMSClient)

    # Mock the TMS request method.
    tms.request = AsyncMock(
        return_value={
            "status": "success",
            "message": "Mock booking",
        }
    )

    print("TMS REATTEMPT WRITE SAFETY TESTS")
    print("=" * 45)

    passed = 0

    # Test 1: Past date must be rejected.
    try:
        await tms.schedule_reattempt(
            awb="TEST123",
            date="2000-01-01",
            slot="morning",
        )
        print("Past date: FAIL")

    except ValueError as error:
        passed += 1
        print("Past date: PASS")
        print("Message:", error)

    # Test 2: Invalid slot must be rejected.
    try:
        await tms.schedule_reattempt(
            awb="TEST123",
            date="2026-12-26",
            slot="night",
        )
        print("Invalid slot: FAIL")

    except ValueError as error:
        passed += 1
        print("Invalid slot: PASS")
        print("Message:", error)

    # Confirm no TMS request was sent.
    if tms.request.await_count == 0:
        passed += 1
        print("\nTMS API requests sent: 0")
        print("Safety check: PASS")
    else:
        print("\nSafety check: FAIL")

    print("\n" + "=" * 45)
    print(f"Tests passed: {passed}/3")

    assert passed == 3, "A safety test failed"


if __name__ == "__main__":
    asyncio.run(main())
