"""Silver job: match The Odds API events and player names to balldontlie ids.

The Odds API identifies a game by its own event id and two team names, and a
player by a name. Everything else in the lake uses balldontlie ids. This job
builds the two lookups that connect them:

``lake.silver.odds_event_map``  one row per Odds API event, with the
balldontlie game id once that game is in ``silver.game``.

``lake.silver.odds_player_map``  one row per event and player name, with the
balldontlie player id and how the match was made.

How a player name is matched:

1. Both names are reduced to a key (lower case, no accents, punctuation or
   Jr/III suffix), after a short hand-kept list of nicknames is applied.
2. If exactly one balldontlie player has that key, that is the match.
3. If several do, the one who has played for either team in the event wins.
4. Otherwise the id is left empty and the name is logged. Nothing is guessed.

It reads other Silver tables, so it runs after them.

Run it:

    python -m transform.spark.odds_names
    python -m transform.spark.odds_names --max-unmatched-share 0.05
"""

import argparse
import logging
from datetime import UTC, datetime

from dotenv import load_dotenv
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

from transform.names import TEAM_ALIASES, name_key, player_key
from transform.spark.odds_lines import GAME_LINE_TABLE, PROP_LINE_TABLE, upsert
from transform.spark.session import build_spark

EVENT_MAP_TABLE = "lake.silver.odds_event_map"
PLAYER_MAP_TABLE = "lake.silver.odds_player_map"
GAME_TABLE = "lake.silver.game"
TEAM_TABLE = "lake.silver.team"
PLAYER_GAME_TABLE = "lake.silver.player_game"
# NBA game dates are US Eastern dates. A 10pm Eastern tip is the next day in UTC.
GAME_TIMEZONE = "America/New_York"

log = logging.getLogger("silver.odds_names")

CREATE_EVENT_MAP = f"""
CREATE TABLE IF NOT EXISTS {EVENT_MAP_TABLE} (
    event_id STRING NOT NULL,
    game_id BIGINT,
    home_team_id BIGINT,
    away_team_id BIGINT,
    home_team STRING,
    away_team STRING,
    commence_time_utc TIMESTAMP,
    game_date DATE,
    loaded_at TIMESTAMP
) USING iceberg
"""

CREATE_PLAYER_MAP = f"""
CREATE TABLE IF NOT EXISTS {PLAYER_MAP_TABLE} (
    event_id STRING NOT NULL,
    player_name STRING NOT NULL,
    player_id BIGINT,
    match_method STRING,
    played_for_a_team_in_event BOOLEAN,
    candidates INT,
    loaded_at TIMESTAMP
) USING iceberg
"""

# Python functions used inside Spark. The data is small, so the cost is fine.
name_key_udf = F.udf(name_key, T.StringType())
player_key_udf = F.udf(player_key, T.StringType())


def odds_events(game_lines: DataFrame, prop_lines: DataFrame) -> DataFrame:
    """One row per event seen in either lines table."""
    columns = ["event_id", "home_team", "away_team", "commence_time_utc"]
    both = game_lines.select(*columns).unionByName(prop_lines.select(*columns))
    return both.groupBy("event_id").agg(
        F.max("home_team").alias("home_team"),
        F.max("away_team").alias("away_team"),
        F.max("commence_time_utc").alias("commence_time_utc"),
    )


