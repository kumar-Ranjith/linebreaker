"""Daily pull of sportsbook lines from the balldontlie API.

What one run does, in order:

1. Lists today's and tomorrow's NBA games (US Eastern dates).
2. Picks the games that tip off inside the pull window and have not been
   pulled before. If there are none, it stops.
3. Pulls game odds (moneyline, spread, total) for those dates.
4. Pulls player props for each chosen game, following pagination.

Every response is saved unchanged as raw JSON under
``<out>/date=YYYY-MM-DD/`` where the date is the UTC date of the pull.

The API allows a fixed number of requests per minute, so the script waits
between calls. Set BDL_SECONDS_BETWEEN_CALLS to match the account tier.

Run it by hand:

    python -m ingest.bdl_lines_pull --out raw/bdl --window-hours 24
"""

import argparse
import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv

BASE_URL = "https://api.balldontlie.io"
EASTERN = ZoneInfo("America/New_York")
DEFAULT_SECONDS_BETWEEN_CALLS = 13.0  # 5 requests per minute, with margin
MAX_PAGES_PER_GAME = 50

log = logging.getLogger("bdl_lines_pull")


class BdlApiError(Exception):
    """A failed call. The message never contains the key."""


@dataclass
class RunSummary:
    status: str = "ok"  # ok or nothing_to_pull
    calls: int = 0
    games_pulled: list[int] = field(default_factory=list)
    files_written: list[Path] = field(default_factory=list)


class BdlClient:
    """Thin wrapper that sends the key and spaces calls out."""

    def __init__(self, api_key: str, seconds_between_calls: float, session=None, sleep=time.sleep):
        self.api_key = api_key
        self.seconds_between_calls = seconds_between_calls
        self.session = session or requests.Session()
        self.sleep = sleep
        self.calls = 0

    def get(self, name: str, path: str, params: dict | None = None) -> str:
        """Make one call and return the raw response body as text."""
        if self.calls > 0:
            self.sleep(self.seconds_between_calls)
        self.calls += 1

        try:
            response = self.session.get(
                f"{BASE_URL}{path}",
                params=params or {},
                headers={"Authorization": self.api_key},
                timeout=60,
            )
        except requests.RequestException as error:
            raise BdlApiError(f"{name}: request failed ({type(error).__name__})") from None

        log.info("%s: http=%s", name, response.status_code)
        if response.status_code != 200:
            raise BdlApiError(f"{name}: HTTP {response.status_code}")
        return response.text


def already_pulled(out_root: Path, game_id: int) -> bool:
    """True if a props file for this game exists under any date folder."""
    return any(out_root.glob(f"date=*/player_props_{game_id}_*.json"))


def run(
    client: BdlClient,
    out_root: Path,
    window_hours: float,
    now: datetime | None = None,
) -> RunSummary:
    now = now or datetime.now(UTC)
    stamp = now.strftime("%H%M%SZ")
    day_dir = out_root / f"date={now:%Y-%m-%d}"
    summary = RunSummary()

    def save(filename: str, body: str) -> None:
        day_dir.mkdir(parents=True, exist_ok=True)
        path = day_dir / filename
        path.write_text(body)
        summary.files_written.append(path)

    def finish(status: str) -> RunSummary:
        summary.status = status
        summary.calls = client.calls
        log.info(
            "done: status=%s games=%d calls=%d", status, len(summary.games_pulled), client.calls
        )
        return summary

    # 1. Games are listed by their US Eastern date. A late game can fall on
    #    the next UTC day, so ask for today and tomorrow.
    eastern_today = now.astimezone(EASTERN).date()
    dates = [str(eastern_today), str(eastern_today + timedelta(days=1))]
    games_body = client.get("games", "/v1/games", {"dates[]": dates, "per_page": 100})
    games = json.loads(games_body)["data"]

    # 2. Choose games inside the window that have no props file yet.
    window_end = now + timedelta(hours=window_hours)
    to_pull = []
    for game in games:
        if not game.get("datetime"):
            log.warning("game %s has no tip time, skipping", game["id"])
            continue
        tip = datetime.fromisoformat(game["datetime"].replace("Z", "+00:00"))
        if now < tip <= window_end and not already_pulled(out_root, game["id"]):
            to_pull.append(game)

    if not to_pull:
        return finish("nothing_to_pull")

    save(f"games_{stamp}.json", games_body)

    # 3. Game odds for the dates of the chosen games.
    odds_dates = sorted({game["date"][:10] for game in to_pull})
    odds_body = client.get("game_odds", "/v2/odds", {"dates[]": odds_dates, "per_page": 100})
    save(f"game_odds_{stamp}.json", odds_body)

    # 4. Player props, one game at a time. A response with a next_cursor has
    #    more pages; keep the same filters and pass the cursor back.
    for game in to_pull:
        game_id = game["id"]
        cursor = None
        for page in range(1, MAX_PAGES_PER_GAME + 1):
            params = {"game_id": game_id}
            if cursor is not None:
                params["cursor"] = cursor
            body = client.get(f"player_props {game_id} p{page}", "/v2/odds/player_props", params)
            save(f"player_props_{game_id}_{stamp}_p{page}.json", body)
            cursor = (json.loads(body).get("meta") or {}).get("next_cursor")
            if cursor is None:
                break
        summary.games_pulled.append(game_id)

    return finish("ok")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path("raw/bdl"), help="output folder")
    parser.add_argument(
        "--window-hours",
        type=float,
        default=24,
        help="pull games that tip off within this many hours from now",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    api_key = os.environ.get("BALLDONTLIE_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("BALLDONTLIE_API_KEY is not set")
    wait = float(os.environ.get("BDL_SECONDS_BETWEEN_CALLS") or DEFAULT_SECONDS_BETWEEN_CALLS)

    try:
        run(BdlClient(api_key, wait), args.out, args.window_hours)
    except BdlApiError as error:
        raise SystemExit(f"balldontlie pull failed: {error}") from None


if __name__ == "__main__":
    main()
