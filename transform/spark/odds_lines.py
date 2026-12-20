"""Silver job: raw Odds API JSON to ``lake.silver.odds_game_line`` and
``lake.silver.odds_prop_line``.

``odds_game_line`` has one row per game, book, market, outcome and snapshot:
the moneyline, spread and total from sportsbooks, and the moneyline from the
exchanges region (Kalshi, Polymarket and others).

``odds_prop_line`` has one row per game, book, market, player, line and
snapshot, with the over price and the under price side by side. A book that
lists several lines for a player gets one row per line, and ``is_main_line``
marks the one priced closest to even.

A snapshot is one pull. Its time is not inside the response, so it is read
from the file path: ``date=2026-12-20/game_odds_195610Z.json`` was pulled at
2026-12-20 19:56:10 UTC. Every row keeps that time, because a saved line is a
pregame snapshot and not the closing line.

Teams and players are still names here. Matching them to balldontlie ids is a
separate step.

Run it:

    python -m transform.spark.odds_lines --raw ../linebreaker-data/raw/odds
    python -m transform.spark.odds_lines --raw raw/odds --days-back 5
"""

import argparse
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from transform.spark.session import build_spark

GAME_LINE_TABLE = "lake.silver.odds_game_line"
PROP_LINE_TABLE = "lake.silver.odds_prop_line"

# File name prefixes written by ingest/odds_pull.py, and the region each holds.
GAME_FILES = {"game_odds": "us", "exchange_odds": "us_ex"}
PROP_FILES = "player_points"

log = logging.getLogger("silver.odds_lines")

_OUTCOME = T.StructType(
    [
        T.StructField("name", T.StringType()),  # a team, or Over / Under
        T.StructField("description", T.StringType()),  # the player, on props
        # Read as a decimal so a whole number written as 110.0 is not lost.
        T.StructField("price", T.DoubleType()),
        T.StructField("point", T.DoubleType()),
    ]
)
_MARKET = T.StructType(
    [
        T.StructField("key", T.StringType()),
        T.StructField("last_update", T.StringType()),
        T.StructField("outcomes", T.ArrayType(_OUTCOME)),
    ]
)
_BOOK = T.StructType(
    [
        T.StructField("key", T.StringType()),
        T.StructField("title", T.StringType()),
        T.StructField("last_update", T.StringType()),
        T.StructField("markets", T.ArrayType(_MARKET)),
    ]
)
# One event. A game lines file is a list of these; a props file is one of them.
RAW_SCHEMA = T.StructType(
    [
        T.StructField("id", T.StringType()),
        T.StructField("commence_time", T.StringType()),
        T.StructField("home_team", T.StringType()),
        T.StructField("away_team", T.StringType()),
        T.StructField("bookmakers", T.ArrayType(_BOOK)),
    ]
)

CREATE_GAME_LINE = f"""
CREATE TABLE IF NOT EXISTS {GAME_LINE_TABLE} (
    event_id STRING NOT NULL,
    book_key STRING NOT NULL,
    market_key STRING NOT NULL,
    outcome_name STRING NOT NULL,
    snapshot_ts TIMESTAMP NOT NULL,
    outcome_side STRING,
    price INT,
    point DOUBLE,
    region STRING,
    book_title STRING,
    commence_time_utc TIMESTAMP,
    home_team STRING,
    away_team STRING,
    book_last_update TIMESTAMP,
    market_last_update TIMESTAMP,
    loaded_at TIMESTAMP
) USING iceberg
"""
GAME_LINE_KEY = ["event_id", "book_key", "market_key", "outcome_name", "snapshot_ts"]

CREATE_PROP_LINE = f"""
CREATE TABLE IF NOT EXISTS {PROP_LINE_TABLE} (
    event_id STRING NOT NULL,
    book_key STRING NOT NULL,
    market_key STRING NOT NULL,
    player_name STRING NOT NULL,
    line DOUBLE NOT NULL,
    snapshot_ts TIMESTAMP NOT NULL,
    over_price INT,
    under_price INT,
    is_main_line BOOLEAN,
    book_title STRING,
    commence_time_utc TIMESTAMP,
    home_team STRING,
    away_team STRING,
    book_last_update TIMESTAMP,
    market_last_update TIMESTAMP,
    loaded_at TIMESTAMP
) USING iceberg
"""
PROP_LINE_KEY = ["event_id", "book_key", "market_key", "player_name", "line", "snapshot_ts"]