def map_events(events: DataFrame, teams: DataFrame, games: DataFrame, loaded_at) -> DataFrame:
    """Team names to team ids, then teams and date to the game id."""
    home = teams.select(
        F.col("team_id").alias("home_team_id"), F.col("full_name").alias("home_team")
    )
    away = teams.select(
        F.col("team_id").alias("away_team_id"), F.col("full_name").alias("away_team")
    )
    # A few teams are written differently by the two sources. The join uses
    # the balldontlie spelling; the event keeps the name it came with.
    aliases = F.create_map(*[F.lit(text) for pair in TEAM_ALIASES.items() for text in pair])
    home = home.withColumnRenamed("home_team", "home_join")
    away = away.withColumnRenamed("away_team", "away_join")
    with_teams = (
        events.withColumn(
            "home_join", F.coalesce(F.try_element_at(aliases, F.col("home_team")), "home_team")
        )
        .withColumn(
            "away_join", F.coalesce(F.try_element_at(aliases, F.col("away_team")), "away_team")
        )
        .join(home, "home_join", "left")
        .join(away, "away_join", "left")
        .withColumn(
            "game_date", F.to_date(F.from_utc_timestamp("commence_time_utc", GAME_TIMEZONE))
        )
    )
    schedule = games.select(
        "game_id",
        F.col("home_team_id").alias("g_home"),
        F.col("visitor_team_id").alias("g_away"),
        F.col("game_date").alias("g_date"),
    )
    same_game = (
        (F.col("home_team_id") == F.col("g_home"))
        & (F.col("away_team_id") == F.col("g_away"))
        & (F.col("game_date") == F.col("g_date"))
    )
    matched = with_teams.join(schedule, same_game, "left")
    # Two games between the same teams on one date does not happen. If it
    # ever does, take the lower id so the result does not change run to run.
    return matched.groupBy("event_id").agg(
        F.min("game_id").alias("game_id"),
        F.max("home_team_id").alias("home_team_id"),
        F.max("away_team_id").alias("away_team_id"),
        F.max("home_team").alias("home_team"),
        F.max("away_team").alias("away_team"),
        F.max("commence_time_utc").alias("commence_time_utc"),
        F.max("game_date").alias("game_date"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
    )


def map_players(
    prop_lines: DataFrame, event_map: DataFrame, player_games: DataFrame, loaded_at
) -> DataFrame:
    names = (
        prop_lines.select("event_id", "player_name")
        .distinct()
        .withColumn("plain_key", name_key_udf("player_name"))
        .withColumn("match_key", player_key_udf("player_name"))
        .join(event_map.select("event_id", "home_team_id", "away_team_id"), "event_id", "left")
    )
    # Every balldontlie player with every team he has a box score row for.
    known = (
        player_games.select("player_id", "player_first_name", "player_last_name", "team_id")
        .distinct()
        .withColumn(
            "match_key",
            name_key_udf(F.concat_ws(" ", "player_first_name", "player_last_name")),
        )
        .select("match_key", "player_id", "team_id")
    )
    on_a_team_in_event = F.coalesce(
        (F.col("team_id") == F.col("home_team_id")) | (F.col("team_id") == F.col("away_team_id")),
        F.lit(False),
    )
    one_name = ["event_id", "player_name", "plain_key", "match_key"]
    candidates = (
        names.join(known, "match_key", "left")
        .groupBy(*one_name, "player_id")
        .agg(F.max(on_a_team_in_event).alias("on_team"))
    )
    summary = candidates.groupBy(*one_name).agg(
        F.count("player_id").alias("candidates"),
        F.sum(F.col("on_team").cast("int")).alias("on_team_count"),
        F.max("player_id").alias("only_candidate"),
        F.max(F.when(F.col("on_team"), F.col("player_id"))).alias("on_team_candidate"),
    )
    one_candidate = F.col("candidates") == 1
    one_on_team = F.col("on_team_count") == 1
    used_alias = F.col("plain_key") != F.col("match_key")
    return summary.select(
        "event_id",
        "player_name",
        F.when(one_candidate, F.col("only_candidate"))
        .when(one_on_team, F.col("on_team_candidate"))
        .alias("player_id"),
        F.when(F.col("candidates") == 0, "unmatched")
        .when(one_candidate & used_alias, "alias")
        .when(one_candidate, "name")
        .when(one_on_team, "name_and_team")
        .otherwise("ambiguous")
        .alias("match_method"),
        F.when(one_candidate | one_on_team, F.col("on_team_count") >= 1).alias(
            "played_for_a_team_in_event"
        ),
        F.col("candidates").cast("int").alias("candidates"),
        F.lit(loaded_at).cast("timestamp").alias("loaded_at"),
    )


def unmatched_names(spark: SparkSession) -> list[tuple[str, str]]:
    """Distinct (name, reason) with no player id, for the log."""
    rows = spark.sql(
        f"""
        SELECT DISTINCT player_name, match_method FROM {PLAYER_MAP_TABLE}
        WHERE player_id IS NULL ORDER BY 1
        """
    ).collect()
    return [(row["player_name"], row["match_method"]) for row in rows]


def run(spark: SparkSession) -> dict:
    """Rebuild both lookups from the Silver tables. Returns counts."""
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.silver")
    spark.sql(CREATE_EVENT_MAP)
    spark.sql(CREATE_PLAYER_MAP)
    loaded_at = datetime.now(UTC).replace(tzinfo=None)

    game_lines, prop_lines = spark.table(GAME_LINE_TABLE), spark.table(PROP_LINE_TABLE)
    events = odds_events(game_lines, prop_lines)
    event_map = map_events(events, spark.table(TEAM_TABLE), spark.table(GAME_TABLE), loaded_at)
    upsert(spark, EVENT_MAP_TABLE, ["event_id"], event_map)

    player_map = map_players(
        prop_lines, spark.table(EVENT_MAP_TABLE), spark.table(PLAYER_GAME_TABLE), loaded_at
    )
    upsert(spark, PLAYER_MAP_TABLE, ["event_id", "player_name"], player_map)

    counts = spark.sql(
        f"""
        SELECT
            (SELECT count(*) FROM {EVENT_MAP_TABLE}) AS events,
            (SELECT count(*) FROM {EVENT_MAP_TABLE} WHERE game_id IS NULL) AS events_without_game,
            (SELECT count(*) FROM {EVENT_MAP_TABLE}
              WHERE home_team_id IS NULL OR away_team_id IS NULL) AS events_without_teams,
            (SELECT count(DISTINCT player_name) FROM {PLAYER_MAP_TABLE}) AS names,
            (SELECT count(DISTINCT player_name) FROM {PLAYER_MAP_TABLE}
              WHERE player_id IS NULL) AS names_without_player
        """
    ).collect()[0]
    return counts.asDict()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--max-unmatched-share",
        type=float,
        default=0.05,
        help="fail if more than this share of player names has no player id",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()

    spark = build_spark(app_name="silver_odds_names")
    try:
        counts = run(spark)
        log.info("counts: %s", counts)
        for name, reason in unmatched_names(spark):
            log.warning("no player id for %r (%s)", name, reason)
    finally:
        spark.stop()

    if counts["events_without_teams"]:
        raise SystemExit(f"{counts['events_without_teams']} events have a team name with no id")
    share = counts["names_without_player"] / counts["names"] if counts["names"] else 0.0
    if share > args.max_unmatched_share:
        raise SystemExit(
            f"{share:.1%} of player names have no player id "
            f"(limit {args.max_unmatched_share:.1%}); add aliases in transform/names.py"
        )


if __name__ == "__main__":
    main()
