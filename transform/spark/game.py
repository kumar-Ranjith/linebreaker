"""Silver job: raw balldontlie games JSON to ``lake.silver.game`` and
``lake.silver.team``.

``game`` has one row per game: who played, when it tipped off, and the final
score. ``team`` has one row per team, taken from the team details that come
attached to every game.

Both tables are upserted with MERGE, so a rerun changes nothing and a game
whose score or status changed is updated in place.

Run it:

    python -m transform.spark.game --raw ../linebreaker-data/raw/bdl
"""

import argparse
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from transform.spark.player_game import complete_dates
from transform.spark.session import build_spark

GAME_TABLE = "lake.silver.game"
TEAM_TABLE = "lake.silver.team"

log = logging.getLogger("silver.game")

_TEAM = T.StructType(
    [
        T.StructField("id", T.LongType()),
        T.StructField("abbreviation", T.StringType()),
        T.StructField("city", T.StringType()),
        T.StructField("name", T.StringType()),
        T.StructField("full_name", T.StringType()),
        T.StructField("conference", T.StringType()),
        T.StructField("division", T.StringType()),
    ]
)
_GAME_ROW = T.StructType(
    [
        T.StructField("id", T.LongType()),
        T.StructField("date", T.StringType()),
        T.StructField("datetime", T.StringType()),
        T.StructField("season", T.IntegerType()),
        T.StructField("status", T.StringType()),
        T.StructField("period", T.IntegerType()),
        T.StructField("postseason", T.BooleanType()),
        T.StructField("postponed", T.BooleanType()),
        T.StructField("home_team_score", T.IntegerType()),
        T.StructField("visitor_team_score", T.IntegerType()),
        T.StructField("home_team", _TEAM),
        T.StructField("visitor_team", _TEAM),
    ]
)
RAW_SCHEMA = T.StructType([T.StructField("data", T.ArrayType(_GAME_ROW))])

CREATE_GAME = f"""
CREATE TABLE IF NOT EXISTS {GAME_TABLE} (
    game_id BIGINT NOT NULL,
    game_date DATE,
    tip_time_utc TIMESTAMP,
    season INT,
    status STRING,
    is_final BOOLEAN,
    is_postseason BOOLEAN,
    is_postponed BOOLEAN,
    periods INT,
    went_to_overtime BOOLEAN,
    home_team_id BIGINT,
    visitor_team_id BIGINT,
    home_score INT,
    visitor_score INT,
    loaded_at TIMESTAMP
) USING iceberg
"""

CREATE_TEAM = f"""
CREATE TABLE IF NOT EXISTS {TEAM_TABLE} (
    team_id BIGINT NOT NULL,
    abbreviation STRING,
    city STRING,
    name STRING,
    full_name STRING,
    conference STRING,
    division STRING,
    loaded_at TIMESTAMP
) USING iceberg
"""


def read_raw(spark: SparkSession, folders: list[Path]) -> DataFrame:
    paths = [str(folder / "games.json.gz") for folder in folders]
    raw = spark.read.schema(RAW_SCHEMA).option("multiLine", "true").json(paths)
    return raw.select(F.explode("data").alias("g")).select("g.*")


def _newest_per_key(frame: DataFrame, key: str, order: str) -> DataFrame:
    newest_first = Window.partitionBy(key).orderBy(F.desc(order))
    return frame.withColumn("_rank", F.row_number().over(newest_first)).where("_rank = 1")


def transform_games(games: DataFrame, loaded_at: datetime) -> DataFrame:
    shaped = games.where(F.col("id").isNotNull()).select(
        F.col("id").alias("game_id"),
        # try_cast gives null, not an error, for a date that cannot be read.
        F.substring("date", 1, 10).try_cast("date").alias("game_date"),
        # Text like 2026-12-19T00:00:00.000Z. try_to_timestamp gives null,
        # not an error, if a game has no tip time yet.
        F.try_to_timestamp(F.col("datetime")).alias("tip_time_utc"),
        "season",
        "status",
        # A missing status is not final. Without coalesce it would be null.
        F.coalesce(F.col("status") == "Final", F.lit(False)).alias("is_final"),
        F.col("postseason").alias("is_postseason"),
        F.coalesce(F.col("postponed"), F.lit(False)).alias("is_postponed"),
        F.col("period").alias("periods"),
        (F.col("period") > 4).alias("went_to_overtime"),
        F.col("home_team.id").alias("home_team_id"),
        F.col("visitor_team.id").alias("visitor_team_id"),
        F.col("home_team_score").alias("home_score"),
        F.col("visitor_team_score").alias("visitor_score"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
    )
    # The same game can appear in two pulls. Prefer the finished version.
    return _newest_per_key(shaped, "game_id", "is_final").drop("_rank")


def transform_teams(games: DataFrame, loaded_at: datetime) -> DataFrame:
    both_sides = games.select(F.col("home_team").alias("t"), "id").unionByName(
        games.select(F.col("visitor_team").alias("t"), "id")
    )
    teams = both_sides.where(F.col("t.id").isNotNull()).select(
        F.col("t.id").alias("team_id"),
        F.col("t.abbreviation").alias("abbreviation"),
        F.col("t.city").alias("city"),
        F.col("t.name").alias("name"),
        F.col("t.full_name").alias("full_name"),
        F.col("t.conference").alias("conference"),
        F.col("t.division").alias("division"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
        F.col("id").alias("_game_id"),
    )
    # One row per team, taken from its most recent game.
    return _newest_per_key(teams, "team_id", "_game_id").drop("_rank", "_game_id")


def upsert(spark: SparkSession, table: str, create_sql: str, key: str, incoming: DataFrame):
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(create_sql)
    incoming.createOrReplaceTempView("incoming")
    spark.sql(
        f"""
        MERGE INTO {table} AS target
        USING incoming AS source
        ON target.{key} = source.{key}
        WHEN MATCHED THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
        """
    )


def run(spark: SparkSession, raw_root: Path, since: date | None = None) -> tuple[int, int]:
    """Load complete raw dates. Returns the row counts of game and team."""
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_GAME)
    spark.sql(CREATE_TEAM)
    folders = complete_dates(raw_root, since, pattern="games.json.gz")
    if folders:
        loaded_at = datetime.now(UTC).replace(tzinfo=None)
        games = read_raw(spark, folders).cache()
        upsert(spark, GAME_TABLE, CREATE_GAME, "game_id", transform_games(games, loaded_at))
        upsert(spark, TEAM_TABLE, CREATE_TEAM, "team_id", transform_teams(games, loaded_at))
        games.unpersist()
        log.info("merged %d raw dates", len(folders))
    else:
        log.info("no complete raw dates to load")
    return spark.table(GAME_TABLE).count(), spark.table(TEAM_TABLE).count()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--raw", type=Path, required=True, help="raw balldontlie folder")
    parser.add_argument("--days-back", type=int, help="only load game dates this recent")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    since = date.today() - timedelta(days=args.days_back) if args.days_back else None

    spark = build_spark(app_name="silver_game")
    try:
        games, teams = run(spark, args.raw, since)
        log.info("%s has %d rows, %s has %d rows", GAME_TABLE, games, TEAM_TABLE, teams)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
