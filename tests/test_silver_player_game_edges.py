"""Edge cases for the Silver player_game table.

Each test changes one thing in an otherwise normal row and checks what lands
in the table. The aim is that odd input never stops the load, never adds a
duplicate row, and never turns into a value that looks real but is wrong.
"""

import math
from datetime import date, datetime

import pytest

pytest.importorskip("pyspark")

from tests.silver_builders import (  # noqa: E402
    GAME,
    columns_of,
    date_folder,
    parse,
    stat_row,
    write_gz,
)
from transform.spark.player_game import (  # noqa: E402
    RAW_SCHEMA,
    TABLE,
    complete_dates,
    run,
    transform,
)

pytestmark = pytest.mark.spark

LOADED_AT = datetime(2026, 12, 20, 11, 0)

# The columns and types the table must have, in order. Changing the table
# means changing this list on purpose.
EXPECTED_COLUMNS = [
    ("player_id", "bigint"),
    ("game_id", "bigint"),
    ("game_date", "date"),
    ("season", "int"),
    ("is_postseason", "boolean"),
    ("team_id", "bigint"),
    ("opponent_team_id", "bigint"),
    ("is_home", "boolean"),
    ("player_first_name", "string"),
    ("player_last_name", "string"),
    ("position", "string"),
    ("minutes_raw", "string"),
    ("minutes", "double"),
    ("played", "boolean"),
    ("pts", "int"),
    ("reb", "int"),
    ("oreb", "int"),
    ("dreb", "int"),
    ("ast", "int"),
    ("stl", "int"),
    ("blk", "int"),
    ("tov", "int"),
    ("fgm", "int"),
    ("fga", "int"),
    ("fg3m", "int"),
    ("fg3a", "int"),
    ("ftm", "int"),
    ("fta", "int"),
    ("pf", "int"),
    ("plus_minus", "double"),
    ("source_stat_id", "bigint"),
    ("loaded_at", "timestamp"),
]


def shape(spark, rows):
    """Run the transform on made-up rows. Returns {player_id: row}."""
    frame = transform(parse(spark, RAW_SCHEMA, {"data": rows}), LOADED_AT)
    return {row["player_id"]: row for row in frame.collect()}


@pytest.fixture
def raw_root(tmp_path, spark):
    spark.sql(f"DROP TABLE IF EXISTS {TABLE}")
    return tmp_path


def write_page(raw_root, day, rows, page=1):
    folder = date_folder(raw_root, day)
    write_gz(folder / f"stats_p{page:03d}.json.gz", {"data": rows, "meta": {}})
    return folder


def table_rows(spark):
    return {(row["player_id"], row["game_id"]): row for row in spark.table(TABLE).collect()}


# --- Minutes -----------------------------------------------------------------

# (text from the source, minutes expected, played expected)
MINUTES_CASES = [
    ("35:31", 35.52, True),
    ("5:07", 5.12, True),
    ("0:30", 0.5, True),  # half a minute still counts as playing
    ("0:01", 0.02, True),
    ("48:00", 48.0, True),  # a full regulation game
    ("63:00", 63.0, True),  # three overtimes
    ("30", 30.0, True),  # whole minutes, no seconds part
    ("35.5", 35.5, True),  # minutes as a decimal
    (" 12:30 ", 12.5, True),  # stray spaces
    ("12:", 12.0, True),  # seconds part empty
    ("0:00", 0.0, False),
    ("0", 0.0, False),
    ("00", 0.0, False),
    ("", 0.0, False),
    ("  ", 0.0, False),
    (None, 0.0, False),
    ("DNP", 0.0, False),  # words where a number should be
    ("NaN", 0.0, False),  # casts to a real "not a number" value
    ("Infinity", 0.0, False),
    ("-5", 0.0, False),  # negative time is not playing time
    ("-1:30", 0.0, False),
]


@pytest.fixture(scope="module")
def minutes_results(spark):
    rows = [stat_row(i, 1000 + i, minutes=text) for i, (text, _, _) in enumerate(MINUTES_CASES)]
    return shape(spark, rows)


