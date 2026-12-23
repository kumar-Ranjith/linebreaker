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
import numpy as np
import pandas as pd
from dotenv import load_dotenv

from models import backtest, blend, dataset, store, team

log = logging.getLogger("predict_live")

COLUMNS = ["player_id", "game_id", "model", "predicted_value", "train_end_date"]


def saved_backtest(
    con: duckdb.DuckDBPyConnection, schema: str, market_key: str, table: str
) -> pd.DataFrame:
    """Backtest predictions and results as the warehouse scored them. The
    blend weights for tonight are learned from these."""
    player = "player_id, " if table == "fct_prediction_score" else ""
    try:
        return con.execute(
            f"""
            select {player}game_id, model_name as model, predicted_value, actual_value
            from {schema}marts.{table}
            where prediction_mode = 'backtest' and market_key = ?
            """,
            [market_key],
        ).df()
    except duckdb.Error:
        return pd.DataFrame(columns=["game_id", "model", "predicted_value", "actual_value"])


def add_live_blends(made: dict, history: pd.DataFrame, specs: list[tuple], market_key: str) -> dict:
    """Add each blend to tonight's forecasts, weighted by the saved backtest.
    ``specs`` holds (name, members, loss, low, high). A blend whose members
    have no saved backtest yet is left out."""
    for name, members, loss, low, high in specs:
        weights = blend.final_weights(history, members, loss) if len(history) else {}
        values = blend.apply_weights(made, weights)
        if values is None:
            log.info("%s: no saved backtest for %s yet, left out", market_key, name)
            continue
        made[name] = np.clip(values, low, high) if (low, high) != (None, None) else values
        shown = {member: round(weight, 2) for member, weight in weights.items()}
        log.info("%s: %s weights %s", market_key, name, shown)
    return made


PLAYER_BLENDS = [
    (blend.BLEND, blend.MEMBERS, "absolute", 0.0, None),
    (blend.BLEND_MEAN, blend.MEAN_MEMBERS, "squared", 0.0, None),
]


def live_predictions(
    frame: pd.DataFrame, market_key: str, now: datetime, history: pd.DataFrame | None = None
) -> pd.DataFrame:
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
    if history is not None:
        predictions = add_live_blends(predictions, history, PLAYER_BLENDS, market_key)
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
        history = saved_backtest(con, schema, market_key, "fct_prediction_score")
        predictions = live_predictions(frame, market_key, now, history)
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
        history = saved_backtest(con, schema, market_key, "fct_game_prediction_score")
        predictions = team.live_predictions(frame, market_key, now, history)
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
