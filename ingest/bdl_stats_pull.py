"""Pull player game stats from the balldontlie API, one game date at a time.

For each date (US Eastern, the way the NBA lists games):

1. Lists that date's games.
2. If any game is not final yet, the date is skipped and tried again next run.
3. Pulls every player stat row for the date, following pagination.
4. Writes the files into a temporary folder, then renames it into place and
   adds a ``_SUCCESS`` file. A date with ``_SUCCESS`` is never pulled again.

Because the folder only appears under its final name after every page has
been saved, a run that fails part way never leaves a half-finished date that
looks complete.

Output layout, gzipped raw JSON:

    <out>/stats/game_date=YYYY-MM-DD/games.json.gz
    <out>/stats/game_date=YYYY-MM-DD/stats_p001.json.gz
    <out>/stats/game_date=YYYY-MM-DD/_SUCCESS

Nightly use pulls the last few days, which also fills any day that failed:

    python -m ingest.bdl_stats_pull --out raw/bdl --days-back 3

Backfill use:

    python -m ingest.bdl_stats_pull --out raw/bdl --start 2026-10-15 --end 2026-12-19
"""

import argparse
import gzip
import json
import logging
import os
import shutil
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from ingest.bdl_client import DEFAULT_SECONDS_BETWEEN_CALLS, BdlApiError, BdlClient

EASTERN = ZoneInfo("America/New_York")

log = logging.getLogger("bdl_stats_pull")


@dataclass
class RunSummary:
    done: list[str] = field(default_factory=list)  # dates pulled in this run
    skipped: list[str] = field(default_factory=list)  # already had _SUCCESS
    not_final: list[str] = field(default_factory=list)  # games still in progress
    stat_rows: int = 0


def date_dir(out_root: Path, game_date: date) -> Path:
    return out_root / "stats" / f"game_date={game_date}"


def is_done(out_root: Path, game_date: date) -> bool:
    return (date_dir(out_root, game_date) / "_SUCCESS").exists()


def write_gz(path: Path, body: str) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(body)


def pull_date(client: BdlClient, out_root: Path, game_date: date, now: datetime) -> dict | None:
    """Pull one date. Returns the success record, or None if games are not final."""
    day = str(game_date)
    games_body = client.get(f"games {day}", "/v1/games", {"dates[]": day, "per_page": 100})
    games = json.loads(games_body)["data"]

    # A postponed game will never be final on this date, so it does not block.
    unfinished = [g["id"] for g in games if g.get("status") != "Final" and not g.get("postponed")]
    if unfinished:
        log.info("%s: %d of %d games not final, skipping", day, len(unfinished), len(games))
        return None

    stat_pages = []
    if games:
        stat_pages = client.get_all_pages(
            f"stats {day}", "/v1/stats", {"dates[]": day, "per_page": 100}
        )
    rows = sum(len(json.loads(body)["data"]) for body in stat_pages)

    final_dir = date_dir(out_root, game_date)
    temp_dir = final_dir.with_name(final_dir.name + ".tmp")
    shutil.rmtree(temp_dir, ignore_errors=True)
    temp_dir.mkdir(parents=True)

    write_gz(temp_dir / "games.json.gz", games_body)
    for number, body in enumerate(stat_pages, start=1):
        write_gz(temp_dir / f"stats_p{number:03d}.json.gz", body)

    record = {
        "game_date": day,
        "games": len(games),
        "stat_rows": rows,
        "stat_pages": len(stat_pages),
        "pulled_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    shutil.rmtree(final_dir, ignore_errors=True)
    temp_dir.rename(final_dir)
    (final_dir / "_SUCCESS").write_text(json.dumps(record) + "\n")
    log.info("%s: games=%d stat_rows=%d", day, len(games), rows)
    return record


def run(
    client: BdlClient,
    out_root: Path,
    dates: list[date],
    now: datetime | None = None,
    force: bool = False,
) -> RunSummary:
    now = now or datetime.now(UTC)
    summary = RunSummary()
    for game_date in dates:
        if is_done(out_root, game_date) and not force:
            summary.skipped.append(str(game_date))
            continue
        record = pull_date(client, out_root, game_date, now)
        if record is None:
            summary.not_final.append(str(game_date))
        else:
            summary.done.append(str(game_date))
            summary.stat_rows += record["stat_rows"]
    log.info(
        "done: pulled=%d skipped=%d not_final=%d stat_rows=%d calls=%d",
        len(summary.done),
        len(summary.skipped),
        len(summary.not_final),
        summary.stat_rows,
        client.calls,
    )
    return summary


def date_range(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path("raw/bdl"), help="output folder")
    parser.add_argument("--days-back", type=int, default=3, help="pull the last N game dates")
    parser.add_argument("--start", type=date.fromisoformat, help="first date of a backfill")
    parser.add_argument("--end", type=date.fromisoformat, help="last date of a backfill")
    parser.add_argument("--force", action="store_true", help="pull dates again even if done")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    api_key = os.environ.get("BALLDONTLIE_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("BALLDONTLIE_API_KEY is not set")
    wait = float(os.environ.get("BDL_SECONDS_BETWEEN_CALLS") or DEFAULT_SECONDS_BETWEEN_CALLS)

    yesterday = datetime.now(EASTERN).date() - timedelta(days=1)
    if args.start:
        dates = date_range(args.start, args.end or yesterday)
    else:
        dates = date_range(yesterday - timedelta(days=args.days_back - 1), yesterday)

    try:
        run(BdlClient(api_key, wait), args.out, dates, force=args.force)
    except BdlApiError as error:
        raise SystemExit(f"balldontlie stats pull failed: {error}") from None


if __name__ == "__main__":
    main()
