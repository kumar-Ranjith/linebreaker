"""Tests for matching The Odds API events and player names to balldontlie ids."""

from datetime import date, datetime

import pytest

pytest.importorskip("pyspark")

from transform.spark.odds_names import map_events, map_players, odds_events  # noqa: E402

pytestmark = pytest.mark.spark

LOADED_AT = datetime(2026, 12, 21, 11, 0)
BOS, NYK, LAL = "Boston Celtics", "New York Knicks", "Los Angeles Lakers"


def frame(spark, rows, schema):
    return spark.createDataFrame(rows, schema)


def teams(spark):
    rows = [(2, BOS), (20, NYK), (14, LAL), (13, "LA Clippers")]
    return frame(spark, rows, "team_id long, full_name string")


def games(spark, rows):
    schema = "game_id long, home_team_id long, visitor_team_id long, game_date date"
    return frame(spark, rows, schema)


def events(spark, rows):
    """rows: (event_id, home_team, away_team, commence time as UTC text)."""
    schema = "event_id string, home_team string, away_team string, commence string"
    raw = frame(spark, rows, schema)
    return raw.selectExpr(
        "event_id", "home_team", "away_team", "to_timestamp(commence) AS commence_time_utc"
    )


def event_map(spark, event_rows, game_rows):
    mapped = map_events(events(spark, event_rows), teams(spark), games(spark, game_rows), LOADED_AT)
    return {row["event_id"]: row for row in mapped.collect()}


def props(spark, rows):
    return frame(spark, rows, "event_id string, player_name string")


def event_ids(spark, rows):
    return frame(spark, rows, "event_id string, home_team_id long, away_team_id long")


def player_games(spark, rows):
    """rows: (player_id, first name, last name, team_id)."""
    schema = "player_id long, player_first_name string, player_last_name string, team_id long"
    return frame(spark, rows, schema)


def player_map(spark, prop_rows, player_rows, event_rows=(("evt1", 2, 20),)):
    mapped = map_players(
        props(spark, prop_rows),
        event_ids(spark, list(event_rows)),
        player_games(spark, player_rows),
        LOADED_AT,
    )
    return {(row["event_id"], row["player_name"]): row for row in mapped.collect()}


# --- Events ----------------------------------------------------------------------


def test_event_is_matched_to_its_game_by_teams_and_date(spark):
    rows = event_map(
        spark,
        [("evt1", BOS, NYK, "2026-12-21 00:10:00")],  # 7:10pm Eastern on Dec 20
        [(900, 2, 20, date(2026, 12, 20))],
    )

    row = rows["evt1"]
    assert (row["game_id"], row["home_team_id"], row["away_team_id"]) == (900, 2, 20)
    assert row["game_date"] == date(2026, 12, 20)


def test_late_tip_uses_the_eastern_date_not_the_utc_date(spark):
    # 10:30pm Eastern on Dec 20 is 03:30 UTC on Dec 21.
    rows = event_map(
        spark,
        [("evt1", LAL, BOS, "2026-12-21 03:30:00")],
        [(901, 14, 2, date(2026, 12, 20)), (902, 14, 2, date(2026, 12, 21))],
    )

    assert rows["evt1"]["game_id"] == 901


def test_home_and_away_must_be_the_right_way_round(spark):
    rows = event_map(
        spark,
        [("evt1", BOS, NYK, "2026-12-21 00:10:00")],
        [(900, 20, 2, date(2026, 12, 20))],  # same teams, Knicks at home
    )

    assert rows["evt1"]["game_id"] is None


def test_same_teams_on_another_date_is_another_game(spark):
    rows = event_map(
        spark,
        [("evt1", BOS, NYK, "2026-12-21 00:10:00"), ("evt2", BOS, NYK, "2026-12-23 00:10:00")],
        [(900, 2, 20, date(2026, 12, 20)), (950, 2, 20, date(2026, 12, 22))],
    )

    assert (rows["evt1"]["game_id"], rows["evt2"]["game_id"]) == (900, 950)


