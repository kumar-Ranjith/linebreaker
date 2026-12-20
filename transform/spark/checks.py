"""Nightly checks on the Silver tables. Fails loudly instead of loading bad data quietly.

Each check is one SQL query that counts rows breaking a rule. Zero is a pass.
The job prints every result and exits with an error if any count is above
zero, which fails the workflow run and sends a notification.

The rules are things the transforms are meant to guarantee (one row per key)
and things that would silently damage a model if the source changed (a player
who played but has no points).

Run it:

    python -m transform.spark.checks
"""

import argparse
import logging
from dataclasses import dataclass

from dotenv import load_dotenv
from pyspark.sql import SparkSession

from transform.spark.session import build_spark

log = logging.getLogger("silver.checks")


@dataclass
class Check:
    name: str
    tables: tuple[str, ...]  # skipped if any of these does not exist yet
    sql: str  # returns one number: how many rows break the rule


def _duplicate_keys(table: str, key: str) -> Check:
    return Check(
        f"{table}: one row per ({key})",
        (table,),
        f"""SELECT count(*) FROM (
            SELECT 1 FROM lake.silver.{table} GROUP BY {key} HAVING count(*) > 1)""",
    )


CHECKS = [
    _duplicate_keys("player_game", "player_id, game_id"),
    _duplicate_keys("game", "game_id"),
    _duplicate_keys("team", "team_id"),
    _duplicate_keys("team_game", "team_id, game_id"),
    _duplicate_keys("injury_snapshot", "player_id, snapshot_ts"),
    _duplicate_keys("odds_game_line", "event_id, book_key, market_key, outcome_name, snapshot_ts"),
    _duplicate_keys(
        "odds_prop_line", "event_id, book_key, market_key, player_name, line, snapshot_ts"
    ),
    _duplicate_keys("odds_event_map", "event_id"),
    _duplicate_keys("odds_player_map", "event_id, player_name"),
    Check(
        "player_game: a player who played has points, rebounds and assists",
        ("player_game",),
        """SELECT count(*) FROM lake.silver.player_game
           WHERE played AND (pts IS NULL OR reb IS NULL OR ast IS NULL)""",
    ),
    Check(
        "player_game: minutes are between 0 and 100",
        ("player_game",),
        """SELECT count(*) FROM lake.silver.player_game
           WHERE minutes IS NULL OR minutes < 0 OR minutes > 100""",
    ),
    Check(
        "player_game: every row has a date, a team and a side",
        ("player_game",),
        """SELECT count(*) FROM lake.silver.player_game
           WHERE game_date IS NULL OR team_id IS NULL OR is_home IS NULL""",
    ),
    Check(
        "game: a final game has both scores and a date",
        ("game",),
        """SELECT count(*) FROM lake.silver.game
           WHERE is_final AND (home_score IS NULL OR visitor_score IS NULL OR game_date IS NULL)""",
    ),
    Check(
        "player_game: every game is in the game table",
        ("player_game", "game"),
        """SELECT count(DISTINCT p.game_id) FROM lake.silver.player_game p
           LEFT ANTI JOIN lake.silver.game g ON p.game_id = g.game_id""",
    ),
    Check(
        "team_game: two teams per game",
        ("team_game",),
        """SELECT count(*) FROM (SELECT 1 FROM lake.silver.team_game
           GROUP BY game_id HAVING count(*) <> 2)""",
    ),
    Check(
        "team_game: summed player points equal the final score",
        ("team_game", "game"),
        """SELECT count(*) FROM lake.silver.team_game t
           JOIN lake.silver.game g ON t.game_id = g.game_id
           WHERE g.is_final
             AND NOT (t.pts <=> CASE WHEN t.is_home THEN g.home_score ELSE g.visitor_score END)""",
    ),
    Check(
        "odds_prop_line: one main line per player, book, market and snapshot",
        ("odds_prop_line",),
        """SELECT count(*) FROM (SELECT 1 FROM lake.silver.odds_prop_line
           GROUP BY event_id, book_key, market_key, player_name, snapshot_ts
           HAVING sum(CAST(is_main_line AS INT)) <> 1)""",
    ),
    Check(
        "odds_game_line: every price is real American odds",
        ("odds_game_line",),
        """SELECT count(*) FROM lake.silver.odds_game_line
           WHERE price IS NULL OR (price > -100 AND price < 100)""",
    ),
    Check(
        "odds_game_line: a line is saved before its game tips off",
        ("odds_game_line",),
        """SELECT count(*) FROM lake.silver.odds_game_line
           WHERE snapshot_ts >= commence_time_utc""",
    ),
    Check(
        "odds_event_map: every team name has a team id",
        ("odds_event_map",),
        """SELECT count(*) FROM lake.silver.odds_event_map
           WHERE home_team_id IS NULL OR away_team_id IS NULL""",
    ),
]


def run_checks(spark: SparkSession, checks: list[Check] = CHECKS) -> list[tuple[str, int | None]]:
    """Run every check. Returns (name, rows breaking the rule), or None for
    the count when a table the check needs has not been created yet."""
    results = []
    for check in checks:
        if not all(spark.catalog.tableExists(f"lake.silver.{table}") for table in check.tables):
            results.append((check.name, None))
            continue
        results.append((check.name, int(spark.sql(check.sql).collect()[0][0])))
    return results


def main() -> None:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()

    spark = build_spark(app_name="silver_checks")
    try:
        results = run_checks(spark)
    finally:
        spark.stop()

    for name, bad in results:
        if bad is None:
            log.info("SKIP  %s (table not built yet)", name)
        elif bad == 0:
            log.info("PASS  %s", name)
        else:
            log.error("FAIL  %s: %d", name, bad)
    failed = [name for name, bad in results if bad]
    if failed:
        raise SystemExit(f"{len(failed)} Silver checks failed")


if __name__ == "__main__":
    main()