def raw_files(raw_root: Path, prefix: str, since: date | None = None) -> list[Path]:
    """Files of one kind under every ``date=`` folder, optionally from a date on."""
    files = []
    for folder in sorted(raw_root.glob("date=*")):
        try:
            pull_date = date.fromisoformat(folder.name.split("=")[1])
        except ValueError:
            log.warning("skipping folder with an unreadable date: %s", folder.name)
            continue
        if since is None or pull_date >= since:
            files.extend(sorted(folder.glob(f"{prefix}_*.json")))
    return files


def read_events(spark: SparkSession, files: list[Path], region: str = "us") -> DataFrame:
    """Read events from files, with the path each one came from and the
    region that was asked for."""
    raw = spark.read.schema(RAW_SCHEMA).option("multiLine", "true").json([str(f) for f in files])
    # _metadata.file_path is a hidden column every file source has. Unlike
    # input_file_name() it is deterministic, which MERGE needs for a column
    # that ends up in the match condition (the snapshot time comes from it).
    path = F.col("_metadata.file_path").alias("source_file")
    return raw.select("*", path, F.lit(region).alias("region"))


def snapshot_from_path(path):
    """The pull time, from ``.../date=2026-12-20/<name>_195610Z.json``.
    Null if the path does not have that shape."""
    day = F.regexp_extract(path, r"date=(\d{4}-\d{2}-\d{2})/", 1)
    clock = F.regexp_extract(path, r"_(\d{6})Z\.json$", 1)
    return F.try_to_timestamp(F.concat(day, F.lit(" "), clock), F.lit("yyyy-MM-dd HHmmss"))


def whole_number(column):
    """American odds are whole numbers. Anything else is saved as null."""
    return F.when(column == F.floor(column), column).try_cast("int")


def _outcomes(events: DataFrame) -> DataFrame:
    """One row per outcome, with its place in the response as ``position``."""
    books = events.select("*", F.explode("bookmakers").alias("book")).drop("bookmakers")
    markets = books.select("*", F.explode("book.markets").alias("market"))
    outcomes = markets.select("*", F.posexplode("market.outcomes").alias("position", "outcome"))
    return outcomes.select(
        F.col("id").alias("event_id"),
        F.col("book.key").alias("book_key"),
        F.col("market.key").alias("market_key"),
        snapshot_from_path(F.col("source_file")).alias("snapshot_ts"),
        "position",
        F.col("outcome.name").alias("outcome_name"),
        F.col("outcome.description").alias("description"),
        whole_number(F.col("outcome.price")).alias("price"),
        F.col("outcome.point").alias("point"),
        "region",
        F.col("book.title").alias("book_title"),
        F.try_to_timestamp(F.col("commence_time")).alias("commence_time_utc"),
        "home_team",
        "away_team",
        F.try_to_timestamp(F.col("book.last_update")).alias("book_last_update"),
        F.try_to_timestamp(F.col("market.last_update")).alias("market_last_update"),
        "source_file",
    )


def _first_listed(frame: DataFrame, key: list[str]) -> DataFrame:
    """If a book lists the same outcome twice, keep the one it listed first."""
    in_order = Window.partitionBy(*key).orderBy("position")
    return frame.withColumn("_rank", F.row_number().over(in_order)).where("_rank = 1").drop("_rank")


def transform_game_lines(events: DataFrame, loaded_at: datetime) -> DataFrame:
    outcomes = _outcomes(events)
    side = (
        F.when(F.col("outcome_name") == F.col("home_team"), "home")
        .when(F.col("outcome_name") == F.col("away_team"), "away")
        .when(F.lower("outcome_name") == "over", "over")
        .when(F.lower("outcome_name") == "under", "under")
    )
    shaped = outcomes.select(
        "event_id", "book_key", "market_key", "outcome_name", "snapshot_ts",
        side.alias("outcome_side"),
        "price", "point",
        "region", "book_title", "commence_time_utc", "home_team", "away_team",
        "book_last_update", "market_last_update",
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
        "position",
    )  # fmt: skip
    keyed = shaped.dropna(subset=GAME_LINE_KEY)  # a row without its key cannot be merged
    return _first_listed(keyed, GAME_LINE_KEY).drop("position")


def implied_probability(price):
    """American odds to a probability between 0 and 1. -110 is 0.524."""
    return F.when(price > 0, F.lit(100.0) / (price + 100)).when(price < 0, -price / (-price + 100))


