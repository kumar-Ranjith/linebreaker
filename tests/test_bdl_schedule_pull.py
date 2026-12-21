"""Tests for the upcoming games pull. No network: the HTTP session is a fake."""

import gzip
import json
from datetime import UTC, datetime

import pytest

from ingest.bdl_client import BdlApiError, BdlClient
from ingest.bdl_schedule_pull import run

# 03:30 UTC on the 22nd is still the evening of the 21st in US Eastern.
NOW = datetime(2026, 12, 22, 3, 30, 15, tzinfo=UTC)


class FakeResponse:
    def __init__(self, body, status=200):
        self.text = json.dumps(body)
        self.status_code = status


class FakeSession:
    """Serves the games in pages of two."""

    def __init__(self, games=5, fail_on_page=None):
        self.games = [{"id": i} for i in range(games)]
        self.fail_on_page = fail_on_page
        self.calls = []

    def get(self, url, params, headers, timeout):
        self.calls.append(dict(params))
        start = params.get("cursor", 0)
        if self.fail_on_page == len(self.calls):
            return FakeResponse("Server Error", status=500)
        meta = {"next_cursor": start + 2} if start + 2 < len(self.games) else {}
        return FakeResponse({"data": self.games[start : start + 2], "meta": meta})


def client(session):
    return BdlClient("test-key", 0, session=session, sleep=lambda seconds: None)


def saved(paths):
    return [json.loads(gzip.open(path, "rt").read())["data"] for path in paths]


def test_asks_for_today_in_us_eastern_through_the_days_ahead(tmp_path):
    session = FakeSession(games=1)
    run(client(session), tmp_path, days_ahead=3, now=NOW)

    assert session.calls[0]["start_date"] == "2026-12-21"
    assert session.calls[0]["end_date"] == "2026-12-23"


def test_one_day_ahead_means_today_only(tmp_path):
    session = FakeSession(games=1)
    run(client(session), tmp_path, days_ahead=1, now=NOW)

    assert session.calls[0]["start_date"] == session.calls[0]["end_date"] == "2026-12-21"


def test_every_page_is_saved_under_the_utc_pull_date(tmp_path):
    paths = run(client(FakeSession(games=5)), tmp_path, now=NOW)

    folder = tmp_path / "schedule" / "date=2026-12-22"
    assert [path.name for path in paths] == [
        "games_033015Z_p001.json.gz",
        "games_033015Z_p002.json.gz",
        "games_033015Z_p003.json.gz",
    ]
    assert all(path.parent == folder for path in paths)
    assert [len(page) for page in saved(paths)] == [2, 2, 1]


def test_a_second_pull_adds_files_and_keeps_the_first(tmp_path):
    run(client(FakeSession(games=1)), tmp_path, now=NOW)
    run(client(FakeSession(games=1)), tmp_path, now=NOW.replace(hour=15))

    names = sorted(path.name for path in (tmp_path / "schedule").rglob("*.json.gz"))
    assert names == ["games_033015Z_p001.json.gz", "games_153015Z_p001.json.gz"]


def test_a_day_with_no_games_still_saves_the_empty_answer(tmp_path):
    paths = run(client(FakeSession(games=0)), tmp_path, now=NOW)

    assert saved(paths) == [[]]


def test_a_failed_page_leaves_no_files(tmp_path):
    with pytest.raises(BdlApiError):
        run(client(FakeSession(games=5, fail_on_page=2)), tmp_path, now=NOW)

    assert not list(tmp_path.rglob("*.json.gz"))
