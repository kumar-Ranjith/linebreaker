"""Tests for the walk-forward backtest and the saved prediction files.

The data is made up: a few hundred rows where the target is a known mix of
two features, so a working model must beat the baseline.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

pytest.importorskip("sklearn")
duckdb = pytest.importorskip("duckdb")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from models import backtest, dataset, store  # noqa: E402

FEATURES = ["signal", "noise", "pts_avg_last10"]
NOW = datetime(2026, 12, 22, 0, 15, tzinfo=UTC)


def made_up_frame(days=60, players=10, seed=7):
    """One row per player per day. target = 10 + 3 * signal, plus a little noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for day in range(days):
        for player in range(players):
            signal = rng.normal()
            rows.append(
                {
                    "player_id": player,
                    "game_id": day * 100 + player,
                    "game_date": date(2026, 10, 1) + timedelta(days=day),
                    "season": 2026,
                    "signal": signal,
                    "noise": rng.normal(),
                    "pts_avg_last10": 10.0,
                    "target": 10 + 3 * signal + rng.normal(scale=0.1),
                }
            )
    return pd.DataFrame(rows)


class Spy:
    """A model that records the dates it was trained on and predicts 0."""

    seen: list = []

    def fit(self, features, target):
        Spy.seen.append(set(features.index))
        return self

    def predict(self, features):
        return np.zeros(len(features))


# --- Folds -----------------------------------------------------------------------


def test_the_first_block_starts_once_there_are_enough_earlier_rows():
    folds = backtest.make_folds(made_up_frame(), min_train_rows=200, block_days=14)

    # 10 rows a day: 200 earlier rows are first available on day 20.
    assert folds[0].test_start == date(2026, 10, 21)
    assert folds[0].test_end == date(2026, 11, 3)


def test_blocks_follow_each_other_without_gaps_or_overlap():
    folds = backtest.make_folds(made_up_frame(), min_train_rows=200, block_days=14)

    for earlier, later in zip(folds, folds[1:], strict=False):
        assert later.test_start == earlier.test_end + timedelta(days=1)
    assert folds[-1].test_end >= date(2026, 11, 29)


def test_too_little_data_gives_no_blocks_and_no_predictions():
    frame = made_up_frame(days=5)

    assert backtest.make_folds(frame, min_train_rows=200, block_days=14) == []
    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)
    assert len(predictions) == 0
    assert "predicted_value" in predictions.columns


def test_a_stretch_of_days_with_no_games_makes_no_empty_block():
    frame = made_up_frame(days=60)
    gap = (frame["game_date"] >= date(2026, 11, 4)) & (frame["game_date"] <= date(2026, 11, 20))
    folds = backtest.make_folds(frame[~gap], min_train_rows=200, block_days=14)

    assert all(
        (
            (frame[~gap]["game_date"] >= f.test_start) & (frame[~gap]["game_date"] <= f.test_end)
        ).any()
        for f in folds
    )


# --- No future data --------------------------------------------------------------


def test_a_model_is_never_trained_on_the_block_it_predicts_or_anything_later():
    frame = made_up_frame()
    Spy.seen = []
    predictions = backtest.walk_forward(
        frame, FEATURES, "pts_avg_last10", models={"spy": Spy}, min_train_rows=200
    )

    folds = backtest.make_folds(frame, min_train_rows=200, block_days=14)
    assert len(Spy.seen) == len(folds)
    for fold, trained_on in zip(folds, Spy.seen, strict=True):
        assert frame.loc[sorted(trained_on), "game_date"].max() < fold.test_start
    newest_seen = predictions["train_end_date"]
    assert (newest_seen < predictions["game_date"]).all()


def test_each_block_trains_on_every_earlier_game():
    frame = made_up_frame()
    Spy.seen = []
    backtest.walk_forward(
        frame, FEATURES, "pts_avg_last10", models={"spy": Spy}, min_train_rows=200
    )

    sizes = [len(trained_on) for trained_on in Spy.seen]
    assert sizes == sorted(sizes)
    assert sizes[0] == 200


# --- Predictions and scores ------------------------------------------------------


def test_every_game_after_the_start_is_predicted_once_per_model():
    frame = made_up_frame()
    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)

    after_start = frame[frame["game_date"] >= date(2026, 10, 21)]
    for _name, rows in predictions.groupby("model"):
        assert len(rows) == len(after_start)
        assert not rows.duplicated(["player_id", "game_id"]).any()
    assert set(predictions["model"]) == {"baseline_last10", "ridge"}


def test_the_baseline_prediction_is_the_last_10_average():
    predictions = backtest.walk_forward(
        made_up_frame(), FEATURES, "pts_avg_last10", min_train_rows=200
    )

    baseline = predictions[predictions["model"] == "baseline_last10"]
    assert (baseline["predicted_value"] == 10.0).all()


