"""Tests for the team models. The games are made up."""

from datetime import UTC, date, datetime, timedelta

import pytest

pytest.importorskip("sklearn")
duckdb = pytest.importorskip("duckdb")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from models import backtest, store, team  # noqa: E402

NOW = datetime(2026, 12, 22, 10, 30, tzinfo=UTC)
LAST_DAY = date(2026, 12, 21)


def made_up_games(days=60, per_day=6, seed=5):
    """Finished games where the home team's strength decides the result:
    a higher home rating means more points, a bigger margin and more wins."""
    rng = np.random.default_rng(seed)
    rows = []
    for day in range(days):
        game_date = LAST_DAY - timedelta(days=days - 1 - day)
        for slot in range(per_day):
            row = {name: rng.normal() for name in team.FEATURES}
            strength = rng.normal()
            row["home_off_rating_last10"] = strength
            margin = 6 * strength + rng.normal(scale=4)
            row |= {
                "game_id": day * 100 + slot,
                "game_date": game_date,
                "season": 2026,
                "game_ts": pd.Timestamp(game_date, tz="UTC") + pd.Timedelta(hours=24),
                "is_final": True,
                "home_games_in_last_10": 10,
                "away_games_in_last_10": 10,
                "home_days_rest": 2,
                "away_days_rest": 2,
                "home_is_back_to_back": False,
                "away_is_back_to_back": False,
                "baseline_total": 220.0,
                "baseline_home_margin": 0.0,
                "baseline_home_win_prob": 0.5,
                "total": 220 + 5 * strength + rng.normal(scale=6),
                "home_margin": margin,
                "home_win": float(margin > 0),
                "total_line": np.nan,
                "home_margin_line": np.nan,
                "home_prob_books": np.nan,
                "home_prob_exchanges": np.nan,
            }
            rows.append(row)
    return team.prepare(pd.DataFrame(rows))


def upcoming(frame, game_id, tip, **overrides):
    row = frame.iloc[-1].to_dict()
    row |= {"game_id": game_id, "game_ts": pd.Timestamp(tip), "game_date": tip.date()}
    row |= {"is_final": False, "total": np.nan, "home_margin": np.nan, "home_win": np.nan}
    return pd.DataFrame([row | overrides])


TONIGHT = datetime(2026, 12, 23, 0, 10, tzinfo=UTC)


# --- Which games count ---------------------------------------------------------------


def test_a_game_needs_five_earlier_games_for_both_teams_to_be_scored():
    frame = made_up_games(days=2, per_day=3)
    frame.loc[0, "home_games_in_last_10"] = 4
    frame.loc[1, "away_games_in_last_10"] = 0
    frame.loc[2, "is_final"] = False

    assert set(team.scoreable(frame, "totals")["game_id"]) == {100, 101, 102}


def test_a_game_with_no_result_or_no_baseline_is_not_scored():
    frame = made_up_games(days=1, per_day=3)
    frame.loc[0, "total"] = np.nan
    frame.loc[1, "baseline_total"] = np.nan

    assert set(team.scoreable(frame, "totals")["game_id"]) == {2}
    assert len(team.scoreable(frame, "spreads")) == 3


# --- Walking forward -----------------------------------------------------------------


@pytest.mark.parametrize("market_key", ["totals", "spreads", "h2h"])
def test_every_later_game_is_predicted_once_per_model(market_key):
    rows = team.scoreable(made_up_games(), market_key)
    predictions = team.walk_forward(rows, market_key, min_train_rows=120)

    names = {backtest.BASELINE, *team.models_for(market_key)}
    assert set(predictions["model"]) == names
    assert not predictions.duplicated(["model", "game_id"]).any()
    assert (pd.to_datetime(predictions["train_end_date"]).dt.date < predictions["game_date"]).all()


