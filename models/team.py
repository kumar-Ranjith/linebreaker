"""Team models: total points, home margin and the home team's chance to win.

One row per game from ``features.fct_game_features``. Three markets, named
as the sportsbooks name them:

    totals   points both teams score together        regression
    spreads  points the home team wins by            regression
    h2h      the home team's chance of winning, 0-1  logistic regression

Each is tested by walking forward through the games, the same way as the
player models, and scored against a naive baseline from each team's last 10
games. Where lines were saved it is also scored against the sportsbooks
and, for h2h, against the prediction markets.
"""

from collections.abc import Callable

import duckdb
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegressionCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from models import backtest, blend

# market -> (target column, baseline column, line column)
MARKETS = {
    "totals": ("total", "baseline_total", "total_line"),
    "spreads": ("home_margin", "baseline_home_margin", "home_margin_line"),
    "h2h": ("home_win", "baseline_home_win_prob", "home_prob_books"),
}

PER_SIDE = [
    "off_rating_last10",
    "def_rating_last10",
    "pace_last10",
    "pts_avg_last10",
    "opponent_pts_avg_last10",
    "win_rate_last10",
    # How good the team has been over a longer stretch than 10 games.
    "games_played_season",
    "pts_avg_season",
    "opponent_pts_avg_season",
    "margin_avg_season",
    "pts_avg_last30",
    "opponent_pts_avg_last30",
    "margin_avg_last30",
    "days_rest",
    "is_back_to_back",
    "regulars_out",
    "minutes_out",
    "pts_out",
]
FEATURES = [f"{side}_{name}" for side in ("home", "away") for name in PER_SIDE]

MAX_DAYS_REST = 10
# A predicted chance is kept away from 0 and 1. A forecast of "certain" that
# turns out wrong has an unlimited log loss and would swamp every other game.
MIN_PROBABILITY = 0.02
# Both teams need this many earlier games before a game is scored.
MIN_GAMES = 5


def logistic():
    """Logistic regression: a straight-line model whose output is squeezed
    into a chance between 0 and 1.

    How hard the model is held back from extreme answers (``C``) is chosen
    inside the training games only, by which setting gives the best log
    loss on parts of them held out in turn. With a few hundred games an
    unrestrained model is far too sure of itself."""
    return make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegressionCV(
            Cs=[0.001, 0.003, 0.01, 0.03, 0.1, 1.0], cv=5, scoring="neg_log_loss", max_iter=1000
        ),
    )


REGRESSION_MODELS: dict[str, Callable] = {
    "ridge": backtest.ridge,
    "boosting_mean": backtest.boosting_mean,
}
CLASSIFICATION_MODELS: dict[str, Callable] = {"logistic": logistic}


def blend_spec(market_key: str) -> tuple:
    """(name, members, loss, low, high) of the blend for a team market. A
    chance of winning is blended on squared error, which is the Brier score."""
    if market_key == "h2h":
        members = [backtest.BASELINE, "logistic"]
        return (blend.BLEND, members, "squared", MIN_PROBABILITY, 1 - MIN_PROBABILITY)
    members = [backtest.BASELINE, "ridge", "boosting_mean"]
    return (blend.BLEND, members, "absolute", 0.0 if market_key == "totals" else None, None)


def add_blend(predictions: pd.DataFrame, market_key: str) -> pd.DataFrame:
    name, members, loss, low, high = blend_spec(market_key)
    return blend.add_blend(predictions, name, members, loss, low, high)


def models_for(market_key: str) -> dict[str, Callable]:
    return CLASSIFICATION_MODELS if market_key == "h2h" else REGRESSION_MODELS


def load_frame(con: duckdb.DuckDBPyConnection, schema: str = "") -> pd.DataFrame:
    """Game features with the three results and the market's numbers."""
    frame = con.execute(
        f"""
        select
            f.*,
            (g.home_score + g.away_score)::double as total,
            (g.home_score - g.away_score)::double as home_margin,
            (g.home_score > g.away_score)::int::double as home_win,
            l.total_line,
            l.home_margin_line,
            l.home_prob_books,
            l.home_prob_exchanges
        from {schema}features.fct_game_features as f
        join {schema}marts.dim_game as g on f.game_id = g.game_id
        left join {schema}marts.fct_game_consensus_line as l on f.game_id = l.game_id
        order by f.game_ts, f.game_id
        """
    ).df()
    return prepare(frame)


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["game_date"] = pd.to_datetime(frame["game_date"]).dt.date
    for side in ("home", "away"):
        frame[f"{side}_days_rest"] = frame[f"{side}_days_rest"].clip(upper=MAX_DAYS_REST)
        frame[f"{side}_is_back_to_back"] = frame[f"{side}_is_back_to_back"].astype(float)
    present = [column for column in FEATURES if column in frame.columns]
    frame[present] = frame[present].replace([np.inf, -np.inf], np.nan)
    return frame