@pytest.mark.parametrize(
    "index", range(len(MINUTES_CASES)), ids=[repr(case[0]) for case in MINUTES_CASES]
)
def test_minutes_text_is_parsed(minutes_results, index):
    text, expected_minutes, expected_played = MINUTES_CASES[index]
    row = minutes_results[1000 + index]

    assert row["minutes_raw"] == text  # the original text is always kept
    assert row["minutes"] == pytest.approx(expected_minutes)
    assert row["played"] is expected_played


def test_minutes_are_never_null_negative_or_not_a_number(minutes_results):
    for row in minutes_results.values():
        assert row["minutes"] is not None
        assert math.isfinite(row["minutes"])
        assert row["minutes"] >= 0
        assert row["played"] is not None


def test_played_follows_minutes_not_the_box_score(spark):
    # Zero minutes with points is odd, but minutes decide "played". Guessing
    # from other stats would hide a source problem.
    rows = shape(spark, [stat_row(1, 101, minutes="0", pts=4)])

    assert rows[101]["played"] is False
    assert rows[101]["pts"] == 4


# --- Keys: which rows are kept -------------------------------------------------


def test_rows_without_a_player_or_game_id_are_dropped(spark):
    no_game_id = {**GAME, "id": None}
    rows = shape(
        spark,
        [
            stat_row(1, 101),  # normal
            stat_row(2, None),  # player id missing
            stat_row(3, 103, player=None),  # no player at all
            stat_row(4, 104, game=None),  # no game at all
            stat_row(5, 105, game=no_game_id),  # game id missing
        ],
    )

    assert set(rows) == {101}


def test_an_id_sent_as_text_is_not_trusted(spark):
    # The schema says ids are numbers. Text in their place reads as missing,
    # so the row has no key and is dropped, not loaded under a guessed id.
    rows = shape(spark, [stat_row(1, "101"), stat_row(2, 102)])

    assert set(rows) == {102}


def test_same_player_in_two_games_is_two_rows(spark):
    other_game = {**GAME, "id": 901, "date": "2026-12-19"}
    frame = transform(
        parse(spark, RAW_SCHEMA, {"data": [stat_row(1, 101), stat_row(2, 101, game=other_game)]}),
        LOADED_AT,
    )

    assert sorted(row["game_id"] for row in frame.collect()) == [900, 901]


# --- Duplicates ------------------------------------------------------------------


def test_three_copies_of_a_row_keep_the_highest_stat_id(spark):
    rows = shape(
        spark,
        [stat_row(5, 101, pts=5), stat_row(9, 101, pts=9), stat_row(7, 101, pts=7)],
    )

    assert len(rows) == 1
    assert (rows[101]["source_stat_id"], rows[101]["pts"]) == (9, 9)


def test_a_copy_without_a_stat_id_loses_to_one_with_an_id(spark):
    rows = shape(spark, [stat_row(None, 101, pts=1), stat_row(3, 101, pts=3)])

    assert rows[101]["pts"] == 3


def test_identical_copies_are_one_row(spark):
    rows = shape(spark, [stat_row(1, 101), stat_row(1, 101)])

    assert len(rows) == 1


def test_duplicate_across_two_pages_of_one_date_is_one_row(spark, raw_root):
    write_page(raw_root, "2026-12-18", [stat_row(1, 101, pts=5)], page=1)
    write_page(raw_root, "2026-12-18", [stat_row(2, 101, pts=6), stat_row(3, 102)], page=2)

    assert run(spark, raw_root) == 2
    assert table_rows(spark)[(101, 900)]["pts"] == 6


def test_same_game_under_two_date_folders_is_one_row(spark, raw_root):
    # A game listed under two dates (a date correction at the source).
    write_page(raw_root, "2026-12-18", [stat_row(1, 101, pts=5)])
    write_page(raw_root, "2026-12-19", [stat_row(8, 101, pts=6)])

    assert run(spark, raw_root) == 1
    assert table_rows(spark)[(101, 900)]["pts"] == 6


# --- Team, home and opponent -----------------------------------------------------


def test_home_and_away_rows_point_at_each_other(spark):
    rows = shape(spark, [stat_row(1, 101, team_id=4), stat_row(2, 102, team_id=21)])

    assert (rows[101]["is_home"], rows[101]["opponent_team_id"]) == (True, 21)
    assert (rows[102]["is_home"], rows[102]["opponent_team_id"]) == (False, 4)


