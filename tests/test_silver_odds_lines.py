"""Tests for the Silver tables built from The Odds API: game lines and player
prop lines. They use made-up responses and a local Iceberg warehouse.

Most tests change one thing in an otherwise normal response and check what
lands in the table. Odd input must not stop the load, add a duplicate row, or
turn into a value that looks real but is wrong.
"""

import json
from datetime import date, datetime

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import functions as F  # noqa: E402

from tests.silver_builders import columns_of  # noqa: E402
from transform.spark.odds_lines import (  # noqa: E402
    GAME_LINE_TABLE,
    PROP_LINE_TABLE,
    RAW_SCHEMA,
    implied_probability,
    raw_files,
    run,
    snapshot_from_path,
    transform_game_lines,
    transform_prop_lines,
)

pytestmark = pytest.mark.spark

LOADED_AT = datetime(2026, 12, 20, 22, 0)
HOME, AWAY = "Boston Celtics", "New York Knicks"
GAME_FILE = "/raw/odds/date=2026-12-20/game_odds_195610Z.json"
PROP_FILE = "/raw/odds/date=2026-12-20/player_points_evt1_195610Z.json"

EXPECTED_GAME_LINE_COLUMNS = [
    ("event_id", "string"),
    ("book_key", "string"),
    ("market_key", "string"),
    ("outcome_name", "string"),
    ("snapshot_ts", "timestamp"),
    ("outcome_side", "string"),
    ("price", "int"),
    ("point", "double"),
    ("region", "string"),
    ("book_title", "string"),
    ("commence_time_utc", "timestamp"),
    ("home_team", "string"),
    ("away_team", "string"),
    ("book_last_update", "timestamp"),
    ("market_last_update", "timestamp"),
    ("loaded_at", "timestamp"),
]
EXPECTED_PROP_LINE_COLUMNS = [
    ("event_id", "string"),
    ("book_key", "string"),
    ("market_key", "string"),
    ("player_name", "string"),
    ("line", "double"),
    ("snapshot_ts", "timestamp"),
    ("over_price", "int"),
    ("under_price", "int"),
    ("is_main_line", "boolean"),
    ("book_title", "string"),
    ("commence_time_utc", "timestamp"),
    ("home_team", "string"),
    ("away_team", "string"),
    ("book_last_update", "timestamp"),
    ("market_last_update", "timestamp"),
    ("loaded_at", "timestamp"),
]


# --- Builders for made-up responses ------------------------------------------------


def outcome(name, price, point=None, player=None):
    row = {"name": name, "price": price}
    if point is not None:
        row["point"] = point
    if player is not None:
        row["description"] = player
    return row


def market(key, outcomes, last_update="2026-12-20T19:55:00Z"):
    return {"key": key, "last_update": last_update, "outcomes": outcomes}


def book(key, markets, title=None, last_update="2026-12-20T19:55:30Z"):
    return {
        "key": key,
        "title": title or key.title(),
        "last_update": last_update,
        "markets": markets,
    }


def event(books, event_id="evt1", home=HOME, away=AWAY, commence="2026-12-21T00:10:00Z"):
    return {
        "id": event_id,
        "sport_key": "basketball_nba",
        "commence_time": commence,
        "home_team": home,
        "away_team": away,
        "bookmakers": books,
    }


def all_three_markets():
    return [
        market("h2h", [outcome(HOME, -150), outcome(AWAY, 130)]),
        market("spreads", [outcome(HOME, -110, -3.5), outcome(AWAY, -110, 3.5)]),
        market("totals", [outcome("Over", -112, 223.5), outcome("Under", -108, 223.5)]),
    ]


def over_under(player, line, over_price, under_price):
    return [
        outcome("Over", over_price, line, player),
        outcome("Under", under_price, line, player),
    ]


def points_event(outcomes, book_key="draftkings", **event_fields):
    return event([book(book_key, [market("player_points", outcomes)])], **event_fields)


def events_frame(spark, events, source_file=GAME_FILE, region="us"):
    """The made-up events as the job sees them after reading a file."""
    raw = spark.createDataFrame([(json.dumps(e),) for e in events], ["value"])
    parsed = raw.select(F.from_json("value", RAW_SCHEMA).alias("j")).select("j.*")
    return parsed.select(
        "*", F.lit(source_file).alias("source_file"), F.lit(region).alias("region")
    )


