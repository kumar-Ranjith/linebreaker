"""Tests for the daily odds pull. No network: the HTTP session is a fake."""

import json
from datetime import UTC, datetime

import pytest
import requests

from ingest.odds_pull import OddsApiError, OddsClient, run

NOW = datetime(2026, 12, 20, 16, 0, tzinfo=UTC)
FAKE_KEY = "not-a-real-key"

EVENTS = [
    {"id": "early", "commence_time": "2026-12-20T20:10:00Z", "home_team": "A", "away_team": "B"},
    {"id": "late", "commence_time": "2026-12-21T01:10:00Z", "home_team": "C", "away_team": "D"},
    {"id": "started", "commence_time": "2026-12-20T15:00:00Z", "home_team": "E", "away_team": "F"},
]


class FakeResponse:
    def __init__(self, body, remaining, cost, status=200):
        self.text = json.dumps(body)
        self.status_code = status
        self.headers = {"x-requests-remaining": str(remaining), "x-requests-last": str(cost)}


class FakeSession:
    """Stands in for requests.Session and keeps a credit balance like the API."""

    def __init__(self, balance):
        self.balance = balance
        self.calls = []
        self.params = []

    def get(self, url, params, timeout):
        self.calls.append(url)
        self.params.append(dict(params))
        if url.endswith("/events"):
            return FakeResponse(EVENTS, self.balance, 0)
        if url.endswith("/odds") and "/events/" not in url:
            # One credit per market per region, like the real API.
            cost = len(params["markets"].split(","))
            self.balance -= cost
            return FakeResponse([], self.balance, cost)
        self.balance -= 1
        return FakeResponse({"bookmakers": []}, self.balance, 1)

    @property
    def paid_calls(self):
        return [url for url in self.calls if not url.endswith("/events")]


def make_client(session, floor=60):
    return OddsClient(FAKE_KEY, floor, session=session)


def test_pulls_game_lines_and_props_for_games_in_window(tmp_path):
    session = FakeSession(balance=500)

    summary = run(make_client(session), tmp_path, window_hours=24, now=NOW)

    assert summary.status == "ok"
    assert summary.events_pulled == ["early", "late"]
    # 3 for game lines, 3 for the exchanges, 1 per game for props
    assert summary.credits_spent == 8
    names = sorted(path.name for path in summary.files_written)
    assert names == [
        "events_160000Z.json",
        "exchange_odds_160000Z.json",
        "game_odds_160000Z.json",
        "player_points_early_160000Z.json",
        "player_points_late_160000Z.json",
    ]
    assert all(path.parent.name == "date=2026-12-20" for path in summary.files_written)


def test_exchanges_call_asks_for_the_three_game_markets_once(tmp_path):
    # One call for all games: Kalshi and Polymarket moneyline, spread, total.
    session = FakeSession(balance=500)

    run(make_client(session), tmp_path, window_hours=24, now=NOW)

    exchange_calls = [p for p in session.params if p.get("regions") == "us_ex"]
    assert len(exchange_calls) == 1
    assert exchange_calls[0]["markets"] == "h2h,spreads,totals"
    assert exchange_calls[0]["eventIds"] == "early,late"


def test_window_limits_which_games_are_pulled(tmp_path):
    session = FakeSession(balance=500)

    summary = run(make_client(session), tmp_path, window_hours=5, now=NOW)

    assert summary.events_pulled == ["early"]


def test_trigger_waits_until_a_game_is_close_to_tip(tmp_path):
    # At 16:00 the first tip (20:10) is more than 90 minutes away.
    session = FakeSession(balance=500)

    summary = run(make_client(session), tmp_path, window_hours=6, now=NOW, trigger_minutes=90)

    assert summary.status == "nothing_to_pull"
    assert session.paid_calls == []
    assert list(tmp_path.rglob("*.json")) == []


def test_trigger_pulls_the_whole_window_once_a_game_is_close(tmp_path):
    # At 19:00 the 20:10 game is inside the trigger, and the 01:10 game is
    # inside the 7 hour window, so one paid run takes both.
    session = FakeSession(balance=500)
    close_to_tip = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)

    summary = run(
        make_client(session), tmp_path, window_hours=7, now=close_to_tip, trigger_minutes=90
    )

    assert summary.status == "ok"
    assert summary.events_pulled == ["early", "late"]


def test_trigger_ignores_games_already_pulled(tmp_path):
    # Once the early game is saved, it must not keep triggering paid runs.
    session = FakeSession(balance=500)
    close_to_tip = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)
    run(make_client(session), tmp_path, window_hours=2, now=close_to_tip, trigger_minutes=90)
    paid_after_first = len(session.paid_calls)

    half_hour_later = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
    summary = run(
        make_client(session), tmp_path, window_hours=7, now=half_hour_later, trigger_minutes=90
    )

    assert summary.status == "nothing_to_pull"
    assert len(session.paid_calls) == paid_after_first


def test_started_game_is_reported_as_missed_not_pulled(tmp_path):
    session = FakeSession(balance=500)

    summary = run(make_client(session), tmp_path, window_hours=24, now=NOW)

    assert summary.events_missed == ["started"]
    assert "started" not in summary.events_pulled


def test_stops_cleanly_when_credits_start_below_floor(tmp_path):
    session = FakeSession(balance=59)

    summary = run(make_client(session, floor=60), tmp_path, window_hours=24, now=NOW)

    assert summary.status == "stopped_at_floor"
    assert session.paid_calls == []
    assert summary.credits_spent == 0


def test_stops_part_way_when_balance_drops_below_floor(tmp_path):
    # 66 credits: game lines cost 3 and the exchanges call 3, leaving 60. One
    # props call leaves 59, so the second props call must not happen.
    session = FakeSession(balance=66)

    summary = run(make_client(session, floor=60), tmp_path, window_hours=24, now=NOW)

    assert summary.status == "stopped_at_floor"
    assert summary.events_pulled == ["early"]
    assert len(session.paid_calls) == 3
    assert summary.credits_remaining == 59


def test_rerun_spends_nothing_and_writes_nothing(tmp_path):
    session = FakeSession(balance=500)
    run(make_client(session), tmp_path, window_hours=24, now=NOW)
    files_after_first = sorted(tmp_path.rglob("*.json"))
    paid_after_first = len(session.paid_calls)

    summary = run(make_client(session), tmp_path, window_hours=24, now=NOW)

    assert summary.status == "nothing_to_pull"
    assert len(session.paid_calls) == paid_after_first
    assert sorted(tmp_path.rglob("*.json")) == files_after_first


def test_error_message_does_not_leak_the_key(tmp_path):
    class BrokenSession:
        def get(self, url, params, timeout):
            raise requests.ConnectionError(f"failed: {url}?apiKey={params['apiKey']}")

    with pytest.raises(OddsApiError) as error:
        run(make_client(BrokenSession()), tmp_path, window_hours=24, now=NOW)

    assert FAKE_KEY not in str(error.value)


def test_http_error_raises_without_the_key(tmp_path):
    class UnauthorizedSession:
        def get(self, url, params, timeout):
            return FakeResponse({"message": "bad key"}, remaining=0, cost=0, status=401)

    with pytest.raises(OddsApiError, match="HTTP 401") as error:
        run(make_client(UnauthorizedSession()), tmp_path, window_hours=24, now=NOW)

    assert FAKE_KEY not in str(error.value)
