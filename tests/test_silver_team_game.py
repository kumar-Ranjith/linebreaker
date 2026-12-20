"""Tests for the Silver team_game table, built from made-up player rows that
go through the real player_game transform first."""

from datetime import datetime

import pytest

pytest.importorskip("pyspark")

from tests.silver_builders import GAME, columns_of, parse, stat_row  # noqa: E402
from transform.spark import player_game  # noqa: E402
from transform.spark.team_game import TABLE, run, transform  # noqa: E402

pytestmark = pytest.mark.spark

LOADED_AT = datetime(2026, 12, 20, 11, 0)
HOME, AWAY = 4, 21  # the two team ids in the shared made-up game


def line(stat_id, player_id, team_id, pts, **stats):
    """A player row with every counting stat at zero unless given."""
    zeros = dict.fromkeys(
        ["fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb"]
        + ["ast", "stl", "blk", "turnover", "pf"],
        0,
    )
    return stat_row(stat_id, player_id, team_id, pts=pts, **{**zeros, **stats})


def team_rows(spark, rows):
    """Player rows -> player_game transform -> team_game transform."""
    players = player_game.transform(parse(spark, player_game.RAW_SCHEMA, {"data": rows}), LOADED_AT)
    return {(r["team_id"], r["game_id"]): r for r in transform(players, LOADED_AT).collect()}


SIMPLE_GAME = [
    line(1, 101, HOME, 30, fga=20, fta=10, oreb=2, turnover=3, minutes="36:00"),
    line(2, 102, HOME, 70, fga=60, fta=10, oreb=8, turnover=7, minutes="204:00"),
    line(3, 103, HOME, 0, minutes="0"),  # did not play
    line(4, 201, AWAY, 95, fga=85, fta=25, oreb=11, turnover=15, minutes="240:00"),
]


def test_one_row_per_team_per_game_with_summed_stats(spark):
    rows = team_rows(spark, SIMPLE_GAME)

    assert set(rows) == {(HOME, 900), (AWAY, 900)}
    home = rows[(HOME, 900)]
    assert (home["pts"], home["fga"], home["fta"], home["oreb"], home["tov"]) == (
        100,
        80,
        20,
        10,
        10,
    )
    assert (home["players_listed"], home["players_used"], home["minutes"]) == (3, 2, 240.0)
    assert (home["is_home"], home["opponent_team_id"]) == (True, AWAY)


def test_possessions_follow_the_formula(spark):
    rows = team_rows(spark, SIMPLE_GAME)

    # 80 + 0.44 * 20 - 10 + 10 = 88.8, and 85 + 0.44 * 25 - 11 + 15 = 100.0
    assert rows[(HOME, 900)]["possessions_est"] == pytest.approx(88.8)
    assert rows[(AWAY, 900)]["possessions_est"] == pytest.approx(100.0)


def test_each_team_carries_its_opponents_numbers(spark):
    rows = team_rows(spark, SIMPLE_GAME)
    home, away = rows[(HOME, 900)], rows[(AWAY, 900)]

    assert (home["opponent_pts"], away["opponent_pts"]) == (95, 100)
    assert home["opponent_possessions_est"] == away["possessions_est"]
    assert home["game_possessions_est"] == away["game_possessions_est"] == pytest.approx(94.4)


def test_ratings_are_points_per_100_game_possessions(spark):
    rows = team_rows(spark, SIMPLE_GAME)
    home, away = rows[(HOME, 900)], rows[(AWAY, 900)]

    assert home["off_rating"] == pytest.approx(100 / 94.4 * 100, abs=0.01)
    assert home["def_rating"] == pytest.approx(95 / 94.4 * 100, abs=0.01)
    assert (away["off_rating"], away["def_rating"]) == (home["def_rating"], home["off_rating"])


def test_winner_and_loser(spark):
    rows = team_rows(spark, SIMPLE_GAME)

    assert (rows[(HOME, 900)]["won"], rows[(AWAY, 900)]["won"]) == (True, False)


def test_level_score_means_bad_data_so_no_winner(spark):
    rows = team_rows(spark, [line(1, 101, HOME, 90, fga=80), line(2, 201, AWAY, 90, fga=80)])

    assert rows[(HOME, 900)]["won"] is None
    assert rows[(AWAY, 900)]["won"] is None


def test_team_whose_opponent_has_no_rows_keeps_its_own_totals(spark):
    rows = team_rows(spark, [line(1, 101, HOME, 100, fga=80)])

    home = rows[(HOME, 900)]
    assert (home["pts"], home["possessions_est"]) == (100, 80.0)
    assert home["opponent_pts"] is None
    assert home["game_possessions_est"] is None
    assert (home["off_rating"], home["def_rating"], home["won"]) == (None, None, None)


def test_player_rows_with_no_known_side_are_left_out(spark):
    rows = team_rows(
        spark,
        [
            line(1, 101, HOME, 100, fga=80),
            line(2, 102, 99, 50, fga=40),  # team on neither side
            stat_row(3, 103, team=None),  # no team
            line(4, 201, AWAY, 90, fga=80),
        ],
    )

    assert set(rows) == {(HOME, 900), (AWAY, 900)}
    assert rows[(HOME, 900)]["pts"] == 100


def test_missing_stat_is_skipped_but_all_missing_stays_null(spark):
    rows = team_rows(
        spark,
        [
            line(1, 101, HOME, 20, fga=10),
            line(2, 102, HOME, None, fga=None),  # this player's numbers are unknown
            line(3, 201, AWAY, None, fga=None),  # the whole team's are unknown
        ],
    )

    assert (rows[(HOME, 900)]["pts"], rows[(HOME, 900)]["fga"]) == (20, 10)
    away = rows[(AWAY, 900)]
    assert (away["pts"], away["possessions_est"], away["off_rating"]) == (None, None, None)


def test_zero_possessions_gives_null_ratings_not_an_error(spark):
    rows = team_rows(spark, [line(1, 101, HOME, 0), line(2, 201, AWAY, 0)])

    home = rows[(HOME, 900)]
    assert home["game_possessions_est"] == 0.0
    assert (home["off_rating"], home["def_rating"]) == (None, None)


def test_two_games_stay_separate(spark):
    other = {**GAME, "id": 901, "date": "2026-12-19", "home_team_id": AWAY, "visitor_team_id": HOME}
    rows = team_rows(
        spark,
        SIMPLE_GAME
        + [line(5, 101, HOME, 80, fga=70, game=other), line(6, 201, AWAY, 99, fga=75, game=other)],
    )

    assert len(rows) == 4
    assert (rows[(HOME, 901)]["is_home"], rows[(HOME, 901)]["pts"]) == (False, 80)
    assert rows[(HOME, 901)]["opponent_pts"] == 99
    assert rows[(HOME, 900)]["opponent_pts"] == 95


def test_table_columns_match_the_transform_and_rerun_adds_no_rows(spark):
    spark.sql(f"DROP TABLE IF EXISTS {TABLE}")
    spark.sql(f"DROP TABLE IF EXISTS {player_game.TABLE}")
    players = player_game.transform(
        parse(spark, player_game.RAW_SCHEMA, {"data": SIMPLE_GAME}), LOADED_AT
    )
    player_game.upsert(spark, players)

    assert run(spark) == run(spark) == 2
    table = spark.table(TABLE)
    assert columns_of(table) == columns_of(transform(players, LOADED_AT))
    assert table.count() == table.select("team_id", "game_id").distinct().count()
    nullable = {field.name: field.nullable for field in table.schema.fields}
    assert (nullable["team_id"], nullable["game_id"]) == (False, False)