def game_lines(spark, events, **frame_options):
    """Run the game line transform. Returns {(book, market, outcome): row}."""
    frame = transform_game_lines(events_frame(spark, events, **frame_options), LOADED_AT)
    return {(r["book_key"], r["market_key"], r["outcome_name"]): r for r in frame.collect()}


def prop_lines(spark, events, **frame_options):
    """Run the prop line transform. Returns {(book, player, line): row}."""
    options = {"source_file": PROP_FILE, **frame_options}
    frame = transform_prop_lines(events_frame(spark, events, **options), LOADED_AT)
    return {(r["book_key"], r["player_name"], r["line"]): r for r in frame.collect()}


def utc_text(spark, column_expression):
    """Evaluate one timestamp expression and return it as UTC text."""
    frame = spark.range(1).select(
        F.date_format(column_expression, "yyyy-MM-dd HH:mm:ss").alias("t")
    )
    return frame.collect()[0]["t"]


@pytest.fixture
def raw_root(tmp_path, spark):
    spark.sql(f"DROP TABLE IF EXISTS {GAME_LINE_TABLE}")
    spark.sql(f"DROP TABLE IF EXISTS {PROP_LINE_TABLE}")
    return tmp_path


def write_raw(raw_root, day, name, body):
    folder = raw_root / f"date={day}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(body if isinstance(body, str) else json.dumps(body))


def write_normal_day(raw_root, day="2026-12-20", stamp="195610Z"):
    write_raw(raw_root, day, f"events_{stamp}.json", [event([])])
    write_raw(
        raw_root, day, f"game_odds_{stamp}.json", [event([book("fanduel", all_three_markets())])]
    )
    exchange = [event([book("kalshi", [market("h2h", [outcome(HOME, -160), outcome(AWAY, 140)])])])]
    write_raw(raw_root, day, f"exchange_odds_{stamp}.json", exchange)
    props = points_event(over_under("Jayson Tatum", 27.5, -115, -105))
    write_raw(raw_root, day, f"player_points_evt1_{stamp}.json", props)


# --- Snapshot time from the file path ---------------------------------------------------


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/raw/odds/date=2026-12-20/game_odds_195610Z.json", "2026-12-20 19:56:10"),
        ("s3a://bucket/raw/odds/date=2026-12-20/exchange_odds_000000Z.json", "2026-12-20 00:00:00"),
        ("/raw/odds/date=2026-12-21/player_points_abc123_235959Z.json", "2026-12-21 23:59:59"),
        ("/raw/odds/date=2026-12-20/game_odds_256199Z.json", None),  # not a real time
        ("/raw/odds/date=2026-02-30/game_odds_195610Z.json", None),  # not a real date
        ("/raw/odds/date=2026-12-20/game_odds.json", None),  # no time in the name
        ("/raw/odds/game_odds_195610Z.json", None),  # no date folder
        ("/raw/odds/date=2026-12-20/game_odds_195610Z.json.bak", None),
    ],
)
def test_snapshot_time_comes_from_the_file_path(spark, path, expected):
    assert utc_text(spark, snapshot_from_path(F.lit(path))) == expected


def test_rows_from_a_file_with_no_readable_time_are_dropped(spark):
    events = [event([book("fanduel", all_three_markets())])]

    assert game_lines(spark, events, source_file="/raw/odds/somewhere/game_odds.json") == {}


# --- Game lines: the normal shape ----------------------------------------------------------


def test_each_outcome_of_each_market_is_one_row(spark):
    rows = game_lines(spark, [event([book("fanduel", all_three_markets())])])

    assert len(rows) == 6
    moneyline = rows[("fanduel", "h2h", HOME)]
    spread = rows[("fanduel", "spreads", AWAY)]
    total = rows[("fanduel", "totals", "Over")]
    assert (moneyline["price"], moneyline["point"], moneyline["outcome_side"]) == (
        -150,
        None,
        "home",
    )
    assert (spread["price"], spread["point"], spread["outcome_side"]) == (-110, 3.5, "away")
    assert (total["price"], total["point"], total["outcome_side"]) == (-112, 223.5, "over")