def has_history(frame: pd.DataFrame) -> pd.Series:
    enough = (frame["home_games_in_last_10"] >= MIN_GAMES) & (
        frame["away_games_in_last_10"] >= MIN_GAMES
    )
    return enough


def scoreable(frame: pd.DataFrame, market_key: str) -> pd.DataFrame:
    """Finished games where both teams have enough earlier games. ``target``
    is set to the market's result."""
    target, baseline, _ = MARKETS[market_key]
    keep = frame["is_final"] & has_history(frame) & frame[target].notna() & frame[baseline].notna()
    return frame[keep].assign(target=frame[target])


def fit_and_predict(
    train: pd.DataFrame, test: pd.DataFrame, market_key: str, models: dict | None = None
) -> dict[str, np.ndarray]:
    """Train on ``train`` and predict ``test``: the baseline and each model."""
    models = models_for(market_key) if models is None else models
    _, baseline, _ = MARKETS[market_key]
    usable = [column for column in FEATURES if train[column].notna().any()]
    predictions = {backtest.BASELINE: test[baseline].to_numpy(dtype=float)}
    for name, make_model in models.items():
        model = make_model()
        if market_key == "h2h":
            if train["target"].nunique() < 2:
                continue  # every game so far went the same way: nothing to learn
            model.fit(train[usable], train["target"].astype(int))
            made = model.predict_proba(test[usable])[:, 1]
        else:
            model.fit(train[usable], train["target"])
            made = model.predict(test[usable])
        predictions[name] = made
    if market_key == "h2h":
        predictions = {
            name: np.clip(values, MIN_PROBABILITY, 1 - MIN_PROBABILITY)
            for name, values in predictions.items()
        }
    elif market_key == "totals":
        predictions = {name: np.clip(values, 0, None) for name, values in predictions.items()}
    return predictions


def walk_forward(
    frame: pd.DataFrame,
    market_key: str,
    models: dict | None = None,
    min_train_rows: int = 200,
    block_days: int = 14,
) -> pd.DataFrame:
    """Predict every block of games with models trained only on earlier
    games. ``frame`` must hold scoreable rows. One row per model per game."""
    _, _, line_column = MARKETS[market_key]
    keep = ["game_id", "game_date", "season"]
    out = []
    for fold in backtest.make_folds(frame, min_train_rows, block_days):
        train = frame[frame["game_date"] < fold.test_start]
        in_block = (frame["game_date"] >= fold.test_start) & (frame["game_date"] <= fold.test_end)
        test = frame[in_block]
        for name, values in fit_and_predict(train, test, market_key, models).items():
            block = test[keep].copy()
            block["model"] = name
            block["predicted_value"] = values
            block["actual_value"] = test["target"].to_numpy()
            block["line"] = test[line_column].to_numpy() if line_column in test else np.nan
            if market_key == "h2h" and "home_prob_exchanges" in test:
                block["exchange"] = test["home_prob_exchanges"].to_numpy()
            block["train_end_date"] = fold.test_start - pd.Timedelta(days=1)
            out.append(block)
    columns = [*keep, "model", "predicted_value", "actual_value", "line", "train_end_date"]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=columns)


