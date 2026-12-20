"""Tests for the Silver player_game job. They start a local Spark session and
use an Iceberg warehouse in a temporary folder, so nothing touches R2."""

import gzip
import json
from datetime import date, datetime

import pytest

pyspark = pytest.importorskip("pyspark")

from transform.spark.player_game import TABLE, complete_dates, run, transform  # noqa: E402
from transform.spark.session import build_spark  # noqa: E402

pytestmark = pytest.mark.spark

LOADED_AT = datetime(2026, 12, 20, 11, 0)
GAME = {
    "id": 900,
    "date": "2026-12-18",
    "season": 2026,
    "postseason": False,
    "home_team_id": 4,
    "visitor_team_id": 21,
}


def stat_row(stat_id, player_id, team_id, minutes, pts=10, **overrides):
    row = {
        "id": stat_id,
        "min": minutes,
        "fgm": 4, "fga": 9, "fg3m": 1, "fg3a": 3, "ftm": 1, "fta": 2,
        "oreb": 1, "dreb": 4, "reb": 5, "ast": 3, "stl": 1, "blk": 0,
        "turnover": 2, "pf": 2, "pts": pts, "plus_minus": 5,
        "player": {"id": player_id, "first_name": "A", "last_name": "B", "position": "G"},
        "team": {"id": team_id},
        "game": GAME,
    }  # fmt: skip
    row.update(overrides)
    return row


ROWS = [
    stat_row(1, 101, 4, "35:30", pts=28),  # home starter
    stat_row(2, 102, 21, "30", pts=12),  # away, whole minutes
    stat_row(3, 103, 21, "0", pts=0),  # did not play
    stat_row(4, 104, 4, None, pts=0),  # minutes missing
]


def write_date(raw_root, day, rows, success=True):
    folder = raw_root / "stats" / f"game_date={day}"
    folder.mkdir(parents=True)
    with gzip.open(folder / "stats_p001.json.gz", "wt") as handle:
        json.dump({"data": rows, "meta": {}}, handle)
    if success:
        (folder / "_SUCCESS").write_text("{}")
    return folder


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    session = build_spark(warehouse=str(tmp_path_factory.mktemp("warehouse")))
    yield session
    session.stop()


@pytest.fixture
def raw_root(tmp_path, spark):
    spark.sql(f"DROP TABLE IF EXISTS {TABLE}")
    write_date(tmp_path, "2026-12-18", ROWS)
    return tmp_path


def by_player(spark):
    return {row["player_id"]: row for row in spark.table(TABLE).collect()}


def test_loads_one_row_per_player_per_game(spark, raw_root):
    total = run(spark, raw_root)

    assert total == 4
    keys = spark.table(TABLE).select("player_id", "game_id").distinct().count()
    assert keys == 4


def test_minutes_are_parsed_and_played_is_set(spark, raw_root):
    run(spark, raw_root)
    rows = by_player(spark)

    assert rows[101]["minutes"] == 35.5
    assert rows[102]["minutes"] == 30.0
    assert rows[103]["minutes"] == 0.0
    assert rows[104]["minutes"] == 0.0
    assert [rows[p]["played"] for p in (101, 102, 103, 104)] == [True, True, False, False]


def test_home_and_opponent_come_from_the_game(spark, raw_root):
    run(spark, raw_root)
    rows = by_player(spark)

    assert (rows[101]["is_home"], rows[101]["opponent_team_id"]) == (True, 21)
    assert (rows[102]["is_home"], rows[102]["opponent_team_id"]) == (False, 4)
    assert rows[101]["game_date"] == date(2026, 12, 18)
    assert rows[101]["tov"] == 2


def test_rerun_adds_no_rows(spark, raw_root):
    first = run(spark, raw_root)
    second = run(spark, raw_root)

    assert first == second == 4


def test_corrected_stats_update_the_existing_row(spark, raw_root, tmp_path_factory):
    run(spark, raw_root)
    corrected_root = tmp_path_factory.mktemp("corrected")
    write_date(corrected_root, "2026-12-18", [stat_row(1, 101, 4, "35:30", pts=30)])

    total = run(spark, corrected_root)

    assert total == 4
    assert by_player(spark)[101]["pts"] == 30


def test_duplicate_source_rows_keep_the_newest(spark):
    rows = [stat_row(1, 101, 4, "10:00", pts=5), stat_row(9, 101, 4, "12:00", pts=7)]
    raw = spark.createDataFrame([(json.dumps({"data": rows}),)], ["value"])
    from pyspark.sql import functions as F

    from transform.spark.player_game import RAW_SCHEMA

    parsed = raw.select(F.from_json("value", RAW_SCHEMA).alias("j")).select("j.*")
    result = transform(parsed, LOADED_AT).collect()

    assert len(result) == 1
    assert result[0]["pts"] == 7


def test_dates_without_success_marker_are_not_loaded(spark, raw_root):
    write_date(raw_root, "2026-12-19", [stat_row(5, 105, 4, "20:00")], success=False)

    assert [folder.name for folder in complete_dates(raw_root)] == ["game_date=2026-12-18"]
    assert run(spark, raw_root) == 4


def test_since_filters_older_dates(raw_root):
    write_date(raw_root, "2026-12-10", [stat_row(6, 106, 4, "20:00")])

    recent = complete_dates(raw_root, since=date(2026, 12, 15))

    assert [folder.name for folder in recent] == ["game_date=2026-12-18"]


def test_complete_date_with_no_games_is_skipped(spark, raw_root):
    off_day = raw_root / "stats" / "game_date=2026-12-24"
    off_day.mkdir()
    (off_day / "_SUCCESS").write_text("{}")

    assert [folder.name for folder in complete_dates(raw_root)] == ["game_date=2026-12-18"]
    assert run(spark, raw_root) == 4