def transform_prop_lines(events: DataFrame, loaded_at: datetime) -> DataFrame:
    outcomes = _outcomes(events).withColumn("side", F.lower("outcome_name"))
    sides = (
        outcomes.withColumnRenamed("description", "player_name")
        .withColumnRenamed("point", "line")
        .where(F.col("side").isin("over", "under"))
        .dropna(subset=PROP_LINE_KEY)  # a row without its key cannot be merged
    )

    # A book sometimes lists the same line twice at different prices. Number
    # the copies in the order listed, so the first over pairs with the first
    # under and the second with the second.
    in_order = Window.partitionBy(*PROP_LINE_KEY, "side").orderBy("position")
    sides = sides.withColumn("copy", F.row_number().over(in_order))

    # Put the over and the under of one copy of a line on one row.
    pairs = sides.groupBy(*PROP_LINE_KEY, "copy").agg(
        F.max(F.when(F.col("side") == "over", F.col("price"))).alias("over_price"),
        F.max(F.when(F.col("side") == "under", F.col("price"))).alias("under_price"),
        F.first("book_title").alias("book_title"),
        F.first("commence_time_utc").alias("commence_time_utc"),
        F.first("home_team").alias("home_team"),
        F.first("away_team").alias("away_team"),
        F.first("book_last_update").alias("book_last_update"),
        F.first("market_last_update").alias("market_last_update"),
    )

    # How far a pair is from even money: the gap between the over and under
    # probabilities. Null when only one side has a price, which sorts last.
    gap = F.abs(
        implied_probability(F.col("over_price")) - implied_probability(F.col("under_price"))
    )
    pairs = pairs.withColumn("gap", gap)

    # One row per line: of several copies, keep the one closest to even.
    best_copy_first = Window.partitionBy(*PROP_LINE_KEY).orderBy(
        F.col("gap").asc_nulls_last(), "copy"
    )
    lines = pairs.withColumn("_rank", F.row_number().over(best_copy_first)).where("_rank = 1")

    # Some books list a ladder of lines for one player. The main line is the
    # one priced closest to even.
    one_player = ["event_id", "book_key", "market_key", "player_name", "snapshot_ts"]
    most_even_first = Window.partitionBy(*one_player).orderBy(F.col("gap").asc_nulls_last(), "line")
    return lines.withColumn("_rank", F.row_number().over(most_even_first)).select(
        *PROP_LINE_KEY,
        "over_price",
        "under_price",
        (F.col("_rank") == 1).alias("is_main_line"),
        "book_title",
        "commence_time_utc",
        "home_team",
        "away_team",
        "book_last_update",
        "market_last_update",
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
    )


def upsert(spark: SparkSession, table: str, key: list[str], incoming: DataFrame) -> None:
    incoming.createOrReplaceTempView("incoming")
    match = " AND ".join(f"target.{name} = source.{name}" for name in key)
    spark.sql(
        f"""
        MERGE INTO {table} AS target
        USING incoming AS source
        ON {match}
        WHEN MATCHED THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
        """
    )


def run(spark: SparkSession, raw_root: Path, since: date | None = None) -> tuple[int, int]:
    """Load raw pull dates. Returns the row counts of the two tables."""
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_GAME_LINE)
    spark.sql(CREATE_PROP_LINE)
    loaded_at = datetime.now(UTC).replace(tzinfo=None)

    game_events = None
    for prefix, region in GAME_FILES.items():
        files = raw_files(raw_root, prefix, since)
        if files:
            part = read_events(spark, files, region)
            game_events = part if game_events is None else game_events.unionByName(part)
    if game_events is not None:
        upsert(spark, GAME_LINE_TABLE, GAME_LINE_KEY, transform_game_lines(game_events, loaded_at))

    prop_files = raw_files(raw_root, PROP_FILES, since)
    if prop_files:
        prop_events = read_events(spark, prop_files)
        upsert(spark, PROP_LINE_TABLE, PROP_LINE_KEY, transform_prop_lines(prop_events, loaded_at))

    if game_events is None and not prop_files:
        log.info("no raw odds files to load")
    return spark.table(GAME_LINE_TABLE).count(), spark.table(PROP_LINE_TABLE).count()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--raw", type=Path, required=True, help="raw Odds API folder")
    parser.add_argument("--days-back", type=int, help="only load pull dates this recent")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    since = date.today() - timedelta(days=args.days_back) if args.days_back else None

    spark = build_spark(app_name="silver_odds_lines")
    try:
        game_lines, prop_lines = run(spark, args.raw, since)
        log.info(
            "%s has %d rows, %s has %d rows",
            GAME_LINE_TABLE,
            game_lines,
            PROP_LINE_TABLE,
            prop_lines,
        )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
