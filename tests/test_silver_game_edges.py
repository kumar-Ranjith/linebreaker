"""Edge cases for the Silver game and team tables.

Each test changes one thing in an otherwise normal game and checks what lands
in the tables. Odd input must not stop the load, add a duplicate row, or turn
into a value that looks real but is wrong.
"""

from datetime import date, datetime

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import functions as F  # noqa: E402

from tests.silver_builders import (  # noqa: E402
    BOS,
    LAL,
    NYK,
    columns_of,
    date_folder,
    game_row,
    parse,
    team,
    write_gz,
)
from transform.spark.game import (  # noqa: E402
    GAME_TABLE,
    RAW_SCHEMA,
    TEAM_TABLE,
    run,
    transform_games,
    transform_teams,
)

pytestmark = pytest.mark.spark

LOADED_AT = datetime(2026, 12, 20, 11, 0)

EXPECTED_GAME_COLUMNS = [
    ("game_id", "bigint"),
    ("game_date", "date"),
    ("tip_time_utc", "timestamp"),
    ("season", "int"),
    ("status", "string"),
    ("is_final", "boolean"),
    ("is_postseason", "boolean"),
    ("is_postponed", "boolean"),
    ("periods", "int"),
    ("went_to_overtime", "boolean"),
    ("home_team_id", "bigint"),
    ("visitor_team_id", "bigint"),
    ("home_score", "int"),
    ("visitor_score", "int"),
    ("loaded_at", "timestamp"),
]
EXPECTED_TEAM_COLUMNS = [
    ("team_id", "bigint"),
    ("abbreviation", "string"),
    ("city", "string"),
    ("name", "string"),
    ("full_name", "string"),
    ("conference", "string"),
    ("division", "string"),
    ("loaded_at", "timestamp"),
]


def exploded(spark, games):
    """The made-up games as the job sees them after reading a file."""
    parsed = parse(spark, RAW_SCHEMA, {"data": games})
    return parsed.select(F.explode("data").alias("g")).select("g.*")


def shape_games(spark, games):
    """Run the game transform. Returns {game_id: row}, with the tip time also
    as UTC text, because a collected timestamp shifts to the local timezone."""
    frame = transform_games(exploded(spark, games), LOADED_AT).withColumn(
        "tip_text", F.date_format("tip_time_utc", "yyyy-MM-dd HH:mm:ss")
    )
    return {row["game_id"]: row for row in frame.collect()}


def shape_teams(spark, games):
    frame = transform_teams(exploded(spark, games), LOADED_AT)
    return {row["team_id"]: row for row in frame.collect()}


@pytest.fixture
def raw_root(tmp_path, spark):
    spark.sql(f"DROP TABLE IF EXISTS {GAME_TABLE}")
    spark.sql(f"DROP TABLE IF EXISTS {TEAM_TABLE}")
    return tmp_path


def write_games(raw_root, day, games):
    folder = date_folder(raw_root, day)
    write_gz(folder / "games.json.gz", {"data": games})
    return folder


def games_in_table(spark):
    return {row["game_id"]: row for row in spark.table(GAME_TABLE).collect()}


def teams_in_table(spark):
    return {row["team_id"]: row for row in spark.table(TEAM_TABLE).collect()}


# --- Tip time --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sent", "expected_utc"),
    [
        ("2026-12-19T00:30:00.000Z", "2026-12-19 00:30:00"),  # what the source sends
        ("2026-12-19T00:30:00Z", "2026-12-19 00:30:00"),  # no milliseconds
        ("2026-12-18T19:30:00.000-05:00", "2026-12-19 00:30:00"),  # Eastern offset
        ("2026-12-19 00:30:00", "2026-12-19 00:30:00"),  # space, no zone: read as UTC
        ("2026-12-19", "2026-12-19 00:00:00"),  # a date with no time
        ("", None),
        ("TBD", None),
        (None, None),
    ],
)
def test_tip_time_is_read_as_utc_or_null(spark, sent, expected_utc):
    games = shape_games(spark, [game_row(1, datetime=sent)])

    assert games[1]["tip_text"] == expected_utc


