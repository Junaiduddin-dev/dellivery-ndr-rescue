
import asyncio
import logging

from backend.app.database.reminder_store import (
    initialize_reminder_table,
    recover_stale_claims,
)
from backend.app.integrations.mock_messaging import MockMessagingAdapter
from backend.app.services.reminder_worker import process_due_reminders
from backend.app.services.worker_lock import reminder_worker_lock


POLL_INTERVAL_SECONDS = 60
CLAIM_TIMEOUT_MINUTES = 10
BATCH_SIZE = 50


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)


async def run_worker():
    """Continuously process reminders using mock messaging only."""

    initialize_reminder_table()
    adapter = MockMessagingAdapter()

    logger.info("Reminder worker started.")
    logger.info("Polling interval: %s seconds", POLL_INTERVAL_SECONDS)

    while True:
        try:
            # Development-only recovery.
            # Do not use automatic stale-claim retries with a real
            # messaging provider until delivery reconciliation exists.
            recovered = recover_stale_claims(
                timeout_minutes=CLAIM_TIMEOUT_MINUTES
            )

            if recovered:
                logger.warning(
                    "Stale claims recovered: %s",
                    recovered,
                )

            result = await process_due_reminders(
                adapter=adapter,
                limit=BATCH_SIZE,
            )

            if result["claimed"] > 0:
                logger.info(
                    "Reminder cycle completed: %s",
                    result,
                )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception("Reminder processing cycle failed.")

        await asyncio.sleep(POLL_INTERVAL_SECONDS)


async def main():
    """Acquire the exclusive lock and start polling."""

    with reminder_worker_lock() as acquired:
        if not acquired:
            logger.warning(
                "Another reminder worker owns the lock. Exiting."
            )
            return

        logger.info("Exclusive worker lock acquired.")

        try:
            await run_worker()

        except KeyboardInterrupt:
            logger.info("Shutdown requested.")

        finally:
            logger.info("Reminder worker stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Reminder worker stopped by user.")
