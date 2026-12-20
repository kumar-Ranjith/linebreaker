"""Pull of NBA sportsbook lines from The Odds API, once per game.

What one run does, in order:

1. Lists upcoming NBA games (free call).
2. Picks the games that tip off inside the pull window and have not been
   pulled before. If there are none, it stops without spending credits.
   With ``--trigger-minutes`` it also stops unless one of those games tips
   within that many minutes.
3. Pulls moneyline, spread and total for those games in one call (3 credits).
4. Pulls the moneyline for the same games from the exchanges region, which
   includes the prediction markets Kalshi and Polymarket (1 credit).
5. Pulls player points props for each of those games (1 credit per game).

A call costs one credit per market per region, which is why the exchanges call
asks for the moneyline only.

Every response is saved unchanged as raw JSON under
``<out>/date=YYYY-MM-DD/`` where the date is the UTC date of the pull.

Credit safety: every response carries the remaining credit balance in its
headers. Before each paid call the script compares that balance with a floor
and stops cleanly if the balance is below it. A clean stop exits with code 0
so the files already saved still get committed.

Why the trigger exists: the script is started every half hour, and each paid
run costs 4 credits before any props. The trigger makes a run wait until a
game is close to tip, then the window takes every game of the next few hours
in the same run. Lines are saved close to tip without paying for a run at
every tip time.

Run it by hand:

    python -m ingest.odds_pull --out raw/odds --window-hours 24

The scheduled job runs:

    python -m ingest.odds_pull --out raw/odds --window-hours 4 --trigger-minutes 90
"""

import argparse
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE_URL = "https://api.the-odds-api.com/v4/sports/basketball_nba"
GAME_MARKETS = "h2h,spreads,totals"
PROP_MARKETS = "player_points"
REGION = "us"
EXCHANGE_REGION = "us_ex"  # exchanges and prediction markets
EXCHANGE_MARKETS = "h2h"
DEFAULT_CREDIT_FLOOR = 60

log = logging.getLogger("odds_pull")


class CreditFloorReached(Exception):
    """Raised when the remaining credit balance is below the floor."""


class OddsApiError(Exception):
    """A failed call. The message never contains the request URL or the key."""


@dataclass
class RunSummary:
    status: str = "ok"  # ok, nothing_to_pull, or stopped_at_floor
    credits_remaining: int | None = None
    credits_spent: int = 0
    events_pulled: list[str] = field(default_factory=list)
    events_missed: list[str] = field(default_factory=list)
    files_written: list[Path] = field(default_factory=list)


class OddsClient:
    """Thin wrapper around the API that tracks the credit balance."""

    def __init__(self, api_key: str, credit_floor: int, session=None):
        self.api_key = api_key
        self.credit_floor = credit_floor
        self.session = session or requests.Session()
        self.remaining: int | None = None
        self.spent = 0

    def get(self, name: str, path: str, params: dict | None = None, paid: bool = True) -> str:
        """Make one call and return the raw response body as text."""
        if paid and self.remaining is not None and self.remaining < self.credit_floor:
            raise CreditFloorReached(f"{self.remaining} credits left, floor is {self.credit_floor}")

        try:
            response = self.session.get(
                f"{BASE_URL}{path}",
                params={**(params or {}), "apiKey": self.api_key},
                timeout=30,
            )
        except requests.RequestException as error:
            # requests puts the full URL, key included, in its error text.
            # Raise our own error with only the error type.
            raise OddsApiError(f"{name}: request failed ({type(error).__name__})") from None

        cost = _to_int(response.headers.get("x-requests-last")) or 0
        remaining = _to_int(response.headers.get("x-requests-remaining"))
        if remaining is not None:
            self.remaining = remaining
        self.spent += cost
        log.info(
            "%s: http=%s cost=%s remaining=%s", name, response.status_code, cost, self.remaining
        )

        if response.status_code != 200:
            raise OddsApiError(f"{name}: HTTP {response.status_code}")
        return response.text


