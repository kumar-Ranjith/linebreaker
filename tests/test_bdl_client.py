"""Tests for the shared balldontlie client. No network: the session is a fake."""

import pytest

from ingest.bdl_client import RATE_LIMIT_WAITS, BdlApiError, BdlClient

FAKE_KEY = "not-a-real-key"


class FakeResponse:
    def __init__(self, status, text="{}"):
        self.status_code = status
        self.text = text


class FakeSession:
    """Answers with the given status codes, one per call, then 200."""

    def __init__(self, statuses=()):
        self.statuses = list(statuses)
        self.calls = 0

    def get(self, url, params, headers, timeout):
        self.calls += 1
        status = self.statuses.pop(0) if self.statuses else 200
        return FakeResponse(status, '{"data": []}')


def make_client(session, sleeps):
    return BdlClient(FAKE_KEY, 13, session=session, sleep=sleeps.append)


def test_rate_limited_call_waits_and_tries_again():
    # Seen on the first real run: a second script started right after the
    # first had used the minute's allowance, and its first call got a 429.
    session, sleeps = FakeSession([429]), []

    body = make_client(session, sleeps).get("injuries", "/v1/player_injuries")

    assert body == '{"data": []}'
    assert session.calls == 2
    assert sleeps == [RATE_LIMIT_WAITS[0]]


def test_keeps_waiting_longer_while_still_rate_limited():
    session, sleeps = FakeSession([429, 429, 429]), []

    make_client(session, sleeps).get("injuries", "/v1/player_injuries")

    assert session.calls == 4
    assert sleeps == list(RATE_LIMIT_WAITS)
    assert sum(RATE_LIMIT_WAITS) > 60  # longer than the one minute limit window


def test_gives_up_after_the_last_wait():
    session, sleeps = FakeSession([429] * 10), []

    with pytest.raises(BdlApiError, match="HTTP 429") as error:
        make_client(session, sleeps).get("injuries", "/v1/player_injuries")

    assert session.calls == len(RATE_LIMIT_WAITS) + 1
    assert FAKE_KEY not in str(error.value)


@pytest.mark.parametrize("status", [400, 401, 404, 500, 503])
def test_other_errors_are_not_retried(status):
    session, sleeps = FakeSession([status]), []

    with pytest.raises(BdlApiError, match=f"HTTP {status}"):
        make_client(session, sleeps).get("games", "/v1/games")

    assert session.calls == 1
    assert sleeps == []


def test_retries_count_as_calls_and_the_usual_wait_still_applies():
    session, sleeps = FakeSession([200, 429]), []
    client = make_client(session, sleeps)

    client.get("first", "/v1/games")
    client.get("second", "/v1/games")

    assert client.calls == 3
    assert sleeps == [13, RATE_LIMIT_WAITS[0]]  # normal gap, then the retry wait


def test_rate_limit_in_the_middle_of_paging_does_not_lose_a_page():
    class PagedSession(FakeSession):
        def get(self, url, params, headers, timeout):
            self.calls += 1
            if self.calls == 2:
                return FakeResponse(429)
            if "cursor" not in params:
                return FakeResponse(200, '{"data": [1], "meta": {"next_cursor": 5}}')
            return FakeResponse(200, '{"data": [2], "meta": {}}')

    pages = make_client(PagedSession(), []).get_all_pages("injuries", "/v1/player_injuries", {})

    assert pages == ['{"data": [1], "meta": {"next_cursor": 5}}', '{"data": [2], "meta": {}}']