def live_predictions(
    frame: pd.DataFrame, market_key: str, now, history: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Predictions for games that start after ``now``, trained on every
    finished game. ``history`` holds saved backtest predictions; when given,
    the blend weighted by them is added."""
    columns = ["game_id", "model", "predicted_value", "train_end_date"]
    _, baseline, _ = MARKETS[market_key]
    train = scoreable(frame, market_key)
    starts_later = pd.to_datetime(frame["game_ts"], utc=True) > pd.Timestamp(now)
    upcoming = frame[
        ~frame["is_final"] & starts_later & has_history(frame) & frame[baseline].notna()
    ]
    if train.empty or upcoming.empty:
        return pd.DataFrame(columns=columns)
    out = []
    made = fit_and_predict(train, upcoming, market_key)
    if history is not None and len(history):
        name, members, loss, low, high = blend_spec(market_key)
        values = blend.apply_weights(made, blend.final_weights(history, members, loss))
        if values is not None:
            made[name] = np.clip(values, low, high) if (low, high) != (None, None) else values
    for name, values in made.items():
        block = upcoming[["game_id"]].copy()
        block["model"] = name
        block["predicted_value"] = values
        block["train_end_date"] = train["game_date"].max()
        out.append(block)
    made = pd.concat(out, ignore_index=True)
    return made[made["predicted_value"].notna()][columns]


# --- Scoring a chance of winning ---------------------------------------------------


def brier(probability, outcome) -> float:
    """Mean squared gap between the chance given and what happened (1 or 0).
    0 is perfect. Always saying 50% scores 0.25."""
    return float(np.mean((np.asarray(probability, float) - np.asarray(outcome, float)) ** 2))


def log_loss(probability, outcome) -> float:
    """Like the Brier score, but being confident and wrong costs far more.
    Always saying 50% scores 0.693."""
    p = np.clip(np.asarray(probability, float), 1e-9, 1 - 1e-9)
    y = np.asarray(outcome, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def score_probabilities(predictions: pd.DataFrame) -> pd.DataFrame:
    """Brier score, log loss and share of games called right, per model."""
    rows = []
    for model, group in predictions.groupby("model"):
        right = (group["predicted_value"] > 0.5) == (group["actual_value"] == 1)
        decided = group["predicted_value"] != 0.5
        rows.append(
            {
                "model": model,
                "games": len(group),
                "brier": brier(group["predicted_value"], group["actual_value"]),
                "log_loss": log_loss(group["predicted_value"], group["actual_value"]),
                "called_right": float(right[decided].mean()) if decided.any() else np.nan,
            }
        )
    return pd.DataFrame(rows, columns=["model", "games", "brier", "log_loss", "called_right"])


def score_against_market(predictions: pd.DataFrame) -> pd.DataFrame:
    """On games that have a moneyline: each model next to the sportsbooks
    and the prediction markets, all on the same games."""
    columns = ["source", "games", "brier", "log_loss"]
    if "line" not in predictions.columns:
        return pd.DataFrame(columns=columns)
    rows = predictions[predictions["line"].notna()]
    if rows.empty:
        return pd.DataFrame(columns=columns)
    out = []
    for model, group in rows.groupby("model"):
        out.append((model, group["predicted_value"], group["actual_value"]))
    one = rows[rows["model"] == rows["model"].iloc[0]]
    out.append(("sportsbooks", one["line"], one["actual_value"]))
    if "exchange" in one.columns and one["exchange"].notna().any():
        both = one[one["exchange"].notna()]
        out.append(("prediction_markets", both["exchange"], both["actual_value"]))
    return pd.DataFrame(
        [
            {"source": name, "games": len(p), "brier": brier(p, y), "log_loss": log_loss(p, y)}
            for name, p, y in out
        ],
        columns=columns,
    )


def calibration_table(predictions: pd.DataFrame, bins: int = 5) -> pd.DataFrame:
    """Does 70% mean 70%? Games are grouped by the chance the model gave the
    home team; for each group, the average chance given next to the share
    the home team actually won. A well calibrated model has the two close."""
    edges = np.linspace(0, 1, bins + 1)
    rows = []
    for model, group in predictions.groupby("model"):
        bucket = np.clip(np.digitize(group["predicted_value"], edges[1:-1]), 0, bins - 1)
        for index in range(bins):
            inside = group[bucket == index]
            if inside.empty:
                continue
            rows.append(
                {
                    "model": model,
                    "from": edges[index],
                    "to": edges[index + 1],
                    "games": len(inside),
                    "chance_given": inside["predicted_value"].mean(),
                    "home_won": inside["actual_value"].mean(),
                }
            )
    return pd.DataFrame(rows, columns=["model", "from", "to", "games", "chance_given", "home_won"])


def plot_calibration(table: pd.DataFrame, path: str, title: str = "Home win probability") -> str:
    """Save the calibration chart: chance given against share won. Points
    on the diagonal are perfectly calibrated."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(5, 5))
    axis.plot([0, 1], [0, 1], linestyle="--", color="grey", label="perfect")
    for model, group in table.groupby("model"):
        axis.plot(group["chance_given"], group["home_won"], marker="o", label=model)
    axis.set(xlabel="Chance given to the home team", ylabel="Share the home team won")
    axis.set(xlim=(0, 1), ylim=(0, 1), title=title)
    axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path