def _to_int(value: str | None) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def already_pulled(out_root: Path, event_id: str) -> bool:
    """True if a props file for this game exists under any date folder."""
    return any(out_root.glob(f"date=*/player_points_{event_id}_*.json"))


def run(
    client: OddsClient,
    out_root: Path,
    window_hours: float,
    now: datetime | None = None,
    trigger_minutes: float | None = None,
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
        summary.credits_remaining = client.remaining
        summary.credits_spent = client.spent
        log.info(
            "done: status=%s pulled=%d missed=%d spent=%d remaining=%s",
            status,
            len(summary.events_pulled),
            len(summary.events_missed),
            client.spent,
            client.remaining,
        )
        return summary

    # 1. Upcoming games. This call is free and also tells us the balance.
    events_body = client.get("events", "/events", paid=False)
    events = json.loads(events_body)

    # 2. Choose games inside the window that have no props file yet.
    window_end = now + timedelta(hours=window_hours)
    to_pull = []
    for event in events:
        tip = _parse_time(event["commence_time"])
        if already_pulled(out_root, event["id"]):
            continue
        if tip <= now:
            # Already started and never pulled: the pregame line is gone.
            summary.events_missed.append(event["id"])
            log.warning("missed pregame line: %s at %s", event["away_team"], event["home_team"])
        elif tip <= window_end:
            to_pull.append(event)

    if not to_pull:
        return finish("nothing_to_pull")

    # With a trigger, wait until one of those games is close to tip. A later
    # run then pulls the whole window at once.
    if trigger_minutes is not None:
        first_tip = min(_parse_time(event["commence_time"]) for event in to_pull)
        if first_tip > now + timedelta(minutes=trigger_minutes):
            log.info("waiting: next tip is %s", first_tip.isoformat())
            return finish("nothing_to_pull")

    save(f"events_{stamp}.json", events_body)
    event_ids = [event["id"] for event in to_pull]

    try:
        # 3. Game lines for the chosen games, one call.
        game_body = client.get(
            "game_odds",
            "/odds",
            {
                "regions": REGION,
                "markets": GAME_MARKETS,
                "oddsFormat": "american",
                "eventIds": ",".join(event_ids),
            },
        )
        save(f"game_odds_{stamp}.json", game_body)

        # 4. Moneyline from the exchanges region for the same games, one call.
        exchange_body = client.get(
            "exchange_odds",
            "/odds",
            {
                "regions": EXCHANGE_REGION,
                "markets": EXCHANGE_MARKETS,
                "oddsFormat": "american",
                "eventIds": ",".join(event_ids),
            },
        )
        save(f"exchange_odds_{stamp}.json", exchange_body)

        # 5. Points props, one call per game.
        for event_id in event_ids:
            props_body = client.get(
                f"player_points {event_id}",
                f"/events/{event_id}/odds",
                {"regions": REGION, "markets": PROP_MARKETS, "oddsFormat": "american"},
            )
            save(f"player_points_{event_id}_{stamp}.json", props_body)
            summary.events_pulled.append(event_id)
    except CreditFloorReached as stop:
        log.warning("stopping: %s", stop)
        return finish("stopped_at_floor")

    return finish("ok")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path("raw/odds"), help="output folder")
    parser.add_argument(
        "--window-hours",
        type=float,
        default=24,
        help="pull games that tip off within this many hours from now",
    )
    parser.add_argument(
        "--trigger-minutes",
        type=float,
        default=None,
        help="only pull when a game not yet pulled tips within this many minutes",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ODDS_API_KEY is not set")
    floor = int(os.environ.get("ODDS_CREDIT_FLOOR") or DEFAULT_CREDIT_FLOOR)

    try:
        run(
            OddsClient(api_key, floor),
            args.out,
            args.window_hours,
            trigger_minutes=args.trigger_minutes,
        )
    except OddsApiError as error:
        raise SystemExit(f"odds pull failed: {error}") from None


if __name__ == "__main__":
    main()