def test_event_whose_game_is_not_loaded_yet_keeps_its_team_ids(spark):
    rows = event_map(spark, [("evt1", BOS, NYK, "2026-12-21 00:10:00")], [])

    row = rows["evt1"]
    assert row["game_id"] is None
    assert (row["home_team_id"], row["away_team_id"]) == (2, 20)


def test_a_team_the_two_sources_spell_differently_is_matched_home_and_away(spark):
    mapped = event_map(
        spark,
        [
            ("evt1", "Los Angeles Clippers", BOS, "2026-12-22 03:40:00"),
            ("evt2", NYK, "Los Angeles Clippers", "2026-12-23 00:40:00"),
        ],
        [(77, 13, 2, date(2026, 12, 21)), (78, 20, 13, date(2026, 12, 22))],
    )

    assert (mapped["evt1"]["home_team_id"], mapped["evt1"]["game_id"]) == (13, 77)
    assert (mapped["evt2"]["away_team_id"], mapped["evt2"]["game_id"]) == (13, 78)
    # The event keeps the sportsbook's own spelling.
    assert mapped["evt1"]["home_team"] == "Los Angeles Clippers"


def test_team_name_with_no_match_gives_no_ids_and_no_game(spark):
    rows = event_map(
        spark,
        [("evt1", "Seattle SuperSonics", NYK, "2026-12-21 00:10:00")],
        [(900, 2, 20, date(2026, 12, 20))],
    )

    row = rows["evt1"]
    assert (row["home_team_id"], row["away_team_id"], row["game_id"]) == (None, 20, None)


def test_event_with_no_tip_time_is_kept_without_a_game(spark):
    rows = event_map(spark, [("evt1", BOS, NYK, None)], [(900, 2, 20, date(2026, 12, 20))])

    assert rows["evt1"]["game_id"] is None
    assert rows["evt1"]["game_date"] is None


def test_two_games_for_one_event_pick_the_lower_id_every_time(spark):
    rows = event_map(
        spark,
        [("evt1", BOS, NYK, "2026-12-21 00:10:00")],
        [(905, 2, 20, date(2026, 12, 20)), (900, 2, 20, date(2026, 12, 20))],
    )

    assert rows["evt1"]["game_id"] == 900


def test_event_seen_in_both_lines_tables_is_one_row(spark):
    one = events(spark, [("evt1", BOS, NYK, "2026-12-21 00:10:00")])
    other = events(
        spark,
        [("evt1", BOS, NYK, "2026-12-21 00:10:00"), ("evt2", LAL, BOS, "2026-12-21 03:30:00")],
    )

    assert sorted(row["event_id"] for row in odds_events(one, other).collect()) == ["evt1", "evt2"]


# --- Players -----------------------------------------------------------------------


def test_exact_name_is_matched(spark):
    rows = player_map(spark, [("evt1", "Jayson Tatum")], [(101, "Jayson", "Tatum", 2)])

    row = rows[("evt1", "Jayson Tatum")]
    assert (row["player_id"], row["match_method"], row["candidates"]) == (101, "name", 1)
    assert row["played_for_a_team_in_event"] is True


@pytest.mark.parametrize(
    ("book_name", "first", "last"),
    [
        ("R.J. Barrett", "RJ", "Barrett"),
        ("Jaren Jackson Jr", "Jaren", "Jackson Jr."),
        ("Luka Doncic", "Luka", "Dončić"),
        ("Shai Gilgeous Alexander", "Shai", "Gilgeous-Alexander"),
    ],
)
def test_spelling_differences_still_match(spark, book_name, first, last):
    rows = player_map(spark, [("evt1", book_name)], [(101, first, last, 2)])

    assert rows[("evt1", book_name)]["player_id"] == 101
    assert rows[("evt1", book_name)]["match_method"] == "name"


def test_nickname_is_matched_through_the_alias_list(spark):
    rows = player_map(spark, [("evt1", "Herb Jones")], [(101, "Herbert", "Jones", 2)])

    row = rows[("evt1", "Herb Jones")]
    assert (row["player_id"], row["match_method"]) == (101, "alias")