def test_event_and_book_details_are_on_every_row(spark):
    frame = transform_game_lines(
        events_frame(spark, [event([book("fanduel", all_three_markets(), title="FanDuel")])]),
        LOADED_AT,
    ).select(
        "event_id",
        "book_title",
        "home_team",
        "away_team",
        "region",
        F.date_format("commence_time_utc", "yyyy-MM-dd HH:mm").alias("tip"),
        F.date_format("snapshot_ts", "yyyy-MM-dd HH:mm:ss").alias("snapshot"),
        F.date_format("book_last_update", "HH:mm:ss").alias("book_update"),
        F.date_format("market_last_update", "HH:mm:ss").alias("market_update"),
    )

    assert {tuple(row) for row in frame.collect()} == {
        (
            "evt1",
            "FanDuel",
            HOME,
            AWAY,
            "us",
            "2026-12-21 00:10",
            "2026-12-20 19:56:10",
            "19:55:30",
            "19:55:00",
        )
    }


def test_two_books_and_two_events_do_not_collide(spark):
    events = [
        event([book("fanduel", all_three_markets()), book("draftkings", all_three_markets())]),
        event([book("fanduel", all_three_markets())], event_id="evt2"),
    ]
    frame = transform_game_lines(events_frame(spark, events), LOADED_AT)

    assert frame.count() == 18
    assert (
        frame.select("event_id", "book_key", "market_key", "outcome_name").distinct().count() == 18
    )


# --- Game lines: sides ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "side"),
    [
        (HOME, "home"),
        (AWAY, "away"),
        ("Over", "over"),
        ("under", "under"),  # lower case
        ("OVER", "over"),
        ("Draw", None),
        ("Boston", None),  # not the full team name: no guess
        ("boston celtics", None),  # team names must match exactly
    ],
)
def test_outcome_side_is_only_set_when_it_is_certain(spark, name, side):
    rows = game_lines(spark, [event([book("fanduel", [market("h2h", [outcome(name, -110)])])])])

    assert rows[("fanduel", "h2h", name)]["outcome_side"] == side


def test_side_is_null_when_the_event_has_no_team_names(spark):
    nameless = event([book("fanduel", all_three_markets())], home=None, away=None)
    rows = game_lines(spark, [nameless])

    assert rows[("fanduel", "h2h", HOME)]["outcome_side"] is None
    assert rows[("fanduel", "totals", "Over")]["outcome_side"] == "over"


# --- Prices and points --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        (-110, -110),
        (130, 130),
        (100, 100),
        (-10000, -10000),  # a heavy favourite
        (110.0, 110),  # a whole number written as a decimal
        (1.91, None),  # decimal odds, not American
        (110.5, None),
        ("-110", None),  # text
        (None, None),
    ],
)
def test_price_is_a_whole_number_or_null(spark, sent, expected):
    rows = game_lines(spark, [event([book("fanduel", [market("h2h", [outcome(HOME, sent)])])])])

    assert rows[("fanduel", "h2h", HOME)]["price"] == expected


@pytest.mark.parametrize("point", [-3.5, 3.5, 0.0, -12.0, 223.5, 7])
def test_point_is_saved_as_sent(spark, point):
    spread = market("spreads", [{"name": HOME, "price": -110, "point": point}])
    rows = game_lines(spark, [event([book("fanduel", [spread])])])

    assert rows[("fanduel", "spreads", HOME)]["point"] == float(point)


def test_pick_em_spread_of_zero_is_zero_not_null(spark):
    spread = market("spreads", [{"name": HOME, "price": -110, "point": 0}])
    rows = game_lines(spark, [event([book("fanduel", [spread])])])

    assert rows[("fanduel", "spreads", HOME)]["point"] == 0.0


# --- Game lines: keys, duplicates and empty shapes ---


def test_rows_missing_part_of_their_key_are_dropped(spark):
    good = book("fanduel", [market("h2h", [outcome(HOME, -150)])])
    no_book_key = {**book("x", [market("h2h", [outcome(HOME, -150)])]), "key": None}
    no_market_key = book("betmgm", [market(None, [outcome(HOME, -150)])])
    no_outcome_name = book("bovada", [market("h2h", [outcome(None, -150)])])
    events = [
        event([good, no_book_key, no_market_key, no_outcome_name]),
        event([good], event_id=None),
    ]

    assert set(game_lines(spark, events)) == {("fanduel", "h2h", HOME)}


def test_outcome_listed_twice_keeps_the_first(spark):
    twice = market("h2h", [outcome(HOME, -150), outcome(AWAY, 130), outcome(HOME, -999)])
    rows = game_lines(spark, [event([book("fanduel", [twice])])])

    assert len(rows) == 2
    assert rows[("fanduel", "h2h", HOME)]["price"] == -150