def test_late_game_keeps_its_local_date(spark):
    # A 10pm Eastern tip on Dec 18 is already Dec 19 in UTC. The game date
    # stays Dec 18; only the tip time moves to the next day.
    games = shape_games(spark, [game_row(1, date="2026-12-18", datetime="2026-12-19T03:00:00Z")])

    assert games[1]["game_date"] == date(2026, 12, 18)
    assert games[1]["tip_text"] == "2026-12-19 03:00:00"


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("2026-12-18", date(2026, 12, 18)),
        ("2026-12-18T00:00:00.000Z", date(2026, 12, 18)),
        ("2028-02-29", date(2028, 2, 29)),
        ("2026-02-30", None),
        ("soon", None),
        ("", None),
        (None, None),
    ],
)
def test_game_date_is_read_or_null_never_an_error(spark, sent, expected):
    games = shape_games(spark, [game_row(1, date=sent)])

    assert games[1]["game_date"] == expected


# --- Status ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "is_final"),
    [
        ("Final", True),
        ("2026-12-20T20:00:00Z", False),  # a game not yet started carries its tip time
        ("1st Qtr", False),
        ("Halftime", False),
        ("", False),
        (None, False),
    ],
)
def test_only_a_final_status_is_final(spark, status, is_final):
    games = shape_games(spark, [game_row(1, status=status)])

    assert games[1]["is_final"] is is_final
    assert games[1]["status"] == status  # the original text is kept


@pytest.mark.parametrize(
    ("period", "overtime"),
    [(4, False), (5, True), (7, True), (2, False), (0, False), (None, None)],
)
def test_overtime_comes_from_the_period_count(spark, period, overtime):
    games = shape_games(spark, [game_row(1, period=period)])

    assert games[1]["periods"] == period
    assert games[1]["went_to_overtime"] is overtime


@pytest.mark.parametrize(("sent", "expected"), [(True, True), (False, False), (None, False)])
def test_postponed_is_never_null(spark, sent, expected):
    games = shape_games(spark, [game_row(1, postponed=sent)])

    assert games[1]["is_postponed"] is expected


def test_postponed_game_without_scores_or_tip_time_still_loads(spark):
    postponed = game_row(
        1,
        status="Postponed",
        postponed=True,
        period=0,
        datetime=None,
        home_team_score=None,
        visitor_team_score=None,
    )
    row = shape_games(spark, [postponed])[1]

    assert (row["is_postponed"], row["is_final"]) == (True, False)
    assert (row["home_score"], row["visitor_score"], row["tip_text"]) == (None, None, None)


# --- Scores and types --------------------------------------------------------------


def test_missing_score_stays_null_and_zero_stays_zero(spark):
    games = shape_games(spark, [game_row(1, home_team_score=None, visitor_team_score=0)])

    assert games[1]["home_score"] is None
    assert games[1]["visitor_score"] == 0


@pytest.mark.parametrize("field", ["home_team_score", "visitor_team_score", "period", "season"])
@pytest.mark.parametrize("bad_value", [4.0, "110", True])
def test_number_of_the_wrong_type_becomes_null_and_keeps_the_game(spark, field, bad_value):
    games = shape_games(spark, [game_row(1, **{field: bad_value}), game_row(2)])

    column = {
        "home_team_score": "home_score",
        "visitor_team_score": "visitor_score",
        "period": "periods",
        "season": "season",
    }[field]
    assert games[1][column] is None
    assert games[1]["home_team_id"] == 2
    assert games[2][column] is not None


def test_fields_the_table_does_not_use_are_ignored(spark):
    games = shape_games(spark, [game_row(1, home_q1=31, ist_stage="Group", new_field=[1, 2])])

    assert games[1]["home_score"] == 110


def test_game_with_only_an_id_still_loads(spark):
    row = shape_games(spark, [{"id": 1}])[1]

    assert row["game_date"] is None
    assert row["tip_text"] is None
    assert (row["is_final"], row["is_postponed"]) == (False, False)
    assert (row["home_team_id"], row["visitor_team_id"]) == (None, None)


# --- Keys and duplicates -------------------------------------------------------------


def test_games_without_an_id_are_dropped(spark):
    games = shape_games(spark, [game_row(1), game_row(None), game_row("7")])

    assert set(games) == {1}


