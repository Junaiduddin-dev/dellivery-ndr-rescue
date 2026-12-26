
import asyncio

from backend.app.integrations.tms_client import TMSClient


def test_pincode_serviceability():

    async def run_test():
        client = TMSClient()

        try:
            # Test a known serviceable pincode.
            valid_result = await client.check_pincode("400013")

            print("\nSERVICEABLE PINCODE")
            print("-------------------------")
            print(valid_result)

            assert valid_result.get("valid") is True
            assert valid_result.get("serviceable") is True

            # Test a valid-format but non-serviceable pincode.
            invalid_result = await client.check_pincode("000000")

            print("\nNON-SERVICEABLE PINCODE")
            print("-------------------------")
            print(invalid_result)

            assert invalid_result.get("serviceable") is False

            # Test an incorrectly formatted pincode.
            malformed_result = await client.check_pincode("123")

            print("\nINVALID FORMAT")
            print("-------------------------")
            print(malformed_result)

            assert malformed_result.get("valid") is False

        finally:
            await client.close()

    asyncio.run(run_test())