@pytest.mark.parametrize(
    "books",
    [
        [],  # an event with no odds posted yet
        None,
        [book("fanduel", [])],  # a book with no markets
        [book("fanduel", None)],
        [book("fanduel", [market("h2h", [])])],  # a market with no outcomes
        [book("fanduel", [market("h2h", None)])],
    ],
)
def test_event_with_nothing_to_price_gives_no_rows(spark, books):
    frame = events_frame(spark, [event(books)])

    assert transform_game_lines(frame, LOADED_AT).count() == 0
    assert transform_prop_lines(frame, LOADED_AT).count() == 0


@pytest.mark.parametrize("sent", ["", "soon", None])
def test_unreadable_times_are_null_and_keep_the_row(spark, sent):
    odd = event(
        [
            book(
                "fanduel",
                [market("h2h", [outcome(HOME, -150)], last_update=sent)],
                last_update=sent,
            )
        ],
        commence=sent,
    )
    row = game_lines(spark, [odd])[("fanduel", "h2h", HOME)]

    assert row["commence_time_utc"] is None
    assert row["book_last_update"] is None
    assert row["market_last_update"] is None
    assert row["price"] == -150


def test_names_are_saved_exactly_as_sent(spark):
    odd_home = "Montréal 76ers"
    rows = game_lines(
        spark, [event([book("fanduel", [market("h2h", [outcome(odd_home, -150)])])], home=odd_home)]
    )

    assert rows[("fanduel", "h2h", odd_home)]["outcome_side"] == "home"


# --- Implied probability ---


@pytest.mark.parametrize(
    ("price", "expected"),
    [(-110, 0.5238), (100, 0.5), (-100, 0.5), (150, 0.4), (-200, 0.6667), (0, None), (None, None)],
)
def test_american_odds_to_probability(spark, price, expected):
    frame = spark.createDataFrame([(price,)], "price int")
    result = frame.select(implied_probability(F.col("price")).alias("p")).collect()[0]["p"]

    assert result == (pytest.approx(expected, abs=0.0001) if expected is not None else None)


# --- Prop lines: the normal shape ---


def test_over_and_under_of_a_line_are_one_row(spark):
    rows = prop_lines(spark, [points_event(over_under("Jayson Tatum", 27.5, -115, -105))])

    assert len(rows) == 1
    row = rows[("draftkings", "Jayson Tatum", 27.5)]
    assert (row["over_price"], row["under_price"], row["is_main_line"]) == (-115, -105, True)
    assert row["market_key"] == "player_points"


def test_under_listed_before_over_gives_the_same_row(spark):
    swapped = list(reversed(over_under("Jayson Tatum", 27.5, -115, -105)))
    row = prop_lines(spark, [points_event(swapped)])[("draftkings", "Jayson Tatum", 27.5)]

    assert (row["over_price"], row["under_price"]) == (-115, -105)


def test_each_player_gets_a_row_and_a_main_line(spark):
    outcomes = over_under("Jayson Tatum", 27.5, -115, -105) + over_under(
        "Jalen Brunson", 25.5, -110, -110
    )
    rows = prop_lines(spark, [points_event(outcomes)])

    assert len(rows) == 2
    assert all(row["is_main_line"] for row in rows.values())


def test_same_player_at_two_books_is_two_rows_each_a_main_line(spark):
    books = [
        book("draftkings", [market("player_points", over_under("Jayson Tatum", 27.5, -115, -105))]),
        book("fanduel", [market("player_points", over_under("Jayson Tatum", 28.5, -102, -120))]),
    ]
    rows = prop_lines(spark, [event(books)])

    assert rows[("draftkings", "Jayson Tatum", 27.5)]["is_main_line"] is True
    assert rows[("fanduel", "Jayson Tatum", 28.5)]["is_main_line"] is True


def test_same_player_name_in_two_games_is_two_rows(spark):
    events = [
        points_event(over_under("Jalen Williams", 20.5, -110, -110)),
        points_event(over_under("Jalen Williams", 9.5, -110, -110), event_id="evt2"),
    ]
    frame = transform_prop_lines(events_frame(spark, events, source_file=PROP_FILE), LOADED_AT)

    assert sorted((r["event_id"], r["line"]) for r in frame.collect()) == [
        ("evt1", 20.5),
        ("evt2", 9.5),
    ]