def test_row_without_a_team_has_no_home_flag_and_no_opponent(spark):
    rows = shape(spark, [stat_row(1, 101, team=None)])

    assert rows[101]["team_id"] is None
    assert rows[101]["is_home"] is None
    assert rows[101]["opponent_team_id"] is None


def test_team_on_neither_side_of_the_game_gets_no_guessed_opponent(spark):
    # Team 99 is not the home team (4) or the visitor (21).
    rows = shape(spark, [stat_row(1, 101, team_id=99)])

    assert rows[101]["team_id"] == 99
    assert rows[101]["is_home"] is None
    assert rows[101]["opponent_team_id"] is None


def test_game_without_team_ids_keeps_the_row(spark):
    no_sides = {**GAME, "home_team_id": None, "visitor_team_id": None}
    rows = shape(spark, [stat_row(1, 101, game=no_sides)])

    assert rows[101]["team_id"] == 4
    assert rows[101]["is_home"] is None
    assert rows[101]["opponent_team_id"] is None


def test_traded_player_keeps_the_team_he_played_for(spark):
    # The player object carries his team today (30). The row's own team is
    # the one he played for that night (4), and that is the one saved.
    traded = {"id": 101, "first_name": "A", "last_name": "B", "position": "G", "team_id": 30}
    rows = shape(spark, [stat_row(1, 101, team_id=4, player=traded)])

    assert rows[101]["team_id"] == 4
    assert rows[101]["is_home"] is True


# --- Stat values and types -------------------------------------------------------


def test_missing_stat_stays_null_and_zero_stays_zero(spark):
    rows = shape(spark, [stat_row(1, 101, pts=None, ast=0)])

    assert rows[101]["pts"] is None  # unknown, not zero
    assert rows[101]["ast"] == 0


def test_all_counting_stats_land_in_the_right_columns(spark):
    values = {
        "pts": 31, "reb": 12, "oreb": 3, "dreb": 9, "ast": 8, "stl": 2, "blk": 1,
        "turnover": 4, "fgm": 11, "fga": 20, "fg3m": 3, "fg3a": 8, "ftm": 6, "fta": 7, "pf": 5,
    }  # fmt: skip
    row = shape(spark, [stat_row(1, 101, **values)])[101]

    for name, value in values.items():
        column = "tov" if name == "turnover" else name
        assert row[column] == value, column


@pytest.mark.parametrize("bad_value", [3.0, 3.5, "12", True, 99_999_999_999])
def test_stat_of_the_wrong_type_becomes_null_and_keeps_the_row(spark, bad_value):
    # Counting stats must be whole numbers that fit an INT. Anything else is
    # saved as null. The row and its other columns are untouched.
    rows = shape(spark, [stat_row(1, 101, pts=bad_value), stat_row(2, 102)])

    assert rows[101]["pts"] is None
    assert rows[101]["reb"] == 5
    assert rows[101]["minutes"] == 20.0
    assert rows[102]["pts"] == 10


@pytest.mark.parametrize(
    ("sent", "expected"),
    [(7, 7.0), (-12, -12.0), (-3.5, -3.5), (0, 0.0), (None, None), ("x", None)],
)
def test_plus_minus_accepts_whole_and_decimal_numbers(spark, sent, expected):
    rows = shape(spark, [stat_row(1, 101, plus_minus=sent)])

    assert rows[101]["plus_minus"] == expected


def test_fields_the_table_does_not_use_are_ignored(spark):
    extra = stat_row(1, 101, fg_pct=0.444, brand_new_field={"nested": [1, 2]})
    rows = shape(spark, [extra])

    assert rows[101]["pts"] == 10


def test_row_missing_optional_fields_still_loads(spark):
    bare = {"id": 1, "player": {"id": 101}, "game": {"id": 900}}
    row = shape(spark, [bare])[101]

    assert row["game_id"] == 900
    assert row["pts"] is None
    assert row["game_date"] is None
    assert row["team_id"] is None
    assert (row["minutes"], row["played"]) == (0.0, False)


# --- Game date ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("2026-12-18", date(2026, 12, 18)),
        ("2026-12-18T00:00:00.000Z", date(2026, 12, 18)),  # date with a time part
        ("2028-02-29", date(2028, 2, 29)),  # leap day
        ("2026-02-30", None),  # a day that does not exist
        ("not-a-date", None),
        ("", None),
        (None, None),
    ],
)
def test_game_date_is_read_or_null_never_an_error(spark, sent, expected):
    rows = shape(spark, [stat_row(1, 101, game={**GAME, "date": sent})])

    assert rows[101]["game_date"] == expected
    assert rows[101]["game_id"] == 900  # the row is kept either way


