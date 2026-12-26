
import asyncio
from unittest.mock import AsyncMock

from backend.app.services.address_validator import (
    validate_customer_address,
)


VALID_ADDRESS = {
    "line1": "House 12, Main Road",
    "landmark": "Near City Park",
    "city": "Hyderabad",
    "pincode": "500001",
}


async def main():
    passed = 0
    total = 5

    print("ADDRESS SERVICEABILITY TESTS")
    print("=" * 50)

    # Test 1: Valid and serviceable pincode.
    tms = type("MockTMS", (), {})()
    tms.check_pincode = AsyncMock(
        return_value={
            "valid": True,
            "serviceable": True,
        }
    )

    result = await validate_customer_address(
        tms,
        VALID_ADDRESS,
    )

    success = result["valid"] and result["serviceable"]

    if success:
        passed += 1

    print("Valid serviceable address:", "PASS" if success else "FAIL")

    # Test 2: Invalid pincode.
    tms.check_pincode = AsyncMock(
        return_value={
            "valid": False,
            "serviceable": False,
        }
    )

    result = await validate_customer_address(
        tms,
        VALID_ADDRESS,
    )

    success = not result["valid"]

    if success:
        passed += 1

    print("Invalid pincode:", "PASS" if success else "FAIL")

    # Test 3: Valid but not serviceable.
    tms.check_pincode = AsyncMock(
        return_value={
            "valid": True,
            "serviceable": False,
        }
    )

    result = await validate_customer_address(
        tms,
        VALID_ADDRESS,
    )

    success = (
        not result["valid"]
        and not result["serviceable"]
    )

    if success:
        passed += 1

    print("Non-serviceable pincode:", "PASS" if success else "FAIL")

    # Test 4: Missing landmark.
    tms.check_pincode = AsyncMock(
        return_value={
            "valid": True,
            "serviceable": True,
        }
    )

    incomplete_address = VALID_ADDRESS.copy()
    incomplete_address["landmark"] = ""

    result = await validate_customer_address(
        tms,
        incomplete_address,
    )

    success = not result["valid"] and tms.check_pincode.await_count == 0

    if success:
        passed += 1

    print("Missing landmark:", "PASS" if success else "FAIL")

    # Test 5: Invalid pincode format.
    invalid_format_address = VALID_ADDRESS.copy()
    invalid_format_address["pincode"] = "123"

    result = await validate_customer_address(
        tms,
        invalid_format_address,
    )

    success = (
        not result["valid"]
        and tms.check_pincode.await_count == 0
    )

    if success:
        passed += 1

    print("Invalid pincode format:", "PASS" if success else "FAIL")

    print("\n" + "=" * 50)
    print(f"Tests passed: {passed}/{total}")


if __name__ == "__main__":
    asyncio.run(main())
