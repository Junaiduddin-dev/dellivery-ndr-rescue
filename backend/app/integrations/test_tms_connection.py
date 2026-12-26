
import os

import httpx
import pytest
from dotenv import load_dotenv

load_dotenv()


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_TMS_TESTS") != "true",
    reason="Live TMS test is disabled during normal test runs",
)
def test_tms_connection():
    base_url = os.getenv("TMS_BASE_URL")
    api_key = os.getenv("TMS_API_KEY")

    assert base_url, "TMS_BASE_URL is missing from .env"
    assert api_key, "TMS_API_KEY is missing from .env"

    response = httpx.get(
        f"{base_url.rstrip('/')}/v1/ndr",
        headers={
            "Authorization": f"Bearer {api_key}",
        },
        params={
            "status": "open",
            "page": 1,
            "per_page": 1,
        },
        timeout=20,
    )

    assert response.status_code == 200, (
        f"TMS connection failed: HTTP {response.status_code}"
    )

    data = response.json()

    assert isinstance(data, (dict, list)), (
        "Unexpected TMS response format"
    )
