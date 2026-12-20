"""Silver job: raw balldontlie stats JSON to ``lake.silver.player_game``.

One row per player per game. The job:

1. Finds the raw game dates that are complete (they have a ``_SUCCESS`` file).
2. Reads their stats pages with a fixed schema.
3. Cleans and types the columns, and parses minutes.
4. Keeps one row per player and game.
5. Upserts into the Iceberg table with MERGE, so loading the same date twice
   updates rows instead of adding copies.

Run it:

    python -m transform.spark.player_game --raw ../linebreaker-data/raw/bdl
    python -m transform.spark.player_game --raw raw/bdl --days-back 3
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

TABLE = "lake.silver.player_game"

log = logging.getLogger("silver.player_game")

# Only the fields the Silver table uses. A fixed schema means a day where
# every value of some field is null still loads with the right types.
_PLAYER = T.StructType(
    [
        T.StructField("id", T.LongType()),
        T.StructField("first_name", T.StringType()),
        T.StructField("last_name", T.StringType()),
        T.StructField("position", T.StringType()),
    ]
)
_TEAM = T.StructType([T.StructField("id", T.LongType())])
_GAME = T.StructType(
    [
        T.StructField("id", T.LongType()),
        T.StructField("date", T.StringType()),
        T.StructField("season", T.IntegerType()),
        T.StructField("postseason", T.BooleanType()),
        T.StructField("home_team_id", T.LongType()),
        T.StructField("visitor_team_id", T.LongType()),
    ]
)
_INT_STATS = [
    "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb",
    "ast", "stl", "blk", "turnover", "pf", "pts",
]  # fmt: skip
_STAT_ROW = T.StructType(
    [T.StructField("id", T.LongType()), T.StructField("min", T.StringType())]
    + [T.StructField(name, T.IntegerType()) for name in _INT_STATS]
    + [
        # Arrives as a whole number on some rows and a decimal on others.
        T.StructField("plus_minus", T.DoubleType()),
        T.StructField("player", _PLAYER),
        T.StructField("team", _TEAM),
        T.StructField("game", _GAME),
    ]
)
RAW_SCHEMA = T.StructType([T.StructField("data", T.ArrayType(_STAT_ROW))])

CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    player_id BIGINT NOT NULL,
    game_id BIGINT NOT NULL,
    game_date DATE,
    season INT,
    is_postseason BOOLEAN,
    team_id BIGINT,
    opponent_team_id BIGINT,
    is_home BOOLEAN,
    player_first_name STRING,
    player_last_name STRING,
    position STRING,
    minutes_raw STRING,
    minutes DOUBLE,
    played BOOLEAN,
    pts INT, reb INT, oreb INT, dreb INT, ast INT, stl INT, blk INT, tov INT,
    fgm INT, fga INT, fg3m INT, fg3a INT, ftm INT, fta INT, pf INT,
    plus_minus DOUBLE,
    source_stat_id BIGINT,
    loaded_at TIMESTAMP
) USING iceberg
"""

MERGE = f"""
MERGE INTO {TABLE} AS target
USING incoming AS source
ON target.player_id = source.player_id AND target.game_id = source.game_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
"""


def complete_dates(
    raw_root: Path, since: date | None = None, pattern: str = "stats_p*.json.gz"
) -> list[Path]:
    """Folders of game dates that finished pulling and hold files matching
    ``pattern``, optionally only from a date on."""
    folders = []
    for marker in sorted((raw_root / "stats").glob("game_date=*/_SUCCESS")):
        try:
            game_date = date.fromisoformat(marker.parent.name.split("=")[1])
        except ValueError:
            log.warning("skipping folder with an unreadable date: %s", marker.parent.name)
            continue
        # A date with no games is complete but has no stats pages to read.
        has_files = any(marker.parent.glob(pattern))
        if has_files and (since is None or game_date >= since):
            folders.append(marker.parent)
    return folders


def read_raw(spark: SparkSession, folders: list[Path]) -> DataFrame:
    paths = [str(folder / "stats_p*.json.gz") for folder in folders]
    return spark.read.schema(RAW_SCHEMA).option("multiLine", "true").json(paths)