def test_unknown_name_is_left_empty_not_guessed(spark):
    rows = player_map(spark, [("evt1", "Nobody Known")], [(101, "Jayson", "Tatum", 2)])

    row = rows[("evt1", "Nobody Known")]
    assert (row["player_id"], row["match_method"], row["candidates"]) == (None, "unmatched", 0)
    assert row["played_for_a_team_in_event"] is None


def test_two_players_with_one_name_are_told_apart_by_team(spark):
    same_name = [(101, "Jalen", "Johnson", 2), (202, "Jalen", "Johnson", 14)]
    rows = player_map(spark, [("evt1", "Jalen Johnson")], same_name)  # event is teams 2 and 20

    row = rows[("evt1", "Jalen Johnson")]
    assert (row["player_id"], row["match_method"], row["candidates"]) == (101, "name_and_team", 2)


def test_two_players_with_one_name_both_in_the_game_is_ambiguous(spark):
    same_name = [(101, "Jalen", "Johnson", 2), (202, "Jalen", "Johnson", 20)]
    rows = player_map(spark, [("evt1", "Jalen Johnson")], same_name)

    row = rows[("evt1", "Jalen Johnson")]
    assert (row["player_id"], row["match_method"]) == (None, "ambiguous")


def test_two_players_with_one_name_neither_in_the_game_is_ambiguous(spark):
    same_name = [(101, "Jalen", "Johnson", 14), (202, "Jalen", "Johnson", 5)]
    rows = player_map(spark, [("evt1", "Jalen Johnson")], same_name)

    assert rows[("evt1", "Jalen Johnson")]["player_id"] is None


def test_single_match_not_yet_seen_on_either_team_is_kept_and_flagged(spark):
    # A player traded yesterday has a line before his first game for the new
    # team. The name still matches; the flag says his team is unconfirmed.
    rows = player_map(spark, [("evt1", "Jayson Tatum")], [(101, "Jayson", "Tatum", 14)])

    row = rows[("evt1", "Jayson Tatum")]
    assert (row["player_id"], row["played_for_a_team_in_event"]) == (101, False)


def test_player_with_rows_for_two_teams_is_still_one_candidate(spark):
    traded = [(101, "Jayson", "Tatum", 14), (101, "Jayson", "Tatum", 2)]
    rows = player_map(spark, [("evt1", "Jayson Tatum")], traded)

    row = rows[("evt1", "Jayson Tatum")]
    assert (row["player_id"], row["candidates"], row["played_for_a_team_in_event"]) == (
        101,
        1,
        True,
    )


def test_same_name_in_two_events_is_matched_per_event(spark):
    same_name = [(101, "Jalen", "Johnson", 2), (202, "Jalen", "Johnson", 14)]
    rows = player_map(
        spark,
        [("evt1", "Jalen Johnson"), ("evt2", "Jalen Johnson")],
        same_name,
        event_rows=[("evt1", 2, 20), ("evt2", 14, 5)],
    )

    assert rows[("evt1", "Jalen Johnson")]["player_id"] == 101
    assert rows[("evt2", "Jalen Johnson")]["player_id"] == 202


def test_event_with_unknown_teams_still_matches_a_unique_name(spark):
    rows = player_map(
        spark,
        [("evt1", "Jayson Tatum")],
        [(101, "Jayson", "Tatum", 2)],
        event_rows=[("evt1", None, None)],
    )

    row = rows[("evt1", "Jayson Tatum")]
    assert (row["player_id"], row["played_for_a_team_in_event"]) == (101, False)


def test_one_row_per_event_and_name_however_many_lines(spark):
    lines = [("evt1", "Jayson Tatum")] * 5 + [("evt1", "Jalen Brunson")]
    known = [(101, "Jayson", "Tatum", 2), (102, "Jalen", "Brunson", 20)]

    assert len(player_map(spark, lines, known)) == 2
