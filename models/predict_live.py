"""Predict tonight's games before they start and save the predictions.

    python -m models.predict_live --warehouse warehouse/linebreaker.duckdb --out r2

Trains each model on every finished game in the warehouse, then predicts
the players in games that have not tipped off yet. The predictions are
saved with ``prediction_mode = live`` and the time they were made. Only a
prediction saved before tip-off counts as live; the warehouse checks that.

Run once a day, after the warehouse is built and before the first game.
"""

import argparse
import logging
import os
from datetime import UTC, datetime

import duckdb
import pandas as pd
from dotenv import load_dotenv

from models import backtest, dataset, store, team

log = logging.getLogger("predict_live")

COLUMNS = ["player_id", "game_id", "model", "predicted_value", "train_end_date"]


def live_predictions(frame: pd.DataFrame, market_key: str, now: datetime) -> pd.DataFrame:
    """Predictions for games that start after ``now``.

    Trained on the same rows a backtest scores: finished games the player
    played in. Predicted for every player offered for an upcoming game who
    has enough history for the baseline to exist.
    """
    baseline = dataset.baseline_column(market_key)
    train = dataset.scoreable(frame, market_key)
    starts_later = pd.to_datetime(frame["game_ts"], utc=True) > pd.Timestamp(now)
    upcoming = frame[~frame["is_final"] & starts_later & frame[baseline].notna()]
    if train.empty or upcoming.empty:
        return pd.DataFrame(columns=COLUMNS)

    predictions = backtest.fit_and_predict(
        train,
        upcoming,
        dataset.FEATURES,
        baseline,
        references={backtest.MEDIAN_BASELINE: dataset.median_baseline_column(market_key)},
    )
    out = []
    for name, values in predictions.items():
        block = upcoming[["player_id", "game_id"]].copy()
        block["model"] = name
        block["predicted_value"] = values
        block["train_end_date"] = train["game_date"].max()
        out.append(block)
    made = pd.concat(out, ignore_index=True)
    # A reference can be empty for a player (no median yet); a prediction cannot.
    return made[made["predicted_value"].notna()][COLUMNS]


def run(
    con: duckdb.DuckDBPyConnection,
    out_root: str | None,
    now: datetime,
    schema: str = "",
    markets: list[str] | None = None,
) -> dict[str, int]:
    """Predict every market. Returns the number of predictions saved per market."""
    saved = {}
    for market_key in markets or list(dataset.MARKETS):
        frame = dataset.load_frame(con, market_key, schema)
        predictions = live_predictions(frame, market_key, now)
        saved[market_key] = len(predictions)
        if out_root and len(predictions):
            records = store.to_records(predictions, "live", market_key, now)
            store.write(con, records, store.run_path(out_root, "live", market_key, now))
        games = predictions["game_id"].nunique() if len(predictions) else 0
        log.info("%s: %d live predictions for %d games", market_key, len(predictions), games)
    if markets is None:
        saved |= run_team(con, out_root, now, schema)
    return saved


def run_team(
    con: duckdb.DuckDBPyConnection, out_root: str | None, now: datetime, schema: str = ""
) -> dict[str, int]:
    """Predict the total, the margin and the winner of every upcoming game."""
    saved = {}
    frame = team.load_frame(con, schema)
    for market_key in team.MARKETS:
        predictions = team.live_predictions(frame, market_key, now)
        saved[market_key] = len(predictions)
        if out_root and len(predictions):
            records = store.to_records(predictions, "live", market_key, now)
            store.write(con, records, store.run_path(out_root, "live", market_key, now))
        games = predictions["game_id"].nunique() if len(predictions) else 0
        log.info("%s: %d live predictions for %d games", market_key, len(predictions), games)
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--warehouse", required=True, help="DuckDB warehouse file, or r2")
    parser.add_argument("--out", help="folder to save predictions under, or r2")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv()
    con = duckdb.connect()
    warehouse, out = args.warehouse, args.out
    if "r2" in (warehouse, out):
        root = store.connect_r2(con, dict(os.environ))
        warehouse = f"{root}/gold/linebreaker.duckdb" if warehouse == "r2" else warehouse
        out = root if out == "r2" else out
    con.execute(f"attach '{warehouse}' as gold (read_only)")
    saved = run(con, out, datetime.now(UTC), schema="gold.")
    if not any(saved.values()):
        log.info("no upcoming games to predict")


if __name__ == "__main__":
    main()