def minutes_from_text(column):
    """Turn "35:31" into 35.52 and "30" into 30.0. Anything else is 0."""
    # F.get returns null when the part is missing, and try_cast returns null
    # for text that is not a number, so odd values become 0 instead of errors.
    parts = F.split(column, ":")
    whole = F.coalesce(F.get(parts, F.lit(0)).try_cast("double"), F.lit(0.0))
    seconds = F.coalesce(F.get(parts, F.lit(1)).try_cast("double"), F.lit(0.0))
    total = whole + seconds / 60
    # The texts "NaN" and "Infinity" cast to real double values, and Spark
    # treats NaN as larger than every number. Neither is playing time, and
    # neither is a negative number, so all three count as 0.
    is_playing_time = (total >= 0) & (total < F.lit(float("inf")))
    return F.when(is_playing_time, F.round(total, 2)).otherwise(F.lit(0.0))


def transform(raw: DataFrame, loaded_at: datetime) -> DataFrame:
    row = F.explode("data").alias("r")
    rows = raw.select(row).select("r.*")
    minutes = minutes_from_text(F.col("min"))
    # Null when the row has no team, or a team that is on neither side of the
    # game. Guessing "away" there would also give the wrong opponent.
    is_home = F.when(F.col("team.id") == F.col("game.home_team_id"), F.lit(True)).when(
        F.col("team.id") == F.col("game.visitor_team_id"), F.lit(False)
    )

    shaped = rows.select(
        F.col("player.id").alias("player_id"),
        F.col("game.id").alias("game_id"),
        # try_cast gives null for a date that cannot be read. to_date would
        # stop the whole load over one bad value.
        F.substring("game.date", 1, 10).try_cast("date").alias("game_date"),
        F.col("game.season").alias("season"),
        F.col("game.postseason").alias("is_postseason"),
        F.col("team.id").alias("team_id"),
        F.when(is_home, F.col("game.visitor_team_id"))
        .when(~is_home, F.col("game.home_team_id"))
        .alias("opponent_team_id"),
        is_home.alias("is_home"),
        F.col("player.first_name").alias("player_first_name"),
        F.col("player.last_name").alias("player_last_name"),
        F.col("player.position").alias("position"),
        F.col("min").alias("minutes_raw"),
        minutes.alias("minutes"),
        (minutes > 0).alias("played"),
        "pts", "reb", "oreb", "dreb", "ast", "stl", "blk",
        F.col("turnover").alias("tov"),
        "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "pf", "plus_minus",
        F.col("id").alias("source_stat_id"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
    ).where(F.col("player_id").isNotNull() & F.col("game_id").isNotNull())  # fmt: skip

    # If the source ever sends a player twice for one game, keep the newest row.
    newest_first = Window.partitionBy("player_id", "game_id").orderBy(F.desc("source_stat_id"))
    return (
        shaped.withColumn("_rank", F.row_number().over(newest_first))
        .where("_rank = 1")
        .drop("_rank")
    )


def upsert(spark: SparkSession, incoming: DataFrame) -> None:
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_TABLE)
    incoming.createOrReplaceTempView("incoming")
    spark.sql(MERGE)


def run(spark: SparkSession, raw_root: Path, since: date | None = None) -> int:
    """Load complete raw dates into the table. Returns the table's row count."""
    folders = complete_dates(raw_root, since)
    if not folders:
        log.info("no complete raw dates to load")
    else:
        incoming = transform(read_raw(spark, folders), datetime.now(UTC).replace(tzinfo=None))
        upsert(spark, incoming)
        log.info("merged %d raw dates", len(folders))
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_TABLE)
    return spark.table(TABLE).count()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--raw", type=Path, required=True, help="raw balldontlie folder")
    parser.add_argument("--days-back", type=int, help="only load game dates this recent")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    since = date.today() - timedelta(days=args.days_back) if args.days_back else None

    spark = build_spark(app_name="silver_player_game")
    try:
        total = run(spark, args.raw, since)
        log.info("%s now has %d rows", TABLE, total)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
