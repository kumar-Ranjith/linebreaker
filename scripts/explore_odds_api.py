"""Stage 1, steps 2 to 4: three exploratory calls to The Odds API.

Makes one call to each endpoint the daily pull will use, saves the raw JSON
under data/bronze/odds/explore/ (ignored by git), and prints what each call
cost in credits. Run once by hand:

    python scripts/explore_odds_api.py
"""

import os
from datetime import UTC, datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE_URL = "https://api.the-odds-api.com/v4/sports/basketball_nba"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "bronze" / "odds" / "explore"


def call(name: str, url: str, params: dict, api_key: str) -> list | dict:
    """Make one GET call, save the raw body, and print the credit headers."""
    response = requests.get(url, params={**params, "apiKey": api_key}, timeout=30)
    # The API reports credit usage in response headers on every call.
    cost = response.headers.get("x-requests-last")
    used = response.headers.get("x-requests-used")
    remaining = response.headers.get("x-requests-remaining")
    print(f"{name}: http={response.status_code} cost={cost} used={used} remaining={remaining}")
    response.raise_for_status()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{name}.json").write_text(response.text)
    return response.json()


def main() -> None:
    load_dotenv()
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ODDS_API_KEY is empty. Add it to .env first.")

    # Step 2: list of upcoming NBA games.
    events = call("events", f"{BASE_URL}/events", {}, api_key)
    now = datetime.now(UTC)
    upcoming = [
        e for e in events if datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")) > now
    ]
    print(f"  events returned: {len(events)}, not yet started: {len(upcoming)}")
    for e in upcoming[:15]:
        print(f"  {e['commence_time']}  {e['away_team']} at {e['home_team']}")

    # Step 3: moneyline, spread and total for every game, in one call.
    game_odds = call(
        "game_odds",
        f"{BASE_URL}/odds",
        {"regions": "us", "markets": "h2h,spreads,totals", "oddsFormat": "american"},
        api_key,
    )
    books = {b["key"] for g in game_odds for b in g["bookmakers"]}
    print(f"  games with odds: {len(game_odds)}, books: {sorted(books)}")

    # Step 4: player points props for one game that has not started.
    if not upcoming:
        print("  no upcoming game, skipping the props call")
        return
    event = upcoming[0]
    props = call(
        "event_player_points",
        f"{BASE_URL}/events/{event['id']}/odds",
        {"regions": "us", "markets": "player_points", "oddsFormat": "american"},
        api_key,
    )
    prop_books = props.get("bookmakers", [])
    players = {
        outcome.get("description")
        for book in prop_books
        for market in book["markets"]
        for outcome in market["outcomes"]
    }
    print(
        f"  props for {event['away_team']} at {event['home_team']}: "
        f"books={len(prop_books)}, players={len(players)}"
    )


if __name__ == "__main__":
    main()
