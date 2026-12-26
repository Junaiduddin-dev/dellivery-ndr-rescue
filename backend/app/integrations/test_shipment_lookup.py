
import asyncio

from backend.app.integrations.tms_client import TMSClient


def test_shipment_lookup():
    async def run_test():
        client = TMSClient()

        try:
            awb = "DLV178E100000"
            shipment = await client.get_shipment(awb)

            assert isinstance(shipment, dict)
            assert shipment.get("awb") == awb

            # The sandbox shipment may change after writeback tests.
            assert shipment.get("status") in {
                "NDR",
                "REATTEMPT_SCHEDULED",
            }

            assert shipment.get("payment_mode") == "COD"

            timeline = shipment.get("timeline", [])

            assert isinstance(timeline, list)
            assert len(timeline) > 0

            print("\nSHIPMENT LOOKUP SUCCESS")
            print("-------------------------")
            print("AWB:", shipment["awb"])
            print("Brand:", shipment.get("brand"))
            print("Status:", shipment["status"])
            print("Payment mode:", shipment["payment_mode"])
            print("COD amount:", shipment.get("cod_amount"))
            print("Timeline events:", len(timeline))

            for event in timeline:
                print(
                    event.get("event"),
                    "-",
                    event.get("detail"),
                )

        finally:
            await client.close()

    asyncio.run(run_test())