def test_the_models_learn_the_made_up_rule():
    frame = made_up_games()
    margins = team.walk_forward(team.scoreable(frame, "spreads"), "spreads", min_train_rows=120)
    scores = backtest.score(margins).set_index("model")["mae"]
    wins = team.walk_forward(team.scoreable(frame, "h2h"), "h2h", min_train_rows=120)
    brier = team.score_probabilities(wins).set_index("model")["brier"]

    assert scores["ridge"] < scores[backtest.BASELINE] - 1
    assert brier["logistic"] < brier[backtest.BASELINE] - 0.03


def test_a_win_chance_is_never_certain_and_a_margin_may_be_negative():
    frame = made_up_games()
    frame["baseline_home_win_prob"] = np.where(frame["game_id"] % 2 == 0, 0.0, 1.0)
    wins = team.walk_forward(team.scoreable(frame, "h2h"), "h2h", min_train_rows=120)
    margins = team.walk_forward(team.scoreable(frame, "spreads"), "spreads", min_train_rows=120)

    assert wins["predicted_value"].between(team.MIN_PROBABILITY, 1 - team.MIN_PROBABILITY).all()
    assert (margins[margins["model"] == "ridge"]["predicted_value"] < 0).any()


def test_a_total_is_never_below_zero():
    frame = made_up_games()
    frame["baseline_total"] = -5.0
    totals = team.walk_forward(team.scoreable(frame, "totals"), "totals", min_train_rows=120)

    assert (totals["predicted_value"] >= 0).all()


def test_when_every_earlier_game_went_one_way_only_the_baseline_answers():
    rows = team.scoreable(made_up_games(days=10), "h2h")
    rows = rows.assign(target=1.0)
    predictions = team.fit_and_predict(rows.iloc[:30], rows.iloc[30:], "h2h")

    assert set(predictions) == {backtest.BASELINE}


def test_a_feature_with_no_values_and_infinity_do_not_break_training():
    frame = made_up_games()
    frame["home_pts_out"] = np.nan
    frame.loc[5, "away_pace_last10"] = np.inf
    rows = team.scoreable(team.prepare(frame), "totals")

    assert len(team.walk_forward(rows, "totals", min_train_rows=120))


def test_too_few_games_gives_no_predictions():
    rows = team.scoreable(made_up_games(days=3), "h2h")

    assert len(team.walk_forward(rows, "h2h", min_train_rows=500)) == 0


def test_the_range_against_the_baseline_works_without_a_player():
    rows = team.scoreable(made_up_games(), "spreads")
    predictions = team.walk_forward(rows, "spreads", min_train_rows=120)
    compared = backtest.compare_to_baseline(predictions, draws=200).set_index("model")

    assert bool(compared.loc["ridge", "better_than_baseline"])


# --- Scoring a chance ----------------------------------------------------------------


def test_brier_and_log_loss_on_known_cases():
    assert team.brier([0.5, 0.5], [1, 0]) == pytest.approx(0.25)
    assert team.brier([1.0, 0.0], [1, 0]) == 0
    assert team.log_loss([0.5, 0.5], [1, 0]) == pytest.approx(0.6931, abs=1e-4)
    # Certain and wrong is a large number, not infinity.
    assert 10 < team.log_loss([1.0], [0]) < 30


def test_called_right_leaves_out_coin_flips():
    predictions = pd.DataFrame(
        {
            "model": "m",
            "predicted_value": [0.7, 0.3, 0.6, 0.5],
            "actual_value": [1.0, 0.0, 0.0, 1.0],
        }
    )
    scored = team.score_probabilities(predictions).iloc[0]

    assert scored["games"] == 4
    assert scored["called_right"] == pytest.approx(2 / 3)


