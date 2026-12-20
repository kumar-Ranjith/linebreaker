"""Save a snapshot of the current NBA injury report from the balldontlie API.

The injury report only shows the present. Past reports cannot be pulled
later, so each run saves what the report said at that moment. A model may
only use snapshots taken before the game it is predicting.

Output, gzipped raw JSON, dated by the UTC time of the pull:

    <out>/injuries/date=YYYY-MM-DD/injuries_HHMMSSZ_p001.json.gz

Run it by hand:

    python -m ingest.bdl_injuries_pull --out raw/bdl
"""

import argparse
import gzip
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from ingest.bdl_client import DEFAULT_SECONDS_BETWEEN_CALLS, BdlApiError, BdlClient

log = logging.getLogger("bdl_injuries_pull")


def run(client: BdlClient, out_root: Path, now: datetime | None = None) -> list[Path]:
    now = now or datetime.now(UTC)
    # Fetch every page first, so a failed call leaves no partial snapshot.
    pages = client.get_all_pages("injuries", "/v1/player_injuries", {"per_page": 100})

    day_dir = out_root / "injuries" / f"date={now:%Y-%m-%d}"
    day_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for number, body in enumerate(pages, start=1):
        path = day_dir / f"injuries_{now:%H%M%SZ}_p{number:03d}.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write(body)
        written.append(path)

    rows = sum(len(json.loads(body)["data"]) for body in pages)
    log.info("done: injury_rows=%d pages=%d", rows, len(pages))
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path("raw/bdl"), help="output folder")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    api_key = os.environ.get("BALLDONTLIE_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("BALLDONTLIE_API_KEY is not set")
    wait = float(os.environ.get("BDL_SECONDS_BETWEEN_CALLS") or DEFAULT_SECONDS_BETWEEN_CALLS)

    try:
        run(BdlClient(api_key, wait), args.out)
    except BdlApiError as error:
        raise SystemExit(f"balldontlie injuries pull failed: {error}") from None


if __name__ == "__main__":
    main()
