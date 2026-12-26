
import asyncio
from collections import Counter

from backend.app.integrations.tms_client import TMSClient


def test_fetch_all_open_ndr_events():

    async def run_test():
        client = TMSClient()

        try:
            print("\nFetching NDR events...")

            events = await client.get_ndr_events(status="open")

            assert isinstance(events, list)
            assert len(events) > 0

            for event in events:
                assert isinstance(event, dict)
                assert event.get("awb"), "Missing AWB"
                assert event.get("reason_code"), "Missing reason_code"

            print("\nNDR DATA SUMMARY")
            print("-------------------------")
            print("Total events:", len(events))

            reasons = Counter(
                event.get("reason_code", "UNKNOWN")
                for event in events
            )

            languages = Counter(
                (event.get("customer") or {}).get(
                    "preferred_language"
                ) or event.get("language") or "UNKNOWN"
                for event in events
            )

            payment_modes = Counter(
                event.get("payment_mode") or "UNKNOWN"
                for event in events
            )

            print("\nFailure reasons:")
            for reason, count in reasons.most_common():
                print(f"{reason}: {count}")

            print("\nCustomer languages:")
            for language, count in languages.most_common():
                print(f"{language}: {count}")

            print("\nPayment modes:")
            for mode, count in payment_modes.most_common():
                print(f"{mode}: {count}")

        finally:
            await client.close()

    asyncio.run(run_test())
