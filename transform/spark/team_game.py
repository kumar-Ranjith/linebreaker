"""Silver job: ``lake.silver.player_game`` to ``lake.silver.team_game``.

One row per team per game: the box score totals summed from that team's
player rows, an estimate of possessions, and the same numbers for the
opponent.

balldontlie has no possessions field, so it is estimated from the box score
with the usual formula:

    possessions = FGA + 0.44 * FTA - OREB + TOV

A shot attempt, a trip to the line, or a turnover ends a possession; an
offensive rebound extends one. 0.44 is the share of free throws that end a
possession (the rest are and-ones, technicals and the first of two).

Both teams have nearly the same number of possessions in a game, so the game
figure is the average of the two estimates, and ratings are points per 100 of
those.

Run it:

    python -m transform.spark.team_game
"""

import argparse
import logging
from datetime import UTC, datetime

from dotenv import load_dotenv
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from transform.spark.odds_lines import upsert
from transform.spark.session import build_spark

TABLE = "lake.silver.team_game"
PLAYER_GAME_TABLE = "lake.silver.player_game"
FREE_THROW_WEIGHT = 0.44

log = logging.getLogger("silver.team_game")

_SUMMED = [
    "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta",
    "oreb", "dreb", "reb", "ast", "stl", "blk", "tov", "pf",
]  # fmt: skip

CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    team_id BIGINT NOT NULL,
    game_id BIGINT NOT NULL,
    game_date DATE,
    season INT,
    is_postseason BOOLEAN,
    is_home BOOLEAN,
    opponent_team_id BIGINT,
    players_listed INT,
    players_used INT,
    minutes DOUBLE,
    pts INT, fgm INT, fga INT, fg3m INT, fg3a INT, ftm INT, fta INT,
    oreb INT, dreb INT, reb INT, ast INT, stl INT, blk INT, tov INT, pf INT,
    possessions_est DOUBLE,
    opponent_pts INT,
    opponent_possessions_est DOUBLE,
    game_possessions_est DOUBLE,
    off_rating DOUBLE,
    def_rating DOUBLE,
    won BOOLEAN,
    loaded_at TIMESTAMP
) USING iceberg
"""


def possessions(fga, fta, oreb, tov):
    return fga + F.lit(FREE_THROW_WEIGHT) * fta - oreb + tov


def transform(player_games: DataFrame, loaded_at: datetime) -> DataFrame:
    # A row with no team, or a team on neither side of the game, cannot be
    # added to a team's totals.
    rows = player_games.where(F.col("team_id").isNotNull() & F.col("is_home").isNotNull())
    totals = rows.groupBy("team_id", "game_id").agg(
        F.max("game_date").alias("game_date"),
        F.max("season").alias("season"),
        F.max("is_postseason").alias("is_postseason"),
        F.max("is_home").alias("is_home"),
        F.max("opponent_team_id").alias("opponent_team_id"),
        F.count("*").cast("int").alias("players_listed"),
        F.sum(F.col("played").cast("int")).cast("int").alias("players_used"),
        F.round(F.sum("minutes"), 2).alias("minutes"),
        # sum() skips nulls and gives null if every value is null, so a team
        # with no numbers at all does not turn into a team with zeros.
        *[F.sum(name).cast("int").alias(name) for name in _SUMMED],
    )
    totals = totals.withColumn(
        "possessions_est",
        F.round(possessions(F.col("fga"), F.col("fta"), F.col("oreb"), F.col("tov")), 2),
    )

    opponent = totals.select(
        F.col("team_id").alias("opponent_team_id"),
        "game_id",
        F.col("pts").alias("opponent_pts"),
        F.col("possessions_est").alias("opponent_possessions_est"),
    )
    both = totals.join(opponent, ["game_id", "opponent_team_id"], "left")
    game_possessions = (F.col("possessions_est") + F.col("opponent_possessions_est")) / 2
    # Null when the possessions are unknown or zero, never a division error.
    per_100 = F.when(game_possessions > 0, F.lit(100.0) / game_possessions)
    return both.select(
        "team_id",
        "game_id",
        "game_date",
        "season",
        "is_postseason",
        "is_home",
        "opponent_team_id",
        "players_listed",
        "players_used",
        "minutes",
        *_SUMMED,
        "possessions_est",
        "opponent_pts",
        "opponent_possessions_est",
        F.round(game_possessions, 2).alias("game_possessions_est"),
        F.round(F.col("pts") * per_100, 2).alias("off_rating"),
        F.round(F.col("opponent_pts") * per_100, 2).alias("def_rating"),
        # NBA games cannot end level, so equal points means bad data: null.
        F.when(F.col("pts") > F.col("opponent_pts"), F.lit(True))
        .when(F.col("pts") < F.col("opponent_pts"), F.lit(False))
        .alias("won"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
    )


def run(spark: SparkSession) -> int:
    """Rebuild team rows from every player row. Returns the table's row count."""
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_TABLE)
    loaded_at = datetime.now(UTC).replace(tzinfo=None)
    upsert(
        spark, TABLE, ["team_id", "game_id"], transform(spark.table(PLAYER_GAME_TABLE), loaded_at)
    )
    return spark.table(TABLE).count()


def main() -> None:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    spark = build_spark(app_name="silver_team_game")
    try:
        log.info("%s now has %d rows", TABLE, run(spark))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
