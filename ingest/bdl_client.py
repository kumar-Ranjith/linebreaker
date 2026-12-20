"""Shared client for the balldontlie API.

Sends the key in a header, waits between calls to stay under the rate limit,
waits and tries again when the API says "too many requests", and raises
errors that never contain the key.
"""

import json
import logging
import time

import requests

BASE_URL = "https://api.balldontlie.io"
DEFAULT_SECONDS_BETWEEN_CALLS = 13.0  # 5 requests per minute, with margin
log = logging.getLogger("bdl_client")

MAX_PAGES = 200
# Seconds to wait before each retry of a call answered with HTTP 429. The
# limit is counted per minute, and another script may have just used it up,
# so the waits add up to more than a minute.
RATE_LIMIT_WAITS = (15.0, 30.0, 45.0)


class BdlApiError(Exception):
    """A failed call. The message never contains the key."""


class BdlClient:
    """Thin wrapper that sends the key and spaces calls out."""

    def __init__(self, api_key: str, seconds_between_calls: float, session=None, sleep=time.sleep):
        self.api_key = api_key
        self.seconds_between_calls = seconds_between_calls
        self.session = session or requests.Session()
        self.sleep = sleep
        self.calls = 0

    def get(self, name: str, path: str, params: dict | None = None) -> str:
        """Make one call and return the raw response body as text."""
        if self.calls > 0:
            self.sleep(self.seconds_between_calls)

        # One try, plus one more after each wait while the answer is 429.
        for wait in (*RATE_LIMIT_WAITS, None):
            self.calls += 1
            try:
                response = self.session.get(
                    f"{BASE_URL}{path}",
                    params=params or {},
                    headers={"Authorization": self.api_key},
                    timeout=60,
                )
            except requests.RequestException as error:
                raise BdlApiError(f"{name}: request failed ({type(error).__name__})") from None

            if response.status_code == 200:
                return response.text
            if response.status_code != 429 or wait is None:
                break
            log.warning("%s: rate limited, waiting %.0f seconds", name, wait)
            self.sleep(wait)

        raise BdlApiError(f"{name}: HTTP {response.status_code}")

    def get_all_pages(self, name: str, path: str, params: dict) -> list[str]:
        """Follow cursor pagination and return every page's raw body.

        The API returns ``meta.next_cursor`` while more rows remain. The next
        call keeps the same filters and passes that cursor back.
        """
        bodies = []
        cursor = None
        for page in range(1, MAX_PAGES + 1):
            page_params = dict(params)
            if cursor is not None:
                page_params["cursor"] = cursor
            body = self.get(f"{name} p{page}", path, page_params)
            bodies.append(body)
            cursor = (json.loads(body).get("meta") or {}).get("next_cursor")
            if cursor is None:
                return bodies
        raise BdlApiError(f"{name}: more than {MAX_PAGES} pages")
