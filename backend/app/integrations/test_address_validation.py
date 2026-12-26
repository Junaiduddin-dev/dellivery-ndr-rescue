
import asyncio

from backend.app.integrations.tms_client import TMSClient
from backend.app.services.address_validator import validate_customer_address


def test_address_validation():

    async def run_test():
        client = TMSClient()

        try:
            valid_address = {
                "line1": "108, Civil Lines",
                "landmark": "Near City Mall",
                "city": "Mumbai",
                "pincode": "400013",
            }

            result = await validate_customer_address(
                client,
                valid_address,
            )

            print("\nVALID ADDRESS")
            print("-------------------------")
            print(result)

            assert result["valid"] is True
            assert result["serviceable"] is True

            invalid_address = {
                "line1": "108, Civil Lines",
                "landmark": "Near City Mall",
                "city": "Mumbai",
                "pincode": "000000",
            }

            result = await validate_customer_address(
                client,
                invalid_address,
            )

            print("\nNON-SERVICEABLE ADDRESS")
            print("-------------------------")
            print(result)

            assert result["valid"] is False

        finally:
            await client.close()

    asyncio.run(run_test())
