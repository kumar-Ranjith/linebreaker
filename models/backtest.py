"""Walk-forward backtest: always train on the past, predict what comes next.

The games are cut into blocks of days. For each block the model is trained
on every game before the block starts and predicts the games inside it. A
game is never predicted by a model that saw it, or anything after it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from scipy.stats import poisson
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BASELINE = "baseline_last10"
MEDIAN_BASELINE = "baseline_median10"


@dataclass(frozen=True)
class Fold:
    """Train on games before ``test_start``; predict ``test_start`` to
    ``test_end`` inclusive."""

    test_start: date
    test_end: date


RIDGE_PENALTIES = (1.0, 10.0, 100.0, 1000.0)


def ridge():
    """Linear model with a penalty on large weights. Missing values (a
    season average in a player's first game) are filled with the median,
    and every feature is put on the same scale so the penalty is fair.

    The size of the penalty is picked from a short list each time the model
    is trained, by cross-validation inside the training rows only. The
    block being predicted plays no part in the choice."""
    return make_pipeline(
        SimpleImputer(strategy="median"), StandardScaler(), RidgeCV(alphas=RIDGE_PENALTIES)
    )


def boosting():
    """Many small decision trees, each one correcting the ones before. It
    can pick up effects a straight line cannot, such as a feature that only
    matters above some level, and it handles missing values itself.

    It is trained to make the absolute error small, the same measure the
    models are scored on. The settings are fixed, not tuned."""
    return HistGradientBoostingRegressor(
        loss="absolute_error",
        learning_rate=0.05,
        max_iter=200,
        max_depth=4,
        min_samples_leaf=40,
        random_state=0,
    )


def boosting_mean():
    """The same trees, trained to make the squared error small. That aims
    at a player's average rather than his typical game. It scores a little
    worse on absolute error, but averages can be added up, which combos
    (points + rebounds + assists) and fantasy points need."""
    return HistGradientBoostingRegressor(
        loss="squared_error",
        learning_rate=0.05,
        max_iter=200,
        max_depth=4,
        min_samples_leaf=40,
        random_state=0,
    )


class PoissonMedian:
    """For stats that are usually 0, 1 or 2 (steals, blocks, threes).

    The trees learn a player's average for the stat, treating it as a count.
    The forecast is then the middle value of a count with that average,
    which is what a small absolute error asks for. An average of 0.6 blocks
    gives a forecast of 0; an average of 1.8 gives 1 or 2.
    """

    def __init__(self):
        self.model = HistGradientBoostingRegressor(
            loss="poisson",
            learning_rate=0.05,
            max_iter=200,
            max_depth=4,
            min_samples_leaf=40,
            random_state=0,
        )

    def fit(self, features, target):
        self.model.fit(features, target)
        return self

    def predict(self, features):
        return poisson.median(np.clip(self.model.predict(features), 1e-6, None))


MODELS: dict[str, Callable] = {
    "ridge": ridge,
    "boosting": boosting,
    "boosting_mean": boosting_mean,
    "poisson_median": PoissonMedian,
}
LINE = "sportsbook_line"


def predict(model, features: pd.DataFrame) -> np.ndarray:
    """A model's forecasts, never below zero. Every stat here is a count, and
    a model that draws a straight line can dip under zero for a player who
    barely plays."""
    return np.clip(model.predict(features), 0, None)


def fit_and_predict(
    train: pd.DataFrame,
    test: pd.DataFrame,
    features: list[str],
    baseline_column: str,
    models: dict[str, Callable] | None = None,
    references: dict[str, str] | None = None,
) -> dict[str, np.ndarray]:
    """Train every model on ``train`` and predict ``test``. Returns the
    predictions by name, with the baseline and any reference columns passed
    through as they are. Used the same way by the backtest and by the
    nightly live run."""
    models = MODELS if models is None else models
    # A feature with no value in any training row teaches nothing, and
    # gradient boosting fails on one. Leave it out.
    usable = [column for column in features if train[column].notna().any()]

    predictions = {BASELINE: test[baseline_column].to_numpy()}
    for name, column in (references or {}).items():
        predictions[name] = test[column].to_numpy()
    for name, make_model in models.items():
        model = make_model()
        model.fit(train[usable], train["target"])
        predictions[name] = predict(model, test[usable])
    return predictions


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
    references: dict[str, str] | None = None,
    min_train_rows: int = 2000,
    block_days: int = 14,
) -> pd.DataFrame:
    """Predict every block with each model and with the baseline.

    ``frame`` must hold scoreable rows only. ``references`` names extra
    columns to score as they are, next to the baseline (name -> column).

    Returns one row per model per player per game: model, player_id,
    game_id, game_date, predicted_value, actual_value and train_end_date
    (the last day the model could have seen).
    """
    keep = ["player_id", "game_id", "game_date", "season"]
    if "line" in frame.columns:
        keep.append("line")
    out = []
    for fold in make_folds(frame, min_train_rows, block_days):
        train = frame[frame["game_date"] < fold.test_start]
        in_block = (frame["game_date"] >= fold.test_start) & (frame["game_date"] <= fold.test_end)
        test = frame[in_block]

        predictions = fit_and_predict(train, test, features, baseline_column, models, references)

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


def score_against_line(predictions: pd.DataFrame) -> pd.DataFrame:
    """Compare each model with the sportsbook line, on the games that have one.

    Every row of the result covers the same player games. ``mae`` is the
    model's error there and ``line_mae`` the error of the line itself, read
    as a forecast. ``side_hit_rate`` asks a different question: when the
    model disagrees with the line, how often is it on the right side? A
    coin would score 0.5. Games that land exactly on the line, and
    predictions equal to it, are left out of that rate.
    """
    columns = ["model", "predictions", "mae", "line_mae", "sides_taken", "side_hit_rate"]
    if "line" not in predictions.columns:
        return pd.DataFrame(columns=columns)
    rows = predictions[predictions["line"].notna()]
    out = []
    for model, group in rows.groupby("model"):
        took_over = group["predicted_value"] > group["line"]
        went_over = group["actual_value"] > group["line"]
        decided = (group["predicted_value"] != group["line"]) & (
            group["actual_value"] != group["line"]
        )
        out.append(
            {
                "model": model,
                "predictions": len(group),
                "mae": (group["predicted_value"] - group["actual_value"]).abs().mean(),
                "line_mae": (group["line"] - group["actual_value"]).abs().mean(),
                "sides_taken": int(decided.sum()),
                "side_hit_rate": (took_over == went_over)[decided].mean(),
            }
        )
    return pd.DataFrame(out, columns=columns)


def compare_to_baseline(
    predictions: pd.DataFrame, draws: int = 1000, seed: int = 0
) -> pd.DataFrame:
    """Is a model's edge over the baseline more than luck?

    For each model: its error minus the baseline's on the same player games
    (negative means the model is better), with a 95% range. The range comes
    from redrawing whole game dates with replacement many times. Whole dates,
    not single rows, because players in one night's games are not
    independent of each other. If the range includes zero, the data cannot
    tell the model and the baseline apart.
    """
    columns = ["model", "predictions", "mae_difference", "low", "high", "better_than_baseline"]
    errors = predictions.assign(
        abs_error=(predictions["predicted_value"] - predictions["actual_value"]).abs()
    )
    # Player predictions are keyed by player and game, team ones by game.
    keys = [name for name in ("game_date", "player_id", "game_id") if name in errors.columns]
    wide = errors.pivot_table(index=keys, columns="model", values="abs_error")
    if BASELINE not in wide.columns:
        return pd.DataFrame(columns=columns)
    rng = np.random.default_rng(seed)
    out = []
    for model in [name for name in wide.columns if name != BASELINE]:
        gap = (wide[model] - wide[BASELINE]).dropna()
        per_date = gap.groupby(level="game_date").agg(["sum", "count"])
        sums, counts = per_date["sum"].to_numpy(), per_date["count"].to_numpy()
        picks = rng.integers(0, len(per_date), size=(draws, len(per_date)))
        redrawn = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
        low, high = np.percentile(redrawn, [2.5, 97.5])
        out.append(
            {
                "model": model,
                "predictions": len(gap),
                "mae_difference": gap.mean(),
                "low": low,
                "high": high,
                "better_than_baseline": bool(high < 0),
            }
        )
    return pd.DataFrame(out, columns=columns)