@pytest.mark.parametrize("final_first", [True, False])
def test_finished_copy_of_a_game_wins_whatever_the_order(spark, final_first):
    live = game_row(1, status="3rd Qtr", period=3, home_team_score=70)
    final = game_row(1, home_team_score=110)
    games = shape_games(spark, [final, live] if final_first else [live, final])

    assert len(games) == 1
    assert (games[1]["status"], games[1]["home_score"]) == ("Final", 110)


def test_finished_copy_wins_over_a_copy_with_no_status(spark):
    games = shape_games(spark, [game_row(1, status=None, home_team_score=70), game_row(1)])

    assert (games[1]["status"], games[1]["home_score"]) == ("Final", 110)


def test_same_game_under_two_date_folders_is_one_row(spark, raw_root):
    write_games(raw_root, "2026-12-18", [game_row(1, status="Halftime", home_team_score=55)])
    write_games(raw_root, "2026-12-19", [game_row(1)])

    assert run(spark, raw_root)[0] == 1
    assert games_in_table(spark)[1]["is_final"] is True


# --- Upcoming games from the schedule pull ----------------------------------------

UPCOMING = {
    "status": "2026-12-22T00:10:00Z",
    "period": 0,
    "home_team_score": 0,
    "visitor_team_score": 0,
    "datetime": "2026-12-22T00:10:00.000Z",
}


def write_schedule(raw_root, pull_day, stamp, games):
    path = raw_root / "schedule" / f"date={pull_day}" / f"games_{stamp}Z_p001.json.gz"
    write_gz(path, {"data": games})
    return path


def test_an_upcoming_game_loads_as_not_final(spark, raw_root):
    write_schedule(raw_root, "2026-12-21", "102301", [game_row(7, **UPCOMING)])

    assert run(spark, raw_root)[0] == 1
    game = games_in_table(spark)[7]
    assert (game["is_final"], game["periods"], game["went_to_overtime"]) == (False, 0, False)
    assert game["home_team_id"] is not None
    assert game["tip_time_utc"] is not None


def test_the_latest_schedule_pull_wins_for_a_game_not_yet_played(spark, raw_root):
    early = game_row(7, **{**UPCOMING, "datetime": "2026-12-22T00:10:00.000Z"})
    moved = game_row(7, **{**UPCOMING, "datetime": "2026-12-22T01:40:00.000Z"})
    # Written in an order that differs from the pull order.
    write_schedule(raw_root, "2026-12-21", "153000", [moved])
    write_schedule(raw_root, "2026-12-21", "102301", [early])
    write_schedule(raw_root, "2026-12-20", "235959", [early])

    run(spark, raw_root)
    tip = spark.table(GAME_TABLE).select(F.date_format("tip_time_utc", "HH:mm")).first()[0]
    assert tip == "01:40"


def test_the_finished_game_wins_over_its_schedule_copy_in_one_load(spark, raw_root):
    write_schedule(raw_root, "2026-12-23", "102301", [game_row(7, **UPCOMING)])
    write_games(raw_root, "2026-12-21", [game_row(7)])

    assert run(spark, raw_root)[0] == 1
    assert games_in_table(spark)[7]["is_final"] is True


def test_a_later_load_of_only_the_schedule_does_not_undo_a_finished_game(spark, raw_root):
    write_games(raw_root, "2026-12-01", [game_row(7)])
    run(spark, raw_root)
    write_schedule(raw_root, "2026-12-21", "102301", [game_row(7, **UPCOMING)])

    # The stats date is older than the cut-off, so only the schedule is read.
    run(spark, raw_root, since=date(2026, 12, 20))
    game = games_in_table(spark)[7]
    assert (game["is_final"], game["home_score"]) == (True, 110)


def test_an_upcoming_game_is_updated_when_it_finishes(spark, raw_root):
    write_schedule(raw_root, "2026-12-21", "102301", [game_row(7, **UPCOMING)])
    run(spark, raw_root)
    write_games(raw_root, "2026-12-21", [game_row(7)])

    assert run(spark, raw_root)[0] == 1
    game = games_in_table(spark)[7]
    assert (game["is_final"], game["home_score"]) == (True, 110)


