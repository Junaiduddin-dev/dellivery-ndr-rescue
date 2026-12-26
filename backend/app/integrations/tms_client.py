
import asyncio
import logging
import os
import random
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class TMSClient:
    def __init__(self, api_key: str | None = None):
        self.base_url = os.getenv("TMS_BASE_URL", "").rstrip("/")
        self.api_key = (
            api_key if api_key is not None
            else os.getenv("TMS_API_KEY", "")
        )

        if not self.base_url:
            raise ValueError("TMS_BASE_URL is missing from .env")

        if not self.api_key:
            raise ValueError("TMS_API_KEY is missing from .env")

        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=20.0,
        )

        self._rate_limit_lock = asyncio.Lock()
        self._last_request_time = 0.0

        # Stay below the maximum of 30 requests per minute.
        self._min_request_interval = 2.1

    async def _wait_for_rate_limit(self):
        async with self._rate_limit_lock:
            loop = asyncio.get_running_loop()
            now = loop.time()

            elapsed = now - self._last_request_time
            wait_time = self._min_request_interval - elapsed

            if wait_time > 0:
                await asyncio.sleep(wait_time)

            self._last_request_time = loop.time()

    async def request(
        self,
        method,
        endpoint,
        params=None,
        json=None,
        headers=None,
        max_attempts=4,
    ):
        last_error = None

        for attempt in range(max_attempts):
            await self._wait_for_rate_limit()

            try:
                response = await self.client.request(
                    method=method,
                    url=endpoint,
                    params=params,
                    json=json,
                    headers=headers,
                )

                # Handle rate limiting.
                if response.status_code == 429:
                    retry_after = response.headers.get(
                        "Retry-After", "3"
                    )

                    try:
                        delay = float(retry_after)
                    except ValueError:
                        try:
                            retry_date = parsedate_to_datetime(
                                retry_after
                            )

                            delay = max(
                                0,
                                (
                                    retry_date
                                    - datetime.now(
                                        retry_date.tzinfo
                                    )
                                ).total_seconds(),
                            )
                        except (TypeError, ValueError):
                            delay = 3

                    logger.warning(
                        "TMS rate limit: method=%s endpoint=%s "
                        "attempt=%s/%s",
                        method,
                        endpoint,
                        attempt + 1,
                        max_attempts,
                    )

                    if attempt == max_attempts - 1:
                        response.raise_for_status()

                    await asyncio.sleep(max(delay, 1))
                    continue

                # Do not retry ambiguous write failures. A POST may have
                # been processed by the TMS even when it returns a 5xx.
                # Keep automatic 5xx retries limited to safe GET requests.
                if response.status_code >= 500:
                    last_error = (
                        f"HTTP {response.status_code}"
                    )

                    if method.upper() != "GET":
                        logger.error(
                            "Not retrying ambiguous TMS write: "
                            "method=%s endpoint=%s status=%s",
                            method,
                            endpoint,
                            response.status_code,
                        )
                        response.raise_for_status()

                    logger.warning(
                        "TMS server error: method=%s endpoint=%s "
                        "status=%s attempt=%s/%s",
                        method,
                        endpoint,
                        response.status_code,
                        attempt + 1,
                        max_attempts,
                    )

                    if attempt < max_attempts - 1:
                        delay = (
                            (2 ** attempt)
                            + random.uniform(0, 0.5)
                        )

                        await asyncio.sleep(delay)
                        continue

                    logger.error(
                        "TMS request exhausted retries: "
                        "method=%s endpoint=%s status=%s",
                        method,
                        endpoint,
                        response.status_code,
                    )

                    response.raise_for_status()

                # Handle other HTTP errors.
                response.raise_for_status()

                if not response.content:
                    return {}

                try:
                    return response.json()
                except ValueError:
                    logger.error(
                        "TMS returned invalid JSON: "
                        "method=%s endpoint=%s",
                        method,
                        endpoint,
                    )
                    raise

            except (
                httpx.TimeoutException,
                httpx.NetworkError,
            ) as error:
                last_error = type(error).__name__

                # A network failure can occur after the TMS accepted a write.
                # Never automatically repeat non-GET requests. Let the caller
                # mark the operation uncertain and reconcile it separately.
                if method.upper() != "GET":
                    logger.error(
                        "Not retrying ambiguous TMS write: "
                        "method=%s endpoint=%s error_type=%s",
                        method,
                        endpoint,
                        last_error,
                    )
                    raise

                logger.warning(
                    "TMS network failure: method=%s endpoint=%s "
                    "error_type=%s attempt=%s/%s",
                    method,
                    endpoint,
                    last_error,
                    attempt + 1,
                    max_attempts,
                )

                if attempt < max_attempts - 1:
                    delay = (
                        (2 ** attempt)
                        + random.uniform(0, 0.5)
                    )

                    await asyncio.sleep(delay)
                    continue

                logger.error(
                    "TMS network retries exhausted: "
                    "method=%s endpoint=%s error_type=%s",
                    method,
                    endpoint,
                    last_error,
                )

                raise

        raise RuntimeError(
            f"TMS request failed after {max_attempts} attempts: "
            f"{last_error}"
        )

    async def get_ndr_page(
        self,
        status="open",
        page=1,
        per_page=50,
    ):
        """Fetch one page of NDR events."""

        if page < 1:
            raise ValueError("Page must be at least 1.")

        if per_page < 1 or per_page > 50:
            raise ValueError(
                "per_page must be between 1 and 50."
            )

        result = await self.request(
            "GET",
            "/v1/ndr",
            params={
                "status": status,
                "page": page,
                "per_page": per_page,
            },
        )

        if isinstance(result, list):
            return {
                "data": result,
                "page": page,
                "per_page": per_page,
                "total": len(result),
                "next_page": None,
            }

        if not isinstance(result, dict):
            raise ValueError("Unexpected NDR response type.")

        page_events = result.get("data")

        if page_events is None:
            page_events = result.get("events", [])

        if not isinstance(page_events, list):
            raise ValueError(
                f"Invalid NDR response on page {page}."
            )

        return {
            "data": page_events,
            "page": result.get("page", page),
            "per_page": result.get("per_page", per_page),
            "total": result.get("total", len(page_events)),
            "next_page": result.get("next_page"),
        }

    async def get_ndr_events(self, status="open"):
        """Fetch all NDR events using pagination."""

        page = 1
        events = []

        while True:
            result = await self.get_ndr_page(
                status=status,
                page=page,
                per_page=50,
            )

            events.extend(result["data"])

            next_page = result["next_page"]

            if next_page is None:
                break

            next_page = int(next_page)

            if next_page <= page:
                raise ValueError(
                    f"Invalid pagination: "
                    f"next_page={next_page}, page={page}"
                )

            page = next_page

        return events

    async def get_shipment(self, awb):
        safe_awb = quote(awb, safe="")

        return await self.request(
            "GET",
            f"/v1/shipments/{safe_awb}",
        )

    async def get_shipment_timeline(self, awb):
        shipment = await self.get_shipment(awb)

        if not isinstance(shipment, dict):
            return []

        return shipment.get(
            "timeline",
            shipment.get("events", []),
        )

    async def check_pincode(self, pincode):
        if (
            not str(pincode).isdigit()
            or len(str(pincode)) != 6
        ):
            return {
                "valid": False,
                "serviceable": False,
                "message": (
                    "Pincode must contain exactly six digits."
                ),
            }

        return await self.request(
            "GET",
            f"/v1/pincodes/{quote(str(pincode), safe='')}",
        )

    async def update_address(
        self,
        awb,
        line1,
        landmark,
        city,
        pincode,
        idempotency_key=None,
    ):
        pincode_result = await self.check_pincode(pincode)

        if (
            not pincode_result.get("valid")
            or not pincode_result.get("serviceable")
        ):
            raise ValueError(
                "Pincode is invalid or not serviceable."
            )

        key = idempotency_key or (
            f"address-{awb}-{pincode}"
        )

        return await self.request(
            "POST",
            f"/v1/shipments/{quote(awb, safe='')}/address",
            json={
                "line1": line1,
                "landmark": landmark,
                "city": city,
                "pincode": str(pincode),
            },
            headers={
                "Idempotency-Key": key
            },
        )

    async def schedule_reattempt(
        self,
        awb,
        date,
        slot,
        note="Customer requested a new delivery attempt.",
        idempotency_key=None,
    ):
        from backend.app.services.reattempt_validator import (
            validate_reattempt,
        )

        validation = validate_reattempt(date, slot)

        if not validation["valid"]:
            raise ValueError(validation["message"])

        key = idempotency_key or (
            f"reattempt-{awb}-{date}-{slot}"
        )

        return await self.request(
            "POST",
            f"/v1/shipments/{quote(awb, safe='')}/reattempt",
            json={
                "date": validation["date"],
                "slot": validation["slot"],
                "note": note,
            },
            headers={
                "Idempotency-Key": key
            },
        )

    async def switch_to_prepaid(
        self,
        awb,
        idempotency_key=None,
    ):
        key = idempotency_key or f"prepaid-{awb}"

        return await self.request(
            "POST",
            f"/v1/shipments/{quote(awb, safe='')}/payment-mode",
            json={
                "mode": "prepaid"
            },
            headers={
                "Idempotency-Key": key
            },
        )

    async def mark_rto(
        self,
        awb,
        reason,
        idempotency_key=None,
    ):
        key = idempotency_key or f"rto-{awb}"

        return await self.request(
            "POST",
            f"/v1/shipments/{quote(awb, safe='')}/rto",
            json={
                "reason": reason
            },
            headers={
                "Idempotency-Key": key
            },
        )

    async def opt_out(
        self,
        awb,
        idempotency_key=None,
    ):
        key = idempotency_key or f"opt-out-{awb}"

        return await self.request(
            "POST",
            f"/v1/shipments/{quote(awb, safe='')}/opt-out",
            json={},
            headers={
                "Idempotency-Key": key
            },
        )

    async def close(self):
        await self.client.aclose()
