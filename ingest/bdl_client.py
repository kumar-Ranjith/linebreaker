"""Shared client for the balldontlie API.

Sends the key in a header, waits between calls to stay under the rate limit,
and raises errors that never contain the key.
"""

import json
import time

import requests

BASE_URL = "https://api.balldontlie.io"
DEFAULT_SECONDS_BETWEEN_CALLS = 13.0  # 5 requests per minute, with margin
MAX_PAGES = 200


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

        if response.status_code != 200:
            raise BdlApiError(f"{name}: HTTP {response.status_code}")
        return response.text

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