def test_schedule_files_older_than_the_cut_off_are_not_read(spark, raw_root):
    write_schedule(raw_root, "2026-12-10", "102301", [game_row(7, **UPCOMING)])
    write_schedule(raw_root, "2026-12-21", "102301", [game_row(8, **UPCOMING)])

    run(spark, raw_root, since=date(2026, 12, 20))
    assert set(games_in_table(spark)) == {8}


def test_a_schedule_folder_with_an_unreadable_date_is_skipped(spark, raw_root):
    write_schedule(raw_root, "not-a-date", "102301", [game_row(7, **UPCOMING)])
    write_schedule(raw_root, "2026-12-21", "102301", [game_row(8, **UPCOMING)])

    run(spark, raw_root)
    assert set(games_in_table(spark)) == {8}


def test_teams_are_loaded_from_schedule_files_alone(spark, raw_root):
    write_schedule(raw_root, "2026-12-21", "102301", [game_row(7, **UPCOMING)])

    assert run(spark, raw_root) == (1, 2)


def test_game_missing_one_side_keeps_the_other(spark):
    games = shape_games(spark, [game_row(1, home_team=None)])
    teams = shape_teams(spark, [game_row(1, home_team=None)])

    assert (games[1]["home_team_id"], games[1]["visitor_team_id"]) == (None, 20)
    assert set(teams) == {20}


# --- Teams -----------------------------------------------------------------------------


def test_team_seen_as_home_and_visitor_is_one_row(spark):
    teams = shape_teams(
        spark, [game_row(1, BOS, NYK), game_row(2, NYK, BOS), game_row(3, LAL, BOS)]
    )

    assert set(teams) == {2, 14, 20}


def test_team_details_come_from_its_most_recent_game(spark):
    # The same team id with a new name in a later game (a rebrand or a move).
    old = team(2, "BOS", city="Boston")
    new = team(2, "BOS", city="Las Vegas")
    teams = shape_teams(spark, [game_row(5, new, NYK), game_row(3, old, NYK)])

    assert teams[2]["city"] == "Las Vegas"


def test_teams_without_an_id_are_skipped(spark):
    teams = shape_teams(spark, [game_row(1, team(None, "???"), NYK)])

    assert set(teams) == {20}


def test_team_with_missing_details_still_loads(spark):
    teams = shape_teams(spark, [game_row(1, {"id": 2}, NYK)])

    assert teams[2]["abbreviation"] is None
    assert teams[2]["conference"] is None


def test_team_names_are_saved_exactly_as_sent(spark):
    odd = team(2, "MTL", city="Montréal", name="76ers", full_name="Montréal 76ers")
    teams = shape_teams(spark, [game_row(1, odd, NYK)])

    assert (teams[2]["city"], teams[2]["name"]) == ("Montréal", "76ers")


def test_every_team_id_in_the_game_table_is_in_the_team_table(spark, raw_root):
    write_games(raw_root, "2026-12-18", [game_row(1, BOS, NYK), game_row(2, LAL, BOS)])
    run(spark, raw_root)

    missing = spark.sql(
        f"""
        SELECT team_id FROM (
            SELECT home_team_id AS team_id FROM {GAME_TABLE}
            UNION SELECT visitor_team_id FROM {GAME_TABLE}
        ) EXCEPT SELECT team_id FROM {TEAM_TABLE}
        """
    ).collect()
    assert missing == []


# --- Empty and broken responses ---------------------------------------------------------


@pytest.mark.parametrize("body", [{"data": []}, {"data": None}, {"error": "Unauthorized"}, {}])
def test_response_without_games_gives_no_rows(spark, body):
    parsed = parse(spark, RAW_SCHEMA, body)
    games = parsed.select(F.explode("data").alias("g")).select("g.*")

    assert transform_games(games, LOADED_AT).count() == 0
    assert transform_teams(games, LOADED_AT).count() == 0


def test_date_with_an_empty_games_file_loads_nothing(spark, raw_root):
    write_games(raw_root, "2026-12-18", [])

    assert run(spark, raw_root) == (0, 0)


def test_games_file_that_is_not_json_is_skipped_and_the_rest_load(spark, raw_root):
    write_games(raw_root, "2026-12-18", [game_row(1)])
    folder = date_folder(raw_root, "2026-12-19")
    write_gz(folder / "games.json.gz", "{not json")

    assert run(spark, raw_root) == (1, 2)


# --- Loading into the tables -----------------------------------------------------------------