def test_models_books_and_exchanges_are_scored_on_the_same_games():
    predictions = pd.DataFrame(
        {
            "model": ["a", "a", "a", "b", "b", "b"],
            "game_id": [1, 2, 3, 1, 2, 3],
            "predicted_value": [0.6, 0.4, 0.5, 0.9, 0.1, 0.5],
            "actual_value": [1.0, 0.0, 1.0, 1.0, 0.0, 1.0],
            "line": [0.7, 0.3, np.nan, 0.7, 0.3, np.nan],
            "exchange": [0.8, np.nan, np.nan, 0.8, np.nan, np.nan],
        }
    )
    scored = team.score_against_market(predictions).set_index("source")

    assert scored["games"].to_dict() == {"a": 2, "b": 2, "sportsbooks": 2, "prediction_markets": 1}
    assert scored.loc["sportsbooks", "brier"] == pytest.approx(0.09)
    assert scored.loc["prediction_markets", "brier"] == pytest.approx(0.04)


def test_no_lines_gives_an_empty_market_table():
    predictions = pd.DataFrame(
        {"model": ["a"], "predicted_value": [0.6], "actual_value": [1.0], "line": [np.nan]}
    )

    assert len(team.score_against_market(predictions)) == 0
    assert len(team.score_against_market(predictions.drop(columns="line"))) == 0


def test_calibration_groups_games_by_the_chance_given():
    predictions = pd.DataFrame(
        {
            "model": "m",
            "predicted_value": [0.1, 0.1, 0.9, 0.9, 0.9, 0.9, 1.0, 0.0],
            "actual_value": [0.0, 1.0, 1.0, 1.0, 1.0, 0.0, 1.0, 0.0],
        }
    )
    table = team.calibration_table(predictions, bins=5).set_index("from")

    assert table["games"].sum() == 8  # 0 and 1 land in the end groups
    assert table.loc[0.0, "games"] == 3
    assert table.loc[0.8, "home_won"] == pytest.approx(0.8)
    assert 0.2 not in table.index  # an empty group is left out


def test_the_calibration_chart_is_saved(tmp_path):
    pytest.importorskip("matplotlib")
    rows = team.scoreable(made_up_games(), "h2h")
    table = team.calibration_table(team.walk_forward(rows, "h2h", min_train_rows=120))
    path = team.plot_calibration(table, str(tmp_path / "calibration.png"))

    assert (tmp_path / "calibration.png").stat().st_size > 5000 and path.endswith(".png")


# --- Live and saved ------------------------------------------------------------------


def test_upcoming_games_are_predicted_and_started_ones_are_not():
    history = made_up_games()
    frame = pd.concat(
        [
            history,
            upcoming(history, 9001, TONIGHT),
            upcoming(history, 9002, datetime(2026, 12, 22, 10, 0, tzinfo=UTC)),
            upcoming(history, 9003, TONIGHT, home_games_in_last_10=2),
        ],
        ignore_index=True,
    )
    made = team.live_predictions(frame, "h2h", NOW)

    assert set(made["game_id"]) == {9001}
    assert set(made["model"]) == {backtest.BASELINE, "logistic"}
    assert set(made["train_end_date"]) == {LAST_DAY}
    assert len(team.live_predictions(history, "h2h", NOW)) == 0


def test_team_predictions_are_saved_without_a_player(tmp_path):
    history = made_up_games()
    frame = pd.concat([history, upcoming(history, 9001, TONIGHT)], ignore_index=True)
    made = team.live_predictions(frame, "totals", NOW)
    records = store.to_records(made, "live", "totals", NOW)
    con = duckdb.connect()
    path = store.write(con, records, store.run_path(str(tmp_path), "live", "totals", NOW))
    saved = con.execute(f"select player_id, prediction_id from read_parquet('{path}')").df()

    assert saved["player_id"].isna().all()
    assert saved["prediction_id"].is_unique


def test_a_team_id_differs_from_a_player_id_for_the_same_game():
    for_game = store.prediction_id("live", "h2h", "logistic", pd.NA, 7)
    for_player = store.prediction_id("live", "h2h", "logistic", 7, 7)

    assert for_game != for_player
    assert for_game == store.prediction_id("live", "h2h", "logistic", None, 7)