def test_other_prop_markets_flow_through_with_their_own_main_line(spark):
    books = [
        book(
            "draftkings",
            [
                market("player_points", over_under("Jayson Tatum", 27.5, -115, -105)),
                market("player_rebounds", over_under("Jayson Tatum", 8.5, -120, 100)),
            ],
        )
    ]
    frame = transform_prop_lines(
        events_frame(spark, [event(books)], source_file=PROP_FILE), LOADED_AT
    )
    rows = {row["market_key"]: row for row in frame.collect()}

    assert set(rows) == {"player_points", "player_rebounds"}
    assert all(row["is_main_line"] for row in rows.values())


# --- Prop lines: ladders of alternate lines ---


LADDER = (
    over_under("Bam Adebayo", 17.5, -180, 135)
    + over_under("Bam Adebayo", 18.5, -135, 105)
    + over_under("Bam Adebayo", 19.5, -110, -120)  # closest to even
    + over_under("Bam Adebayo", 20.5, 115, -150)
    + over_under("Bam Adebayo", 21.5, 140, -185)
)


def test_ladder_gives_one_row_per_line_and_one_main_line(spark):
    rows = prop_lines(spark, [points_event(LADDER, book_key="bovada")])

    assert len(rows) == 5
    main = [line for (_, _, line), row in rows.items() if row["is_main_line"]]
    assert main == [19.5]


def test_main_line_does_not_depend_on_the_order_listed(spark):
    rows = prop_lines(spark, [points_event(list(reversed(LADDER)), book_key="bovada")])

    assert [line for (_, _, line), row in rows.items() if row["is_main_line"]] == [19.5]


def test_two_equally_even_lines_pick_the_lower_one(spark):
    outcomes = over_under("A Player", 10.5, -110, -110) + over_under("A Player", 9.5, -110, -110)
    rows = prop_lines(spark, [points_event(outcomes)])

    assert rows[("draftkings", "A Player", 9.5)]["is_main_line"] is True
    assert rows[("draftkings", "A Player", 10.5)]["is_main_line"] is False


def test_line_with_one_side_priced_keeps_the_other_side_null(spark):
    rows = prop_lines(spark, [points_event([outcome("Over", 250, 34.5, "A Player")])])

    row = rows[("draftkings", "A Player", 34.5)]
    assert (row["over_price"], row["under_price"]) == (250, None)
    assert row["is_main_line"] is True  # the only line there is


def test_one_sided_line_is_not_the_main_line_when_a_full_line_exists(spark):
    outcomes = [outcome("Over", -105, 5.5, "A Player")] + over_under("A Player", 20.5, -150, 115)
    rows = prop_lines(spark, [points_event(outcomes)])

    assert rows[("draftkings", "A Player", 20.5)]["is_main_line"] is True
    assert rows[("draftkings", "A Player", 5.5)]["is_main_line"] is False


def test_line_listed_twice_keeps_the_pair_closest_to_even(spark):
    # Seen in real data: a book lists 16.5 once on its ladder and once as its
    # main market. Copies pair up in the order listed.
    outcomes = (
        over_under("Evan Mobley", 14.5, -150, 115)
        + over_under("Evan Mobley", 16.5, 110, -145)  # ladder copy
        + over_under("Evan Mobley", 16.5, -110, -120)  # main market copy
    )
    rows = prop_lines(spark, [points_event(outcomes, book_key="bovada")])

    assert len(rows) == 2
    row = rows[("bovada", "Evan Mobley", 16.5)]
    assert (row["over_price"], row["under_price"], row["is_main_line"]) == (-110, -120, True)


def test_exactly_one_main_line_per_player_book_and_snapshot(spark):
    books = [
        book("bovada", [market("player_points", LADDER + over_under("Other", 8.5, -110, -110))]),
        book("fanduel", [market("player_points", over_under("Bam Adebayo", 19.5, -112, -108))]),
    ]
    frame = transform_prop_lines(
        events_frame(spark, [event(books)], source_file=PROP_FILE), LOADED_AT
    )

    counts = frame.groupBy("book_key", "player_name").agg(
        F.sum(F.col("is_main_line").cast("int")).alias("main_lines")
    )
    assert {row["main_lines"] for row in counts.collect()} == {1}


# --- Prop lines: keys and odd values ---