def test_tables_have_exactly_the_expected_columns_and_types(spark, raw_root):
    run(spark, raw_root)

    assert columns_of(spark.table(GAME_TABLE)) == EXPECTED_GAME_COLUMNS
    assert columns_of(spark.table(TEAM_TABLE)) == EXPECTED_TEAM_COLUMNS


def test_transform_output_matches_the_table_columns(spark):
    games = exploded(spark, [game_row(1)])

    assert columns_of(transform_games(games, LOADED_AT)) == EXPECTED_GAME_COLUMNS
    assert columns_of(transform_teams(games, LOADED_AT)) == EXPECTED_TEAM_COLUMNS


def test_key_columns_cannot_be_null_in_the_tables(spark, raw_root):
    run(spark, raw_root)
    game_fields = {field.name: field.nullable for field in spark.table(GAME_TABLE).schema.fields}
    team_fields = {field.name: field.nullable for field in spark.table(TEAM_TABLE).schema.fields}

    assert game_fields["game_id"] is False
    assert team_fields["team_id"] is False


def test_no_raw_folders_gives_empty_tables_not_an_error(spark, raw_root):
    assert run(spark, raw_root) == (0, 0)


def test_bad_games_do_not_stop_good_games_from_loading(spark, raw_root):
    write_games(
        raw_root,
        "2026-12-18",
        [
            game_row(1),
            game_row(None),  # no key: dropped
            game_row(3, date="soon", datetime="TBD", status=None, period="four"),
        ],
    )

    assert run(spark, raw_root)[0] == 2
    odd = games_in_table(spark)[3]
    assert (odd["game_date"], odd["tip_time_utc"], odd["is_final"], odd["periods"]) == (
        None,
        None,
        False,
        None,
    )


def test_game_that_finishes_later_is_updated_in_place(spark, raw_root, tmp_path_factory):
    scheduled = game_row(
        1, status="2026-12-19T00:30:00Z", period=0, home_team_score=0, visitor_team_score=0
    )
    write_games(raw_root, "2026-12-18", [scheduled])
    run(spark, raw_root)
    assert games_in_table(spark)[1]["is_final"] is False

    later = tmp_path_factory.mktemp("later")
    write_games(later, "2026-12-18", [game_row(1, period=5)])

    assert run(spark, later)[0] == 1
    row = games_in_table(spark)[1]
    assert (row["is_final"], row["went_to_overtime"], row["home_score"]) == (True, True, 110)


def test_rerun_refreshes_loaded_at_and_changes_nothing_else(spark, raw_root):
    write_games(raw_root, "2026-12-18", [game_row(1)])
    run(spark, raw_root)
    first_game, first_team = games_in_table(spark)[1].asDict(), teams_in_table(spark)[2].asDict()
    run(spark, raw_root)
    second_game, second_team = games_in_table(spark)[1].asDict(), teams_in_table(spark)[2].asDict()

    assert second_game.pop("loaded_at") >= first_game.pop("loaded_at")
    assert second_team.pop("loaded_at") >= first_team.pop("loaded_at")
    assert (second_game, second_team) == (first_game, first_team)


def test_tables_never_hold_two_rows_for_one_key(spark, raw_root):
    write_games(raw_root, "2026-12-18", [game_row(1), game_row(1), game_row(2, LAL, BOS)])
    write_games(raw_root, "2026-12-19", [game_row(2, LAL, BOS), game_row(3, NYK, LAL)])
    run(spark, raw_root)
    run(spark, raw_root)

    games, teams = spark.table(GAME_TABLE), spark.table(TEAM_TABLE)
    assert games.count() == games.select("game_id").distinct().count() == 3
    assert teams.count() == teams.select("team_id").distinct().count() == 3


def test_loading_a_new_date_leaves_older_games_alone(spark, raw_root, tmp_path_factory):
    write_games(raw_root, "2026-12-18", [game_row(1, home_team_score=99)])
    run(spark, raw_root)
    next_day = tmp_path_factory.mktemp("next_day")
    write_games(next_day, "2026-12-19", [game_row(2, LAL, BOS, date="2026-12-19")])

    assert run(spark, next_day) == (2, 3)
    assert games_in_table(spark)[1]["home_score"] == 99
