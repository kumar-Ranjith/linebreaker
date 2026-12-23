"""Blend several forecasts into one.

Each model is right in a different place: gradient boosting on points, the
plain median on blocks. A blend is a weighted sum of the forecasts, with the
weights learned from how each did on EARLIER games. For the games of one
backtest block, only predictions made for games before that block are used,
so the blend never sees a result it is asked to predict.

Two kinds of weights:

    absolute  makes the absolute error small. Aims at the typical game.
    squared   makes the squared error small. Aims at the average, so the
              result can be added up (combos) or read as a chance.
"""

import numpy as np
import pandas as pd
from scipy.optimize import linprog, nnls

BLEND = "blend"
BLEND_MEAN = "blend_mean"

# Forecasts that go into each blend. The second list holds only forecasts of
# an average, so their blend is one too.
MEMBERS = [
    "baseline_last10",
    "baseline_median10",
    "ridge",
    "boosting",
    "boosting_mean",
    "poisson_median",
]
MEAN_MEMBERS = ["baseline_last10", "ridge", "boosting_mean"]

# With fewer earlier predictions than this, the weights would be noise:
# every forecast gets the same weight instead.
MIN_ROWS = 500
# Finding absolute-error weights gets slow on very many rows. A random
# sample of this size gives the same weights to two decimals.
MAX_ROWS = 20000


def equal_weights(count: int) -> np.ndarray:
    return np.full(count, 1.0 / count)


def fit_weights(forecasts: np.ndarray, actual: np.ndarray, loss: str = "absolute") -> np.ndarray:
    """Weights, none below zero, that make the blend's error on these rows
    as small as possible. ``forecasts`` has one column per forecast."""
    forecasts = np.asarray(forecasts, dtype=float)
    actual = np.asarray(actual, dtype=float)
    rows, count = forecasts.shape
    if rows < MIN_ROWS:
        return equal_weights(count)
    if rows > MAX_ROWS:
        pick = np.random.default_rng(0).choice(rows, MAX_ROWS, replace=False)
        forecasts, actual, rows = forecasts[pick], actual[pick], MAX_ROWS
    if loss == "squared":
        weights, _ = nnls(forecasts, actual)
        return weights
    if loss != "absolute":
        raise ValueError("loss must be absolute or squared")
    # Smallest total absolute error, written as a linear programme: each
    # row's miss is split into an "over" part and an "under" part, and the
    # sum of all the parts is made as small as possible.
    from scipy.sparse import eye, hstack

    cost = np.concatenate([np.zeros(count), np.ones(2 * rows)])
    equal = hstack([forecasts, eye(rows), -eye(rows)], format="csr")
    result = linprog(cost, A_eq=equal, b_eq=actual, bounds=(0, None), method="highs")
    if not result.success:
        return equal_weights(count)
    return result.x[:count]


def wide(predictions: pd.DataFrame, members: list[str]) -> pd.DataFrame:
    """One row per predicted game (and player), one column per forecast.
    A forecast that is missing for a row takes the row's first member."""
    keys = [name for name in ("player_id", "game_id") if name in predictions.columns]
    rows = predictions[predictions["model"].isin(members)]
    table = rows.pivot_table(index=keys, columns="model", values="predicted_value")
    table = table.reindex(columns=members)
    return table.apply(lambda column: column.fillna(table[members[0]]))


def add_blend(
    predictions: pd.DataFrame,
    name: str = BLEND,
    members: list[str] | None = None,
    loss: str = "absolute",
    low: float | None = 0.0,
    high: float | None = None,
) -> pd.DataFrame:
    """Walk-forward predictions with the blend added as one more model.

    The weights for a block come from the blocks before it. The first block
    has nothing before it and gets equal weights."""
    members = [m for m in (members or MEMBERS) if m in set(predictions["model"])]
    if len(members) < 2 or predictions.empty:
        return predictions
    keys = [name_ for name_ in ("player_id", "game_id") if name_ in predictions.columns]
    table = wide(predictions, members)
    first = predictions[predictions["model"] == members[0]].set_index(keys)
    table = table.loc[first.index]
    actual = first["actual_value"].to_numpy(dtype=float)
    block_of = pd.to_datetime(first["train_end_date"]).to_numpy()
    game_date = pd.to_datetime(first["game_date"]).to_numpy()

    blended = np.empty(len(table))
    for block in np.unique(block_of):
        inside = block_of == block
        earlier = game_date <= block
        weights = fit_weights(table.to_numpy()[earlier], actual[earlier], loss)
        blended[inside] = table.to_numpy()[inside] @ weights
    if low is not None or high is not None:
        blended = np.clip(blended, low, high)

    rows = first.reset_index().drop(columns=["model", "predicted_value"])
    rows["model"] = name
    rows["predicted_value"] = blended
    return pd.concat([predictions, rows[predictions.columns]], ignore_index=True)


def final_weights(
    predictions: pd.DataFrame, members: list[str] | None = None, loss: str = "absolute"
) -> dict[str, float]:
    """Weights learned from every backtest prediction, for the live run."""
    members = [m for m in (members or MEMBERS) if m in set(predictions["model"])]
    if len(members) < 2:
        return {}
    keys = [name for name in ("player_id", "game_id") if name in predictions.columns]
    table = wide(predictions, members)
    first = predictions[predictions["model"] == members[0]].set_index(keys)
    weights = fit_weights(table.loc[first.index].to_numpy(), first["actual_value"].to_numpy(), loss)
    return dict(zip(members, (float(w) for w in weights), strict=True))


def apply_weights(forecasts: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray | None:
    """The blend of live forecasts. None when a member is missing."""
    if not weights or any(name not in forecasts for name in weights):
        return None
    first = np.asarray(forecasts[next(iter(weights))], dtype=float)
    total = np.zeros(len(first))
    for name, weight in weights.items():
        values = np.asarray(forecasts[name], dtype=float)
        total += weight * np.where(np.isnan(values), first, values)
    return total