def test_prop_outcomes_missing_part_of_their_key_are_dropped(spark):
    outcomes = (
        over_under("Good Player", 20.5, -110, -110)
        + [outcome("Over", -110, 10.5)]  # no player
        + [outcome("Over", -110, None, "No Line")]  # no line
        + [outcome("Yes", -110, 10.5, "Not Over Or Under")]
        + [outcome(None, -110, 10.5, "No Side")]
    )
    rows = prop_lines(spark, [points_event(outcomes)])

    assert set(rows) == {("draftkings", "Good Player", 20.5)}


@pytest.mark.parametrize("side", ["Over", "over", "OVER"])
def test_side_is_matched_whatever_its_case(spark, side):
    rows = prop_lines(spark, [points_event([outcome(side, -110, 20.5, "A Player")])])

    assert rows[("draftkings", "A Player", 20.5)]["over_price"] == -110


def test_prop_price_that_is_not_a_whole_number_is_null(spark):
    rows = prop_lines(spark, [points_event(over_under("A Player", 20.5, 1.91, -110))])

    row = rows[("draftkings", "A Player", 20.5)]
    assert (row["over_price"], row["under_price"]) == (None, -110)


@pytest.mark.parametrize(
    "name", ["Luka Dončić", "De'Aaron Fox", "Shai Gilgeous-Alexander", "Jaren Jackson Jr.", "Nenê"]
)
def test_player_names_are_saved_exactly_as_sent(spark, name):
    rows = prop_lines(spark, [points_event(over_under(name, 20.5, -110, -110))])

    assert ("draftkings", name, 20.5) in rows


def test_names_differing_only_by_a_suffix_are_different_players(spark):
    outcomes = over_under("Gary Payton", 20.5, -110, -110) + over_under(
        "Gary Payton II", 6.5, -110, -110
    )
    rows = prop_lines(spark, [points_event(outcomes)])

    assert len(rows) == 2
    assert all(row["is_main_line"] for row in rows.values())


@pytest.mark.parametrize("line", [0.5, 27.5, 30.0, 50.5])
def test_line_values_are_kept_exactly(spark, line):
    rows = prop_lines(spark, [points_event(over_under("A Player", line, -110, -110))])

    assert ("draftkings", "A Player", line) in rows


# --- Loading into the tables ---


def test_tables_have_exactly_the_expected_columns_and_types(spark, raw_root):
    run(spark, raw_root)

    assert columns_of(spark.table(GAME_LINE_TABLE)) == EXPECTED_GAME_LINE_COLUMNS
    assert columns_of(spark.table(PROP_LINE_TABLE)) == EXPECTED_PROP_LINE_COLUMNS


def test_transform_output_matches_the_table_columns(spark):
    game_frame = events_frame(spark, [event([book("fanduel", all_three_markets())])])
    prop_frame = events_frame(
        spark, [points_event(over_under("A Player", 20.5, -110, -110))], source_file=PROP_FILE
    )

    assert columns_of(transform_game_lines(game_frame, LOADED_AT)) == EXPECTED_GAME_LINE_COLUMNS
    assert columns_of(transform_prop_lines(prop_frame, LOADED_AT)) == EXPECTED_PROP_LINE_COLUMNS


def test_key_columns_cannot_be_null_in_the_tables(spark, raw_root):
    run(spark, raw_root)
    game_nullable = {f.name: f.nullable for f in spark.table(GAME_LINE_TABLE).schema.fields}
    prop_nullable = {f.name: f.nullable for f in spark.table(PROP_LINE_TABLE).schema.fields}

    for name in ("event_id", "book_key", "market_key", "outcome_name", "snapshot_ts"):
        assert game_nullable[name] is False, name
    for name in ("event_id", "book_key", "market_key", "player_name", "line", "snapshot_ts"):
        assert prop_nullable[name] is False, name


def test_no_raw_folders_gives_empty_tables_not_an_error(spark, raw_root):
    assert run(spark, raw_root) == (0, 0)


def test_a_normal_day_loads_sportsbooks_exchanges_and_props(spark, raw_root):
    write_normal_day(raw_root)

    assert run(spark, raw_root) == (8, 1)  # 6 sportsbook rows, 2 exchange rows, 1 prop line
    regions = spark.sql(
        f"SELECT book_key, region, count(*) AS n FROM {GAME_LINE_TABLE} GROUP BY 1, 2"
    ).collect()
    assert {(r["book_key"], r["region"], r["n"]) for r in regions} == {
        ("fanduel", "us", 6),
        ("kalshi", "us_ex", 2),
    }