def test_ridge_learns_the_made_up_rule_and_beats_the_baseline():
    predictions = backtest.walk_forward(
        made_up_frame(), FEATURES, "pts_avg_last10", min_train_rows=200
    )
    mae = backtest.score(predictions).set_index("model")["mae"]

    assert mae["ridge"] < 0.2
    assert mae["baseline_last10"] > 2


def test_mean_absolute_error_is_worked_out_per_model():
    predictions = pd.DataFrame(
        {
            "model": ["a", "a", "b", "b"],
            "season": [2025, 2026, 2025, 2026],
            "predicted_value": [10.0, 20.0, 12.0, 20.0],
            "actual_value": [12.0, 17.0, 12.0, 21.0],
        }
    )
    overall = backtest.score(predictions).set_index("model")
    by_season = backtest.score(predictions, by=["season"])

    assert overall.loc["a", "mae"] == 2.5
    assert overall.loc["b", "mae"] == 0.5
    assert overall.loc["a", "predictions"] == 2
    assert len(by_season) == 4


def test_ridge_copes_with_missing_feature_values():
    frame = made_up_frame()
    frame.loc[frame.index % 7 == 0, "noise"] = np.nan

    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)
    assert predictions["predicted_value"].notna().all()


# --- Which rows count ------------------------------------------------------------


def test_only_played_finished_games_with_a_baseline_are_scored():
    frame = pd.DataFrame(
        {
            "is_final": [True, True, True, False, True],
            "played": [True, False, True, False, True],
            "pts_avg_last10": [12.0, 12.0, None, 12.0, 12.0],
            "target": [15.0, 0.0, 9.0, None, None],
        }
    )

    assert list(dataset.scoreable(frame, "player_points").index) == [0]


def test_long_rest_is_capped_and_flags_become_numbers():
    frame = pd.DataFrame(
        {
            "game_date": ["2026-12-01", "2026-12-02"],
            "days_rest": [180.0, 2.0],
            "is_back_to_back": [False, True],
            "is_home": [True, False],
        }
    )
    ready = dataset.prepare(frame)

    assert list(ready["days_rest"]) == [10.0, 2.0]
    assert list(ready["is_back_to_back"]) == [0.0, 1.0]
    assert ready["game_date"][0] == date(2026, 12, 1)


def test_the_feature_list_never_holds_the_answer():
    banned = {"target", "played", "pts", "actual_value", "game_id", "player_id"}

    assert not banned & set(dataset.FEATURES)
    assert len(dataset.FEATURES) == len(set(dataset.FEATURES))


# --- Saved files -----------------------------------------------------------------


def records(mode="backtest"):
    predictions = backtest.walk_forward(
        made_up_frame(), FEATURES, "pts_avg_last10", min_train_rows=200
    )
    return store.to_records(predictions, mode, "player_points", NOW)


def test_saved_rows_carry_the_mode_the_version_and_the_time():
    saved = records()

    assert list(saved.columns) == store.COLUMNS
    assert set(saved["prediction_mode"]) == {"backtest"}
    assert set(saved["model_version"]) == {store.MODEL_VERSION}
    assert set(saved["predicted_at_ts"]) == {pd.Timestamp(NOW)}
    assert saved["prediction_id"].is_unique


def test_live_and_backtest_predictions_get_different_ids():
    assert not set(records("live")["prediction_id"]) & set(records("backtest")["prediction_id"])


def test_an_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        records("guess")


def test_a_run_is_written_to_its_own_file_and_read_back(tmp_path):
    con = duckdb.connect()
    saved = records()
    path = store.write(con, saved, store.run_path(str(tmp_path), "backtest", "player_points", NOW))

    assert path.endswith(
        "predictions/prediction_mode=backtest/market_key=player_points/run=20261222T001500Z.parquet"
    )
    count = con.execute(f"select count(*) from read_parquet('{path}')").fetchall()[0][0]
    assert count == len(saved)


def test_an_existing_file_is_never_replaced(tmp_path):
    con = duckdb.connect()
    path = store.run_path(str(tmp_path), "backtest", "player_points", NOW)
    store.write(con, records(), path)

    with pytest.raises(FileExistsError):
        store.write(con, records(), path)


def test_a_later_run_adds_a_second_file(tmp_path):
    con = duckdb.connect()
    for moment in (NOW, NOW + timedelta(hours=1)):
        store.write(
            con, records(), store.run_path(str(tmp_path), "backtest", "player_points", moment)
        )

    assert len(list(tmp_path.rglob("*.parquet"))) == 2
