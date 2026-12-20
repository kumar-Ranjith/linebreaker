"""Backfill past seasons of player game stats from balldontlie, a bit each night.

A whole season is too many calls for one run on a slow rate limit, so this
script works to a time budget and picks up where it left off:

1. For each season asked for, it gets the list of dates that had a game. The
   list is saved under ``<out>/backfill/`` so later runs do not ask again.
2. It pulls each date that is not done yet with the same code as the nightly
   stats pull, newest season first, oldest date first within a season.
3. Before starting a date it checks the clock. Once the budget is used it
   stops cleanly. A date is only marked done after every page is saved, so a
   stop or a failure never leaves a half-finished date.

When every date of every season is done, a run makes no calls at all.

Run it:

    python -m ingest.bdl_backfill --out raw/bdl --seasons 2025 2024 2023 --max-minutes 40
"""

import argparse
import gzip
import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from dotenv import load_dotenv

from ingest.bdl_client import DEFAULT_SECONDS_BETWEEN_CALLS, BdlApiError, BdlClient
from ingest.bdl_stats_pull import is_done, pull_date

log = logging.getLogger("bdl_backfill")


@dataclass
class BackfillSummary:
    status: str = "complete"  # complete, or out_of_time
    pulled: list[str] = field(default_factory=list)
    not_final: list[str] = field(default_factory=list)
    remaining: int = 0
    stat_rows: int = 0


def season_file(out_root: Path, season: int) -> Path:
    return out_root / "backfill" / f"season={season}.json.gz"


def season_dates(client: BdlClient, out_root: Path, season: int, now: datetime) -> list[date]:
    """Every date in a season that had a game, from the saved list or the API."""
    path = season_file(out_root, season)
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return [date.fromisoformat(day) for day in json.load(handle)["dates"]]

    pages = client.get_all_pages(
        f"games season {season}", "/v1/games", {"seasons[]": season, "per_page": 100}
    )
    games = [game for body in pages for game in json.loads(body)["data"]]
    days = sorted({game["date"][:10] for game in games if game.get("date")})
    record = {
        "season": season,
        "games": len(games),
        "dates": days,
        "listed_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    # Written to a temp name first, so a stop part way never leaves a list
    # that looks complete but is not.
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with gzip.open(temp, "wt", encoding="utf-8") as handle:
        json.dump(record, handle)
    temp.rename(path)
    log.info("season %d: listed %d games on %d dates", season, len(games), len(days))
    return [date.fromisoformat(day) for day in days]


def run(
    client: BdlClient,
    out_root: Path,
    seasons: list[int],
    max_minutes: float,
    now: datetime | None = None,
    clock=time.monotonic,
) -> BackfillSummary:
    now = now or datetime.now(UTC)
    started = clock()
    summary = BackfillSummary()

    def out_of_time() -> bool:
        return (clock() - started) / 60 >= max_minutes

    for season in seasons:
        if out_of_time():
            summary.status = "out_of_time"
            # The dates of this season are unknown until it is listed.
            log.info("season %d: not started, out of time", season)
            continue
        pending = [
            day for day in season_dates(client, out_root, season, now) if not is_done(out_root, day)
        ]
        for position, game_date in enumerate(pending):
            if out_of_time():
                summary.status = "out_of_time"
                summary.remaining += len(pending) - position
                break
            record = pull_date(client, out_root, game_date, now)
            if record is None:
                summary.not_final.append(str(game_date))
            else:
                summary.pulled.append(str(game_date))
                summary.stat_rows += record["stat_rows"]
        log.info("season %d: %d dates still to pull", season, summary.remaining)

    log.info(
        "done: status=%s pulled=%d not_final=%d remaining=%d stat_rows=%d calls=%d",
        summary.status,
        len(summary.pulled),
        len(summary.not_final),
        summary.remaining,
        summary.stat_rows,
        client.calls,
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path("raw/bdl"), help="output folder")
    parser.add_argument(
        "--seasons", type=int, nargs="+", required=True, help="season start years, in pull order"
    )
    parser.add_argument(
        "--max-minutes", type=float, default=40, help="stop starting new dates after this long"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    api_key = os.environ.get("BALLDONTLIE_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("BALLDONTLIE_API_KEY is not set")
    wait = float(os.environ.get("BDL_SECONDS_BETWEEN_CALLS") or DEFAULT_SECONDS_BETWEEN_CALLS)

    try:
        run(BdlClient(api_key, wait), args.out, args.seasons, args.max_minutes)
    except BdlApiError as error:
        raise SystemExit(f"balldontlie backfill failed: {error}") from None


if __name__ == "__main__":
    main()