def test_season_and_postseason_pass_through(spark):
    playoffs = {**GAME, "season": 2025, "postseason": True}
    unknown = {**GAME, "id": 901, "season": None, "postseason": None}
    rows = shape(spark, [stat_row(1, 101, game=playoffs), stat_row(2, 102, game=unknown)])

    assert (rows[101]["season"], rows[101]["is_postseason"]) == (2025, True)
    assert (rows[102]["season"], rows[102]["is_postseason"]) == (None, None)


# --- Names ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "last"),
    [
        ("Luka", "Dončić"),  # accented letters
        ("De'Aaron", "Fox"),  # apostrophe
        ("Shai", "Gilgeous-Alexander"),  # hyphen
        ("Jaren", "Jackson Jr."),  # suffix and full stop
        ("Nenê", None),  # one name only
        ("", ""),
    ],
)
def test_names_are_saved_exactly_as_sent(spark, first, last):
    player = {"id": 101, "first_name": first, "last_name": last, "position": "G"}
    rows = shape(spark, [stat_row(1, 101, player=player)])

    assert (rows[101]["player_first_name"], rows[101]["player_last_name"]) == (first, last)


@pytest.mark.parametrize("position", ["G", "F-C", "SG", "", None])
def test_position_is_saved_as_sent(spark, position):
    player = {"id": 101, "first_name": "A", "last_name": "B", "position": position}
    rows = shape(spark, [stat_row(1, 101, player=player)])

    assert rows[101]["position"] == position


# --- Empty and broken responses ---------------------------------------------------------


@pytest.mark.parametrize("body", [{"data": []}, {"data": None}, {"error": "Unauthorized"}, {}])
def test_response_without_rows_gives_no_rows(spark, body):
    frame = transform(parse(spark, RAW_SCHEMA, body), LOADED_AT)

    assert frame.count() == 0


def test_empty_page_next_to_a_full_page_still_loads(spark, raw_root):
    write_page(raw_root, "2026-12-18", [stat_row(1, 101)], page=1)
    write_page(raw_root, "2026-12-18", [], page=2)

    assert run(spark, raw_root) == 1


def test_date_with_only_an_empty_page_loads_nothing(spark, raw_root):
    write_page(raw_root, "2026-12-18", [])

    assert run(spark, raw_root) == 0


def test_page_that_is_not_json_is_skipped_and_the_rest_load(spark, raw_root):
    # Spark reads an unreadable file as zero rows. The pull only writes pages
    # it could parse, so this guards against a damaged file, not a normal day.
    folder = write_page(raw_root, "2026-12-18", [stat_row(1, 101)], page=1)
    write_gz(folder / "stats_p002.json.gz", "{not json")

    assert run(spark, raw_root) == 1


# --- Loading into the table -----------------------------------------------------------------


def test_table_has_exactly_the_expected_columns_and_types(spark, raw_root):
    run(spark, raw_root)

    assert columns_of(spark.table(TABLE)) == EXPECTED_COLUMNS


def test_transform_output_matches_the_table_columns(spark):
    frame = transform(parse(spark, RAW_SCHEMA, {"data": [stat_row(1, 101)]}), LOADED_AT)

    # Same names, order and types, so MERGE can match every column by name.
    assert columns_of(frame) == EXPECTED_COLUMNS


def test_key_columns_cannot_be_null_in_the_table(spark, raw_root):
    run(spark, raw_root)
    nullable = {field.name: field.nullable for field in spark.table(TABLE).schema.fields}

    assert nullable["player_id"] is False
    assert nullable["game_id"] is False


def test_no_raw_folders_gives_an_empty_table_not_an_error(spark, raw_root):
    assert run(spark, raw_root) == 0
    assert columns_of(spark.table(TABLE)) == EXPECTED_COLUMNS


