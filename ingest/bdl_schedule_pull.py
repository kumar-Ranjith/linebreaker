"""Save the list of upcoming NBA games from the balldontlie API.

The stats pull only saves a date once every game on it is final, so a game
that has not been played yet is in no other file. This pull saves today's
games and the next few days', with their tip times, so that a prediction or
a saved line can be tied to a game before it is played.

Dates are US Eastern, the way the NBA lists games. Output, gzipped raw JSON,
dated by the UTC time of the pull:

    <out>/schedule/date=YYYY-MM-DD/games_HHMMSSZ_p001.json.gz

Run it by hand:

    python -m ingest.bdl_schedule_pull --out raw/bdl --days-ahead 3
"""

import argparse
import gzip
import json
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from ingest.bdl_client import DEFAULT_SECONDS_BETWEEN_CALLS, BdlApiError, BdlClient

EASTERN = ZoneInfo("America/New_York")

log = logging.getLogger("bdl_schedule_pull")


def run(
    client: BdlClient, out_root: Path, days_ahead: int = 3, now: datetime | None = None
) -> list[Path]:
    """Save games from today (US Eastern) through ``days_ahead`` days in all."""
    now = now or datetime.now(UTC)
    first = now.astimezone(EASTERN).date()
    last = first + timedelta(days=days_ahead - 1)
    # Fetch every page first, so a failed call leaves no partial list.
    pages = client.get_all_pages(
        "schedule",
        "/v1/games",
        {"start_date": str(first), "end_date": str(last), "per_page": 100},
    )

    day_dir = out_root / "schedule" / f"date={now:%Y-%m-%d}"
    day_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for number, body in enumerate(pages, start=1):
        path = day_dir / f"games_{now:%H%M%SZ}_p{number:03d}.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write(body)
        written.append(path)

    games = sum(len(json.loads(body)["data"]) for body in pages)
    log.info("done: games=%d from=%s to=%s pages=%d", games, first, last, len(pages))
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path("raw/bdl"), help="output folder")
    parser.add_argument("--days-ahead", type=int, default=3, help="days to cover, from today")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    api_key = os.environ.get("BALLDONTLIE_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("BALLDONTLIE_API_KEY is not set")
    wait = float(os.environ.get("BDL_SECONDS_BETWEEN_CALLS") or DEFAULT_SECONDS_BETWEEN_CALLS)

    try:
        run(BdlClient(api_key, wait), args.out, args.days_ahead)
    except BdlApiError as error:
        raise SystemExit(f"balldontlie schedule pull failed: {error}") from None


if __name__ == "__main__":
    main()
