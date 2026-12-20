"""Tests for the past seasons backfill. No network: the HTTP session is a fake."""

import json
from datetime import UTC, datetime

import pytest

from ingest.bdl_backfill import run, season_file
from ingest.bdl_client import BdlApiError, BdlClient

NOW = datetime(2026, 12, 21, 5, 17, tzinfo=UTC)

# Season -> dates with games. One game per date keeps the fake small.
SEASONS = {
    2025: ["2025-10-21", "2025-10-22", "2025-10-24"],
    2024: ["2024-10-22", "2024-10-23"],
}


class FakeResponse:
    def __init__(self, body, status=200):
        self.text = json.dumps(body)
        self.status_code = status


class FakeSession:
    """Serves the season lists in pages of two games, and one stats page per date."""

    def __init__(self, fail_on_stats_for=None):
        self.calls = []
        self.fail_on_stats_for = fail_on_stats_for

    def get(self, url, params, headers, timeout):
        path = url.split("balldontlie.io")[1]
        self.calls.append((path, dict(params)))
        if path == "/v1/games" and "seasons[]" in params:
            days = SEASONS[params["seasons[]"]]
            start = params.get("cursor", 0)
            page = [{"id": i, "date": day} for i, day in enumerate(days)][start : start + 2]
            meta = {"next_cursor": start + 2} if start + 2 < len(days) else {}
            return FakeResponse({"data": page, "meta": meta})
        if path == "/v1/games":
            return FakeResponse({"data": [{"id": 1, "status": "Final"}]})
        if params["dates[]"] == self.fail_on_stats_for:
            return FakeResponse("Server Error", status=500)
        return FakeResponse({"data": [{"id": 10}, {"id": 11}], "meta": {}})

    def season_list_calls(self):
        return [p for path, p in self.calls if path == "/v1/games" and "seasons[]" in p]


class FakeClock:
    """Moves forward a set number of minutes each time a date is pulled."""

    def __init__(self, session, minutes_per_stats_call):
        self.session = session
        self.minutes = minutes_per_stats_call

    def __call__(self):
        stats_calls = sum(1 for path, _ in self.session.calls if path == "/v1/stats")
        return stats_calls * self.minutes * 60


def make_client(session):
    return BdlClient("not-a-real-key", 13, session=session, sleep=lambda seconds: None)


def done_dates(out_root):
    return sorted(p.parent.name.split("=")[1] for p in out_root.glob("stats/game_date=*/_SUCCESS"))


def test_pulls_every_game_date_of_every_season(tmp_path):
    session = FakeSession()

    summary = run(make_client(session), tmp_path, [2025, 2024], max_minutes=60, now=NOW)

    assert summary.status == "complete"
    assert summary.pulled == SEASONS[2025] + SEASONS[2024]  # newest season first
    assert done_dates(tmp_path) == sorted(SEASONS[2025] + SEASONS[2024])
    assert (summary.remaining, summary.stat_rows) == (0, 10)


def test_season_list_follows_pagination_and_is_saved(tmp_path):
    session = FakeSession()

    run(make_client(session), tmp_path, [2025], max_minutes=60, now=NOW)

    assert [p.get("cursor") for p in session.season_list_calls()] == [None, 2]
    assert season_file(tmp_path, 2025).exists()


def test_second_run_makes_no_calls_at_all(tmp_path):
    run(make_client(FakeSession()), tmp_path, [2025, 2024], max_minutes=60, now=NOW)
    session = FakeSession()

    summary = run(make_client(session), tmp_path, [2025, 2024], max_minutes=60, now=NOW)

    assert summary.status == "complete"
    assert summary.pulled == []
    assert session.calls == []


def test_stops_at_the_time_budget_and_counts_what_is_left(tmp_path):
    session = FakeSession()
    clock = FakeClock(session, minutes_per_stats_call=10)

    summary = run(make_client(session), tmp_path, [2025, 2024], 15, now=NOW, clock=clock)

    assert summary.status == "out_of_time"
    assert summary.pulled == ["2025-10-21", "2025-10-22"]  # the third would start at 20 minutes
    assert summary.remaining == 1  # of the season that was started
    assert done_dates(tmp_path) == ["2025-10-21", "2025-10-22"]
    assert not season_file(tmp_path, 2024).exists()  # never reached


def test_next_run_carries_on_where_the_last_one_stopped(tmp_path):
    first = FakeSession()
    run(make_client(first), tmp_path, [2025, 2024], 15, now=NOW, clock=FakeClock(first, 10))
    second = FakeSession()

    summary = run(make_client(second), tmp_path, [2025, 2024], max_minutes=60, now=NOW)

    assert summary.pulled == ["2025-10-24", "2024-10-22", "2024-10-23"]
    assert [p["seasons[]"] for p in second.season_list_calls()] == [2024]  # 2025 was saved


def test_zero_budget_pulls_nothing(tmp_path):
    session = FakeSession()

    summary = run(make_client(session), tmp_path, [2025], max_minutes=0, now=NOW)

    assert summary.status == "out_of_time"
    assert session.calls == []


def test_date_already_pulled_by_the_nightly_job_is_not_pulled_again(tmp_path):
    done = tmp_path / "stats" / "game_date=2025-10-22"
    done.mkdir(parents=True)
    (done / "_SUCCESS").write_text("{}")

    summary = run(make_client(FakeSession()), tmp_path, [2025], max_minutes=60, now=NOW)

    assert summary.pulled == ["2025-10-21", "2025-10-24"]


def test_failed_call_keeps_finished_dates_and_marks_nothing_half_done(tmp_path):
    session = FakeSession(fail_on_stats_for="2025-10-22")

    with pytest.raises(BdlApiError, match="HTTP 500"):
        run(make_client(session), tmp_path, [2025], max_minutes=60, now=NOW)

    assert done_dates(tmp_path) == ["2025-10-21"]
    assert not list(tmp_path.glob("stats/*.tmp/_SUCCESS"))


def test_failed_season_list_is_not_saved_as_if_complete(tmp_path):
    class FailsOnSecondPage(FakeSession):
        def get(self, url, params, headers, timeout):
            if "cursor" in params:
                self.calls.append(("/v1/games", dict(params)))
                return FakeResponse("Server Error", status=500)
            return super().get(url, params, headers, timeout)

    with pytest.raises(BdlApiError):
        run(make_client(FailsOnSecondPage()), tmp_path, [2025], max_minutes=60, now=NOW)

    assert not season_file(tmp_path, 2025).exists()
    assert done_dates(tmp_path) == []
