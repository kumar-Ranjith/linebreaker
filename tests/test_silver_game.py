"""Tests for the Silver game and team job, on a local Iceberg warehouse."""

import gzip
import json
from datetime import date

import pytest

pytest.importorskip("pyspark")

from transform.spark.game import GAME_TABLE, TEAM_TABLE, run  # noqa: E402

pytestmark = pytest.mark.spark


def team(team_id, abbreviation):
    return {
        "id": team_id,
        "abbreviation": abbreviation,
        "city": "City",
        "name": "Name",
        "full_name": f"City {abbreviation}",
        "conference": "East",
        "division": "Atlantic",
    }


def game(game_id, home, visitor, status="Final", period=4, when="2026-12-19T00:30:00.000Z", **more):
    row = {
        "id": game_id,
        "date": "2026-12-18",
        "datetime": when,
        "season": 2026,
        "status": status,
        "period": period,
        "postseason": False,
        "postponed": False,
        "home_team_score": 110,
        "visitor_team_score": 104,
        "home_team": home,
        "visitor_team": visitor,
    }
    row.update(more)
    return row


BOS, NYK, LAL = team(2, "BOS"), team(20, "NYK"), team(14, "LAL")


def write_date(raw_root, day, games):
    folder = raw_root / "stats" / f"game_date={day}"
    folder.mkdir(parents=True)
    with gzip.open(folder / "games.json.gz", "wt") as handle:
        json.dump({"data": games}, handle)
    (folder / "_SUCCESS").write_text("{}")


@pytest.fixture
def raw_root(tmp_path, spark):
    spark.sql(f"DROP TABLE IF EXISTS {GAME_TABLE}")
    spark.sql(f"DROP TABLE IF EXISTS {TEAM_TABLE}")
    write_date(tmp_path, "2026-12-18", [game(1, BOS, NYK), game(2, LAL, BOS, period=5)])
    return tmp_path


def games_by_id(spark):
    return {row["game_id"]: row for row in spark.table(GAME_TABLE).collect()}


def test_one_row_per_game_and_per_team(spark, raw_root):
    assert run(spark, raw_root) == (2, 3)


def test_game_columns_are_typed(spark, raw_root):
    run(spark, raw_root)
    first = games_by_id(spark)[1]

    assert first["game_date"] == date(2026, 12, 18)
    # Compare as UTC text. Collecting a timestamp into Python would shift it
    # to the timezone of the machine running the test.
    tip = spark.sql(
        f"SELECT date_format(tip_time_utc, 'yyyy-MM-dd HH:mm') FROM {GAME_TABLE} WHERE game_id = 1"
    ).collect()[0][0]
    assert tip == "2026-12-19 00:30"
    assert (first["home_team_id"], first["visitor_team_id"]) == (2, 20)
    assert (first["home_score"], first["visitor_score"]) == (110, 104)
    assert first["is_final"] is True


def test_overtime_comes_from_the_period_count(spark, raw_root):
    run(spark, raw_root)
    games = games_by_id(spark)

    assert games[1]["went_to_overtime"] is False
    assert games[2]["went_to_overtime"] is True


def test_rerun_adds_no_rows(spark, raw_root):
    assert run(spark, raw_root) == run(spark, raw_root) == (2, 3)


def test_missing_tip_time_is_null_not_an_error(spark, tmp_path):
    spark.sql(f"DROP TABLE IF EXISTS {GAME_TABLE}")
    write_date(tmp_path, "2026-12-18", [game(7, BOS, NYK, when=None)])

    run(spark, tmp_path)

    assert games_by_id(spark)[7]["tip_time_utc"] is None


def test_updated_score_replaces_the_old_row(spark, raw_root, tmp_path_factory):
    run(spark, raw_root)
    later = tmp_path_factory.mktemp("later")
    write_date(later, "2026-12-18", [game(1, BOS, NYK, home_team_score=112)])

    counts = run(spark, later)

    assert counts == (2, 3)
    assert games_by_id(spark)[1]["home_score"] == 112
