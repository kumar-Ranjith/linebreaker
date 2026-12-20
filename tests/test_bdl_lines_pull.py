"""Tests for the balldontlie lines pull. No network: the HTTP session is a fake."""

import gzip
import json
from datetime import UTC, datetime

import pytest
import requests

from ingest.bdl_client import BdlApiError, BdlClient
from ingest.bdl_lines_pull import run

NOW = datetime(2026, 12, 20, 16, 0, tzinfo=UTC)
FAKE_KEY = "not-a-real-key"

GAMES = [
    {"id": 1, "date": "2026-12-20", "datetime": "2026-12-20T20:00:00.000Z"},
    {"id": 2, "date": "2026-12-20", "datetime": "2026-12-21T01:00:00.000Z"},
    {"id": 3, "date": "2026-12-20", "datetime": "2026-12-20T15:00:00.000Z"},  # started
    {"id": 4, "date": "2026-12-21", "datetime": None},  # tip time unknown
]


class FakeResponse:
    def __init__(self, body, status=200):
        self.text = json.dumps(body)
        self.status_code = status


class FakeSession:
    """Game 2's props come back in two pages; everything else in one.

    Set ``odds_pages`` to make the game odds come back in that many pages.
    """

    def __init__(self, odds_pages=1):
        self.calls = []
        self.odds_pages = odds_pages

    def get(self, url, params, headers, timeout):
        self.calls.append((url.split("balldontlie.io")[1], dict(params)))
        if url.endswith("/v1/games"):
            return FakeResponse({"data": GAMES})
        if url.endswith("/v2/odds"):
            page = params.get("cursor", 1)
            meta = {"next_cursor": page + 1} if page < self.odds_pages else {}
            return FakeResponse({"data": [{"id": page}], "meta": meta})
        if params["game_id"] == 2 and "cursor" not in params:
            return FakeResponse({"data": [{"id": 10}], "meta": {"next_cursor": 99}})
        return FakeResponse({"data": [{"id": 11}], "meta": {}})


def make_client(session, sleeps=None):
    recorded = sleeps if sleeps is not None else []
    return BdlClient(FAKE_KEY, 13, session=session, sleep=recorded.append)


def test_pulls_odds_and_props_for_games_in_window(tmp_path):
    session = FakeSession()

    summary = run(make_client(session), tmp_path, window_hours=24, now=NOW)

    assert summary.status == "ok"
    assert summary.games_pulled == [1, 2]
    names = sorted(path.name for path in summary.files_written)
    assert names == [
        "game_odds_160000Z_p1.json",
        "games_160000Z.json",
        "player_props_1_160000Z_p1.json.gz",
        "player_props_2_160000Z_p1.json.gz",
        "player_props_2_160000Z_p2.json.gz",
    ]


def test_props_files_are_gzipped_and_unchanged(tmp_path):
    summary = run(make_client(FakeSession()), tmp_path, window_hours=24, now=NOW)

    path = next(p for p in summary.files_written if p.name == "player_props_1_160000Z_p1.json.gz")
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        assert json.load(handle) == {"data": [{"id": 11}], "meta": {}}


def test_follows_the_cursor_to_the_next_page(tmp_path):
    session = FakeSession()

    run(make_client(session), tmp_path, window_hours=24, now=NOW)

    props_calls = [params for path, params in session.calls if path.endswith("player_props")]
    assert props_calls == [{"game_id": 1}, {"game_id": 2}, {"game_id": 2, "cursor": 99}]


def test_follows_the_cursor_for_game_odds_too(tmp_path):
    # The first real file had exactly 100 rows and a next_cursor, and the rest
    # of the night's game odds were never fetched.
    session = FakeSession(odds_pages=3)

    summary = run(make_client(session), tmp_path, window_hours=24, now=NOW)

    odds_calls = [params.get("cursor") for path, params in session.calls if path == "/v2/odds"]
    assert odds_calls == [None, 2, 3]
    odds_files = sorted(p.name for p in summary.files_written if p.name.startswith("game_odds"))
    assert odds_files == [
        "game_odds_160000Z_p1.json",
        "game_odds_160000Z_p2.json",
        "game_odds_160000Z_p3.json",
    ]


def test_asks_for_today_and_tomorrow_in_eastern_time(tmp_path):
    session = FakeSession()
    late_utc = datetime(2026, 12, 21, 2, 0, tzinfo=UTC)  # still Dec 20 in New York

    run(make_client(session), tmp_path, window_hours=24, now=late_utc)

    assert session.calls[0][1]["dates[]"] == ["2026-12-20", "2026-12-21"]


def test_window_limits_which_games_are_pulled(tmp_path):
    summary = run(make_client(FakeSession()), tmp_path, window_hours=5, now=NOW)

    assert summary.games_pulled == [1]


def test_waits_between_calls_but_not_before_the_first(tmp_path):
    sleeps = []
    session = FakeSession()

    run(make_client(session, sleeps), tmp_path, window_hours=24, now=NOW)

    assert sleeps == [13] * (len(session.calls) - 1)


def test_later_run_saves_a_new_snapshot_and_keeps_the_old_one(tmp_path):
    session = FakeSession()
    first = run(make_client(session), tmp_path, window_hours=24, now=NOW)
    half_hour_later = datetime(2026, 12, 20, 16, 30, tzinfo=UTC)

    second = run(make_client(session), tmp_path, window_hours=24, now=half_hour_later)

    assert second.games_pulled == [1, 2]
    assert all("_163000Z" in path.name for path in second.files_written)
    assert all(path.exists() for path in first.files_written)
    assert not set(first.files_written) & set(second.files_written)


def test_game_is_no_longer_pulled_after_it_tips(tmp_path):
    session = FakeSession()
    after_first_tip = datetime(2026, 12, 20, 20, 30, tzinfo=UTC)  # game 1 tipped at 20:00

    summary = run(make_client(session), tmp_path, window_hours=24, now=after_first_tip)

    assert summary.games_pulled == [2]


def test_no_games_in_window_makes_one_call_and_saves_nothing(tmp_path):
    session = FakeSession()

    summary = run(make_client(session), tmp_path, window_hours=1.5, now=NOW)

    assert summary.status == "nothing_to_pull"
    assert summary.calls == 1  # only the games list
    assert list(tmp_path.rglob("*.json*")) == []


def test_http_error_raises_without_the_key(tmp_path):
    class UnauthorizedSession:
        def get(self, url, params, headers, timeout):
            return FakeResponse("Unauthorized", status=401)

    with pytest.raises(BdlApiError, match="HTTP 401") as error:
        run(make_client(UnauthorizedSession()), tmp_path, window_hours=24, now=NOW)

    assert FAKE_KEY not in str(error.value)


def test_connection_error_does_not_leak_the_key(tmp_path):
    class BrokenSession:
        def get(self, url, params, headers, timeout):
            raise requests.ConnectionError(f"failed with {headers['Authorization']}")

    with pytest.raises(BdlApiError) as error:
        run(make_client(BrokenSession()), tmp_path, window_hours=24, now=NOW)

    assert FAKE_KEY not in str(error.value)
