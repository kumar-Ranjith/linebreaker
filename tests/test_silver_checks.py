"""Tests for the nightly Silver checks."""

from datetime import date, datetime

import pytest

pytest.importorskip("pyspark")

from transform.spark import game, injuries, odds_lines, odds_names, player_game, team_game  # noqa: E402
from transform.spark.checks import CHECKS, Check, _duplicate_keys, run_checks  # noqa: E402

pytestmark = pytest.mark.spark

ALL_TABLES = {
    player_game.TABLE: player_game.CREATE_TABLE,
    game.GAME_TABLE: game.CREATE_GAME,
    game.TEAM_TABLE: game.CREATE_TEAM,
    team_game.TABLE: team_game.CREATE_TABLE,
    injuries.TABLE: injuries.CREATE_TABLE,
    odds_lines.GAME_LINE_TABLE: odds_lines.CREATE_GAME_LINE,
    odds_lines.PROP_LINE_TABLE: odds_lines.CREATE_PROP_LINE,
    odds_names.EVENT_MAP_TABLE: odds_names.CREATE_EVENT_MAP,
    odds_names.PLAYER_MAP_TABLE: odds_names.CREATE_PLAYER_MAP,
}


@pytest.fixture
def empty_tables(spark):
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    for table, create_sql in ALL_TABLES.items():
        spark.sql(f"DROP TABLE IF EXISTS {table}")
        spark.sql(create_sql)
    yield
    for table in ALL_TABLES:
        spark.sql(f"DROP TABLE IF EXISTS {table}")


def results(spark, checks=CHECKS):
    return dict(run_checks(spark, checks))


def insert(spark, table, rows):
    """Add rows given as dicts. Columns a row does not mention are null."""
    schema = spark.table(table).schema
    full_rows = [tuple(row.get(field.name) for field in schema.fields) for row in rows]
    spark.createDataFrame(full_rows, schema).writeTo(table).append()


def test_every_check_runs_against_the_real_table_definitions(spark, empty_tables):
    # Empty tables break no rule. This also proves every query names columns
    # that exist, so a renamed column cannot quietly disable a check.
    outcome = results(spark)

    assert len(outcome) == len(CHECKS)
    assert set(outcome.values()) == {0}


def test_check_is_skipped_when_its_table_does_not_exist(spark, empty_tables):
    spark.sql(f"DROP TABLE {team_game.TABLE}")
    outcome = results(spark)

    assert outcome["team_game: two teams per game"] is None
    assert outcome["game: one row per (game_id)"] == 0


def test_duplicate_key_is_counted(spark, empty_tables):
    insert(spark, game.GAME_TABLE, [{"game_id": i} for i in (1, 1, 2, 3, 3)])

    assert results(spark, [_duplicate_keys("game", "game_id")]) == {
        "game: one row per (game_id)": 2
    }


def test_played_row_without_points_is_caught(spark, empty_tables):
    stats = {"game_id": 900, "minutes": 30.0, "reb": 5, "ast": 3}
    insert(
        spark,
        player_game.TABLE,
        [
            {**stats, "player_id": 1, "played": True, "pts": None},  # played, points missing
            {**stats, "player_id": 2, "played": True, "pts": 10},  # fine
            {"player_id": 3, "game_id": 900, "played": False, "minutes": 0.0},  # did not play
        ],
    )
    name = "player_game: a player who played has points, rebounds and assists"

    assert results(spark)[name] == 1


def test_team_points_that_do_not_match_the_score_are_caught(spark, empty_tables):
    insert(
        spark,
        game.GAME_TABLE,
        [
            {"game_id": 900, "is_final": True, "home_score": 110, "visitor_score": 104,
             "game_date": date(2026, 12, 18)},
            {"game_id": 901, "is_final": False},
        ],
    )  # fmt: skip
    insert(
        spark,
        team_game.TABLE,
        [
            {"team_id": 2, "game_id": 900, "is_home": True, "pts": 110},
            {"team_id": 20, "game_id": 900, "is_home": False, "pts": 99},  # 5 short
            {"team_id": 2, "game_id": 901, "is_home": True, "pts": 40},  # not final: ignored
            {"team_id": 14, "game_id": 901, "is_home": False, "pts": 38},
        ],
    )

    assert results(spark)["team_game: summed player points equal the final score"] == 1
    assert results(spark)["team_game: two teams per game"] == 0


def test_two_main_lines_for_one_player_are_caught(spark, empty_tables):
    key = {
        "event_id": "e",
        "book_key": "b",
        "market_key": "player_points",
        "snapshot_ts": datetime(2026, 12, 20, 19, 56, 10),
    }
    insert(
        spark,
        odds_lines.PROP_LINE_TABLE,
        [
            {**key, "player_name": "A", "line": 20.5, "is_main_line": True},
            {**key, "player_name": "A", "line": 21.5, "is_main_line": True},
            {**key, "player_name": "B", "line": 9.5, "is_main_line": True},
            {**key, "player_name": "C", "line": 9.5, "is_main_line": False},
        ],
    )
    name = "odds_prop_line: one main line per player, book, market and snapshot"

    assert results(spark)[name] == 2  # A has two, C has none


def test_line_saved_after_tip_off_is_caught(spark, empty_tables):
    line = {
        "event_id": "e",
        "book_key": "b",
        "market_key": "h2h",
        "price": -110,
        "commence_time_utc": datetime(2026, 12, 21, 0, 10),
    }
    insert(
        spark,
        odds_lines.GAME_LINE_TABLE,
        [
            {**line, "outcome_name": "Home", "snapshot_ts": datetime(2026, 12, 20, 19, 56)},
            {**line, "outcome_name": "Away", "snapshot_ts": datetime(2026, 12, 21, 0, 30)},
        ],
    )

    assert results(spark)["odds_game_line: a line is saved before its game tips off"] == 1


def test_custom_check_reports_its_count(spark):
    always_three = Check("three", (), "SELECT 3")

    assert run_checks(spark, [always_three]) == [("three", 3)]
