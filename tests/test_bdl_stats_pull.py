"""Tests for the balldontlie stats and injuries pulls. No network."""

import gzip
import json
from datetime import UTC, date, datetime

import pytest

from ingest import bdl_injuries_pull
from ingest.bdl_client import BdlApiError, BdlClient
from ingest.bdl_stats_pull import date_dir, date_range, is_done, run

NOW = datetime(2026, 12, 20, 10, 30, tzinfo=UTC)
DAY = date(2026, 12, 18)
OFF_DAY = date(2026, 12, 24)
LIVE_DAY = date(2026, 12, 19)


class FakeResponse:
    def __init__(self, body, status=200):
        self.text = json.dumps(body)
        self.status_code = status


class FakeSession:
    """DAY has two final games and two pages of stats. LIVE_DAY has a game in
    progress. OFF_DAY has no games. Injuries come back in two pages."""

    def __init__(self, fail_on_stats_page_two=False):
        self.calls = []
        self.fail_on_stats_page_two = fail_on_stats_page_two

    def get(self, url, params, headers, timeout):
        path = url.split("balldontlie.io")[1]
        self.calls.append((path, dict(params)))
        second_page = "cursor" in params
        if path == "/v1/games":
            day = params["dates[]"]
            if day == str(DAY):
                return FakeResponse({"data": [{"id": 1, "status": "Final"}] * 2})
            if day == str(LIVE_DAY):
                return FakeResponse({"data": [{"id": 3, "status": "3rd Qtr"}]})
            return FakeResponse({"data": []})
        if path == "/v1/stats" and second_page and self.fail_on_stats_page_two:
            return FakeResponse("Server Error", status=500)
        if second_page:
            return FakeResponse({"data": [{"id": 3}], "meta": {}})
        return FakeResponse({"data": [{"id": 1}, {"id": 2}], "meta": {"next_cursor": 7}})


def make_client(session):
    return BdlClient("not-a-real-key", 13, session=session, sleep=lambda seconds: None)


def read_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def test_pulls_every_page_and_marks_the_date_done(tmp_path):
    summary = run(make_client(FakeSession()), tmp_path, [DAY], now=NOW)

    folder = date_dir(tmp_path, DAY)
    assert summary.done == ["2026-12-18"]
    assert summary.stat_rows == 3
    assert sorted(path.name for path in folder.iterdir()) == [
        "_SUCCESS",
        "games.json.gz",
        "stats_p001.json.gz",
        "stats_p002.json.gz",
    ]
    assert read_gz(folder / "stats_p002.json.gz")["data"] == [{"id": 3}]
    record = json.loads((folder / "_SUCCESS").read_text())
    assert record == {
        "game_date": "2026-12-18",
        "games": 2,
        "stat_rows": 3,
        "stat_pages": 2,
        "pulled_at_utc": "2026-12-20T10:30:00Z",
    }


def test_rerun_makes_no_calls_and_changes_nothing(tmp_path):
    run(make_client(FakeSession()), tmp_path, [DAY], now=NOW)
    files_after_first = sorted(tmp_path.rglob("*"))
    second = FakeSession()

    summary = run(make_client(second), tmp_path, [DAY], now=NOW)

    assert summary.skipped == ["2026-12-18"]
    assert second.calls == []
    assert sorted(tmp_path.rglob("*")) == files_after_first


def test_date_with_unfinished_game_is_not_pulled(tmp_path):
    session = FakeSession()

    summary = run(make_client(session), tmp_path, [LIVE_DAY], now=NOW)

    assert summary.not_final == ["2026-12-19"]
    assert not is_done(tmp_path, LIVE_DAY)
    assert [path for path, _ in session.calls] == ["/v1/games"]  # no stats call


def test_day_with_no_games_is_marked_done_without_a_stats_call(tmp_path):
    session = FakeSession()

    summary = run(make_client(session), tmp_path, [OFF_DAY], now=NOW)

    assert summary.done == ["2026-12-24"]
    assert is_done(tmp_path, OFF_DAY)
    assert [path for path, _ in session.calls] == ["/v1/games"]


def test_failure_part_way_leaves_the_date_not_done(tmp_path):
    session = FakeSession(fail_on_stats_page_two=True)

    with pytest.raises(BdlApiError, match="HTTP 500"):
        run(make_client(session), tmp_path, [DAY], now=NOW)

    assert not is_done(tmp_path, DAY)
    assert not date_dir(tmp_path, DAY).exists()


def test_failed_date_is_pulled_on_the_next_run(tmp_path):
    with pytest.raises(BdlApiError):
        run(make_client(FakeSession(fail_on_stats_page_two=True)), tmp_path, [DAY], now=NOW)

    summary = run(make_client(FakeSession()), tmp_path, [DAY], now=NOW)

    assert summary.done == ["2026-12-18"]
    assert is_done(tmp_path, DAY)


def test_date_range_includes_both_ends():
    assert date_range(date(2026, 12, 30), date(2027, 1, 1)) == [
        date(2026, 12, 30),
        date(2026, 12, 31),
        date(2027, 1, 1),
    ]


def test_injuries_snapshot_saves_every_page(tmp_path):
    written = bdl_injuries_pull.run(make_client(FakeSession()), tmp_path, now=NOW)

    assert [path.name for path in written] == [
        "injuries_103000Z_p001.json.gz",
        "injuries_103000Z_p002.json.gz",
    ]
    assert written[0].parent == tmp_path / "injuries" / "date=2026-12-20"
    assert read_gz(written[1])["data"] == [{"id": 3}]


def test_injuries_failure_leaves_no_partial_snapshot(tmp_path):
    class FailsOnPageTwo(FakeSession):
        def get(self, url, params, headers, timeout):
            if "cursor" in params:
                return FakeResponse("Server Error", status=500)
            return super().get(url, params, headers, timeout)

    with pytest.raises(BdlApiError):
        bdl_injuries_pull.run(make_client(FailsOnPageTwo()), tmp_path, now=NOW)

    assert list(tmp_path.rglob("*.gz")) == []