def test_snapshot_time_in_the_table_comes_from_the_file_name(spark, raw_root):
    write_normal_day(raw_root, day="2026-12-20", stamp="195610Z")
    run(spark, raw_root)

    for table in (GAME_LINE_TABLE, PROP_LINE_TABLE):
        times = spark.sql(
            f"SELECT DISTINCT date_format(snapshot_ts, 'yyyy-MM-dd HH:mm:ss') AS t FROM {table}"
        ).collect()
        assert [row["t"] for row in times] == ["2026-12-20 19:56:10"], table


def test_rerun_adds_no_rows(spark, raw_root):
    write_normal_day(raw_root)

    assert run(spark, raw_root) == run(spark, raw_root) == (8, 1)


def test_a_later_pull_of_the_same_game_is_kept_as_a_second_snapshot(spark, raw_root):
    write_normal_day(raw_root, stamp="195610Z")
    write_normal_day(raw_root, stamp="233710Z")

    assert run(spark, raw_root) == (16, 2)
    snapshots = spark.sql(
        f"SELECT count(DISTINCT snapshot_ts) AS n FROM {PROP_LINE_TABLE}"
    ).collect()
    assert snapshots[0]["n"] == 2


def test_tables_never_hold_two_rows_for_one_key(spark, raw_root):
    write_normal_day(raw_root, stamp="195610Z")
    write_normal_day(raw_root, day="2026-12-21", stamp="003710Z")
    run(spark, raw_root)
    run(spark, raw_root)

    games, props = spark.table(GAME_LINE_TABLE), spark.table(PROP_LINE_TABLE)
    game_key = ["event_id", "book_key", "market_key", "outcome_name", "snapshot_ts"]
    prop_key = ["event_id", "book_key", "market_key", "player_name", "line", "snapshot_ts"]
    assert games.count() == games.select(*game_key).distinct().count() == 16
    assert props.count() == props.select(*prop_key).distinct().count() == 2


def test_only_props_or_only_game_lines_still_load(spark, raw_root):
    props = points_event(over_under("A Player", 20.5, -110, -110))
    write_raw(raw_root, "2026-12-20", "player_points_evt1_195610Z.json", props)

    assert run(spark, raw_root) == (0, 1)


def test_empty_and_broken_files_are_skipped_and_the_rest_load(spark, raw_root):
    write_normal_day(raw_root)
    write_raw(raw_root, "2026-12-20", "exchange_odds_200000Z.json", "[]")  # no games listed
    write_raw(raw_root, "2026-12-20", "game_odds_201500Z.json", "{not json")
    write_raw(raw_root, "2026-12-20", "player_points_evt9_201500Z.json", '{"message": "error"}')

    assert run(spark, raw_root) == (8, 1)


def test_the_list_of_upcoming_games_is_not_read_as_lines(spark, raw_root):
    write_raw(
        raw_root, "2026-12-20", "events_195610Z.json", [event([book("x", all_three_markets())])]
    )

    assert run(spark, raw_root) == (0, 0)


# --- Choosing which raw files to read ---


def test_raw_files_are_picked_by_kind_and_date(tmp_path):
    write_normal_day(tmp_path, day="2026-12-19", stamp="210000Z")
    write_normal_day(tmp_path, day="2026-12-20", stamp="195610Z")

    every = raw_files(tmp_path, "game_odds")
    recent = raw_files(tmp_path, "game_odds", since=date(2026, 12, 20))
    props = raw_files(tmp_path, "player_points")

    assert [f.name for f in every] == ["game_odds_210000Z.json", "game_odds_195610Z.json"]
    assert [f.parent.name for f in recent] == ["date=2026-12-20"]
    assert [f.name for f in props] == [
        "player_points_evt1_210000Z.json",
        "player_points_evt1_195610Z.json",
    ]


def test_folder_with_an_unreadable_date_is_skipped_not_an_error(tmp_path):
    write_normal_day(tmp_path)
    write_raw(tmp_path, "someday", "game_odds_195610Z.json", [])

    assert [f.parent.name for f in raw_files(tmp_path, "game_odds")] == ["date=2026-12-20"]


def test_raw_folder_that_does_not_exist_gives_no_files(tmp_path):
    assert raw_files(tmp_path / "missing", "game_odds") == []
