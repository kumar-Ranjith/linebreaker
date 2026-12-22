"""Walk-forward backtest: always train on the past, predict what comes next.

The games are cut into blocks of days. For each block the model is trained
on every game before the block starts and predicts the games inside it. A
game is never predicted by a model that saw it, or anything after it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BASELINE = "baseline_last10"


@dataclass(frozen=True)
class Fold:
    """Train on games before ``test_start``; predict ``test_start`` to
    ``test_end`` inclusive."""

    test_start: date
    test_end: date


def ridge():
    """Linear model with a penalty on large weights. Missing values (a
    season average in a player's first game) are filled with the median,
    and every feature is put on the same scale so the penalty is fair."""
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=10.0))


MODELS: dict[str, Callable] = {"ridge": ridge}


def make_folds(frame: pd.DataFrame, min_train_rows: int, block_days: int) -> list[Fold]:
    """Blocks of ``block_days`` days, starting on the first date that has at
    least ``min_train_rows`` earlier rows to train on."""
    rows_per_date = frame.groupby("game_date").size().sort_index()
    rows_before = rows_per_date.cumsum().shift(1, fill_value=0)
    eligible = rows_before[rows_before >= min_train_rows]
    if eligible.empty:
        return []
    start, last = eligible.index[0], rows_per_date.index[-1]
    folds = []
    while start <= last:
        end = start + timedelta(days=block_days - 1)
        if ((rows_per_date.index >= start) & (rows_per_date.index <= end)).any():
            folds.append(Fold(start, end))
        start = end + timedelta(days=1)
    return folds


def walk_forward(
    frame: pd.DataFrame,
    features: list[str],
    baseline_column: str,
    models: dict[str, Callable] | None = None,
    min_train_rows: int = 2000,
    block_days: int = 14,
) -> pd.DataFrame:
    """Predict every block with each model and with the baseline.

    ``frame`` must hold scoreable rows only. Returns one row per model per
    player per game: model, player_id, game_id, game_date, predicted_value,
    actual_value, train_end_date (the last day the model could have seen).
    """
    models = MODELS if models is None else models
    keep = ["player_id", "game_id", "game_date", "season"]
    out = []
    for fold in make_folds(frame, min_train_rows, block_days):
        train = frame[frame["game_date"] < fold.test_start]
        in_block = (frame["game_date"] >= fold.test_start) & (frame["game_date"] <= fold.test_end)
        test = frame[in_block]

        predictions = {BASELINE: test[baseline_column].to_numpy()}
        for name, make_model in models.items():
            model = make_model()
            model.fit(train[features], train["target"])
            predictions[name] = model.predict(test[features])

        for name, values in predictions.items():
            block = test[keep].copy()
            block["model"] = name
            block["predicted_value"] = values
            block["actual_value"] = test["target"].to_numpy()
            block["train_end_date"] = fold.test_start - timedelta(days=1)
            out.append(block)
    columns = [*keep, "model", "predicted_value", "actual_value", "train_end_date"]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=columns)


def score(predictions: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    """Mean absolute error per model: how far off a prediction is on average."""
    scored = predictions.assign(
        abs_error=(predictions["predicted_value"] - predictions["actual_value"]).abs()
    )
    groups = [*(by or []), "model"]
    table = scored.groupby(groups)["abs_error"].agg(mae="mean", predictions="count")
    return table.reset_index()