def test_bad_rows_do_not_stop_good_rows_from_loading(spark, raw_root):
    write_page(
        raw_root,
        "2026-12-18",
        [
            stat_row(1, 101),
            stat_row(2, None),  # no key: dropped
            stat_row(3, 103, minutes="NaN", pts="many", game={**GAME, "date": "soon"}),
            stat_row(4, 104, team=None),
        ],
    )

    assert run(spark, raw_root) == 3
    odd = table_rows(spark)[(103, 900)]
    assert (odd["minutes"], odd["played"], odd["pts"], odd["game_date"]) == (0.0, False, None, None)


def test_table_never_holds_two_rows_for_one_player_and_game(spark, raw_root):
    write_page(raw_root, "2026-12-18", [stat_row(1, 101), stat_row(2, 101), stat_row(3, 102)])
    write_page(raw_root, "2026-12-19", [stat_row(4, 101), stat_row(5, 102)])
    run(spark, raw_root)
    run(spark, raw_root)

    table = spark.table(TABLE)
    assert table.count() == table.select("player_id", "game_id").distinct().count() == 2


def test_rerun_refreshes_loaded_at_and_changes_nothing_else(spark, raw_root):
    write_page(raw_root, "2026-12-18", [stat_row(1, 101)])
    run(spark, raw_root)
    first = table_rows(spark)[(101, 900)].asDict()
    run(spark, raw_root)
    second = table_rows(spark)[(101, 900)].asDict()

    assert second.pop("loaded_at") >= first.pop("loaded_at")
    assert second == first


def test_row_removed_at_the_source_stays_in_the_table(spark, raw_root, tmp_path_factory):
    # MERGE updates and inserts. It never deletes, so a player the source
    # later drops from a game is still in Silver until someone removes him.
    write_page(raw_root, "2026-12-18", [stat_row(1, 101), stat_row(2, 102)])
    run(spark, raw_root)
    later = tmp_path_factory.mktemp("later")
    write_page(later, "2026-12-18", [stat_row(1, 101)])

    assert run(spark, later) == 2


def test_loading_a_new_date_leaves_older_rows_alone(spark, raw_root, tmp_path_factory):
    write_page(raw_root, "2026-12-18", [stat_row(1, 101, pts=20)])
    run(spark, raw_root)
    next_day = tmp_path_factory.mktemp("next_day")
    other_game = {**GAME, "id": 901, "date": "2026-12-19"}
    write_page(next_day, "2026-12-19", [stat_row(2, 101, game=other_game, pts=30)])

    assert run(spark, next_day) == 2
    rows = table_rows(spark)
    assert (rows[(101, 900)]["pts"], rows[(101, 901)]["pts"]) == (20, 30)


# --- Choosing which raw dates to read ----------------------------------------------------------


def test_since_includes_the_boundary_date(tmp_path):
    for day in ("2026-12-14", "2026-12-15", "2026-12-16"):
        write_page(tmp_path, day, [stat_row(1, 101)])

    recent = complete_dates(tmp_path, since=date(2026, 12, 15))

    assert [folder.name for folder in recent] == ["game_date=2026-12-15", "game_date=2026-12-16"]


def test_dates_come_back_oldest_first(tmp_path):
    for day in ("2026-12-19", "2026-10-21", "2026-11-05"):
        write_page(tmp_path, day, [stat_row(1, 101)])

    names = [folder.name for folder in complete_dates(tmp_path)]

    assert names == ["game_date=2026-10-21", "game_date=2026-11-05", "game_date=2026-12-19"]


def test_half_written_temp_folder_is_ignored(tmp_path):
    # The pull writes into "<date>.tmp" first and only marks the final folder.
    write_page(tmp_path, "2026-12-18", [stat_row(1, 101)])
    temp = tmp_path / "stats" / "game_date=2026-12-19.tmp"
    write_gz(temp / "stats_p001.json.gz", {"data": [stat_row(2, 102)]})

    assert [folder.name for folder in complete_dates(tmp_path)] == ["game_date=2026-12-18"]


def test_folder_with_an_unreadable_date_is_skipped_not_an_error(tmp_path):
    write_page(tmp_path, "2026-12-18", [stat_row(1, 101)])
    write_page(tmp_path, "someday", [stat_row(2, 102)])

    assert [folder.name for folder in complete_dates(tmp_path)] == ["game_date=2026-12-18"]


def test_raw_folder_with_no_stats_folder_at_all(tmp_path):
    assert complete_dates(tmp_path) == []
