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
    assert set(predictions["model"]) == {"baseline_last10", *backtest.MODELS}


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


def test_boosting_copes_with_missing_values_and_beats_the_baseline():
    frame = made_up_frame()
    frame.loc[frame.index % 7 == 0, "noise"] = np.nan
    predictions = backtest.walk_forward(
        frame,
        FEATURES,
        "pts_avg_last10",
        models={"boosting": backtest.boosting},
        min_train_rows=200,
    )
    mae = backtest.score(predictions).set_index("model")["mae"]

    assert predictions["predicted_value"].notna().all()
    assert mae["boosting"] < mae["baseline_last10"] / 2


def test_the_same_data_gives_the_same_predictions_twice():
    first = backtest.walk_forward(made_up_frame(), FEATURES, "pts_avg_last10", min_train_rows=200)
    second = backtest.walk_forward(made_up_frame(), FEATURES, "pts_avg_last10", min_train_rows=200)

    assert first["predicted_value"].equals(second["predicted_value"])


# --- Against the sportsbook line -------------------------------------------------


def line_rows(model, rows):
    """rows: (predicted, line, actual)."""
    return pd.DataFrame(
        [
            {"model": model, "predicted_value": p, "line": line, "actual_value": a}
            for p, line, a in rows
        ]
    )


def test_line_scores_use_only_games_that_have_a_line():
    predictions = line_rows("m", [(20, 18.5, 22), (10, None, 30), (9, 10.5, 8)])
    result = backtest.score_against_line(predictions).iloc[0]

    assert result["predictions"] == 2
    assert result["mae"] == 1.5  # |20-22| and |9-8|
    assert result["line_mae"] == 3.0  # |18.5-22| and |10.5-8|


def test_side_hit_rate_counts_being_on_the_right_side_of_the_line():
    predictions = line_rows(
        "m",
        [
            (20, 18.5, 22),  # said over, went over: right
            (9, 10.5, 8),  # said under, went under: right
            (25, 22.5, 20),  # said over, went under: wrong
            (12, 14.5, 17),  # said under, went over: wrong
        ],
    )
    result = backtest.score_against_line(predictions).iloc[0]

    assert result["sides_taken"] == 4
    assert result["side_hit_rate"] == 0.5


def test_pushes_and_predictions_equal_to_the_line_take_no_side():
    predictions = line_rows(
        "m",
        [
            (20, 18.0, 18),  # landed exactly on the line
            (18.5, 18.5, 25),  # prediction equals the line
            (20, 18.5, 22),  # a real call, and right
        ],
    )
    result = backtest.score_against_line(predictions).iloc[0]

    assert (result["predictions"], result["sides_taken"]) == (3, 1)
    assert result["side_hit_rate"] == 1.0


def test_each_model_is_scored_against_the_line_separately():
    predictions = pd.concat(
        [line_rows("a", [(20, 18.5, 22)]), line_rows("b", [(15, 18.5, 22)])], ignore_index=True
    )
    result = backtest.score_against_line(predictions).set_index("model")

    assert result.loc["a", "side_hit_rate"] == 1.0
    assert result.loc["b", "side_hit_rate"] == 0.0
    assert result.loc["a", "line_mae"] == result.loc["b", "line_mae"] == 3.5


def test_no_line_column_or_no_lines_gives_an_empty_table():
    without_column = pd.DataFrame({"model": ["m"], "predicted_value": [1.0], "actual_value": [2.0]})

    assert len(backtest.score_against_line(without_column)) == 0
    assert len(backtest.score_against_line(line_rows("m", [(1, None, 2)]))) == 0


def test_the_line_travels_with_each_prediction():
    frame = made_up_frame()
    frame["line"] = np.where(frame["player_id"] == 0, 9.5, np.nan)
    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)

    with_line = predictions[predictions["line"].notna()]
    assert set(with_line["player_id"]) == {0}
    assert "line" not in FEATURES and "line" not in dataset.FEATURES


# --- Markets ---------------------------------------------------------------------


def test_every_market_is_in_the_market_dimension_and_has_a_baseline():
    seed = pd.read_csv("dbt/seeds/dim_market.csv")
    known = set(seed[seed["level"] == "player"]["market_key"])

    assert set(dataset.MARKETS) <= known
    for market in dataset.MARKETS:
        assert dataset.baseline_column(market) in dataset.FEATURES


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


def test_the_exists_check_lists_the_folder_and_matches_the_file_name(tmp_path):
    """A different run in the same folder must not block a new one."""
    con = duckdb.connect()
    first = store.run_path(str(tmp_path), "backtest", "player_points", NOW)
    second = store.run_path(str(tmp_path), "backtest", "player_points", NOW + timedelta(seconds=1))
    store.write(con, records(), first)

    assert store.write(con, records(), second) == second


def test_storage_access_names_a_missing_setting_and_shows_no_value():
    environ = {"R2_ENDPOINT": "https://host", "R2_BUCKET": "b", "R2_ACCESS_KEY_ID": "id-value"}

    with pytest.raises(SystemExit) as error:
        store.connect_r2(duckdb.connect(), environ)
    assert "R2_SECRET_ACCESS_KEY" in str(error.value)
    assert "id-value" not in str(error.value)


# --- Edge cases ------------------------------------------------------------------


class AlwaysNegative:
    def fit(self, features, target):
        return self

    def predict(self, features):
        return np.full(len(features), -2.5)


def test_a_prediction_is_never_below_zero():
    predictions = backtest.walk_forward(
        made_up_frame(),
        FEATURES,
        "pts_avg_last10",
        models={"low": AlwaysNegative},
        min_train_rows=200,
    )

    low = predictions[predictions["model"] == "low"]
    assert len(low) and (low["predicted_value"] == 0).all()


def test_ridge_cannot_go_below_zero_for_a_player_who_barely_plays():
    frame = made_up_frame()
    frame["target"] = (frame["signal"] * 3).clip(lower=0)  # many zeros, like blocks
    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)

    assert (predictions["predicted_value"] >= 0).all()


def test_a_feature_with_no_values_at_all_does_not_stop_training():
    frame = made_up_frame()
    frame["noise"] = np.nan

    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)
    assert predictions["predicted_value"].notna().all()
    assert backtest.score(predictions).set_index("model").loc["ridge", "mae"] < 0.2


def test_a_feature_that_never_changes_does_not_stop_training():
    frame = made_up_frame()
    frame["noise"] = 1.0

    predictions = backtest.walk_forward(frame, FEATURES, "pts_avg_last10", min_train_rows=200)
    assert np.isfinite(predictions["predicted_value"]).all()


def test_infinity_in_a_feature_is_treated_as_missing():
    frame = pd.DataFrame(
        {
            "game_date": ["2026-12-01", "2026-12-02", "2026-12-03"],
            "days_rest": [1.0, 2.0, 3.0],
            "is_back_to_back": [True, False, False],
            "is_home": [True, False, True],
            "team_off_rating_last10": [np.inf, 110.0, -np.inf],
        }
    )
    ready = dataset.prepare(frame)

    assert ready["team_off_rating_last10"].isna().tolist() == [True, False, True]


def test_one_game_date_per_block_still_predicts_every_game():
    frame = made_up_frame(days=30)
    predictions = backtest.walk_forward(
        frame, FEATURES, "pts_avg_last10", min_train_rows=200, block_days=1
    )

    baseline = predictions[predictions["model"] == "baseline_last10"]
    assert len(baseline) == 100  # days 20 to 29, 10 players each
    assert (predictions["train_end_date"] < predictions["game_date"]).all()


def test_no_predictions_saves_an_empty_table_with_the_right_columns():
    empty = backtest.walk_forward(
        made_up_frame(days=3), FEATURES, "pts_avg_last10", min_train_rows=200
    )
    saved = store.to_records(empty, "backtest", "player_points", NOW)

    assert list(saved.columns) == store.COLUMNS and len(saved) == 0


def test_a_run_given_a_time_without_a_zone_is_refused():
    predictions = backtest.walk_forward(
        made_up_frame(), FEATURES, "pts_avg_last10", min_train_rows=200
    )

    with pytest.raises((TypeError, ValueError)):
        store.to_records(predictions, "backtest", "player_points", datetime(2026, 12, 22, 0, 15))


def test_ids_differ_by_market_model_player_and_game():
    base = store.prediction_id("live", "player_points", "ridge", 1, 2)

    assert base == store.prediction_id("live", "player_points", "ridge", 1, 2)
    assert (
        len(
            {
                base,
                store.prediction_id("live", "player_rebounds", "ridge", 1, 2),
                store.prediction_id("live", "player_points", "boosting", 1, 2),
                store.prediction_id("live", "player_points", "ridge", 2, 1),
                store.prediction_id("live", "player_points", "ridge", 12, 2),
                store.prediction_id("live", "player_points", "ridge", 1, 22),
            }
        )
        == 6
    )


# --- Is the edge over the baseline real? -----------------------------------------


def paired(model_errors_by_day):
    """Rows where the baseline is always off by 5 and the model by the given
    amounts, one list per game date."""
    rows = []
    for day, errors in enumerate(model_errors_by_day):
        for player, error in enumerate(errors):
            common = {"game_date": date(2026, 11, 1) + timedelta(days=day), "player_id": player}
            common |= {"game_id": day, "actual_value": 10.0}
            rows.append({**common, "model": "baseline_last10", "predicted_value": 15.0})
            rows.append({**common, "model": "m", "predicted_value": 10.0 + error})
    return pd.DataFrame(rows)


def test_a_model_that_is_better_every_night_is_clearly_better():
    result = backtest.compare_to_baseline(paired([[1, 2, 3]] * 30)).iloc[0]

    assert result["mae_difference"] == -3.0
    assert result["high"] < 0 and bool(result["better_than_baseline"])


def test_a_model_that_is_better_on_average_but_swings_by_night_is_not_called_better():
    nights = [[0, 0, 0], [9, 9, 9]] * 3 + [[0, 0, 0]]  # mean error 3.86 against 5
    result = backtest.compare_to_baseline(paired(nights)).iloc[0]

    assert result["mae_difference"] < 0
    assert result["low"] < 0 < result["high"]
    assert not bool(result["better_than_baseline"])


def test_a_model_equal_to_the_baseline_has_no_edge():
    result = backtest.compare_to_baseline(paired([[5, 5]] * 10)).iloc[0]

    assert (result["mae_difference"], result["low"], result["high"]) == (0, 0, 0)
    assert not bool(result["better_than_baseline"])


def test_the_comparison_is_the_same_every_time_it_is_run():
    predictions = paired([[1, 6], [7, 2], [3, 3], [8, 0]] * 5)

    first = backtest.compare_to_baseline(predictions)
    assert first.equals(backtest.compare_to_baseline(predictions))


def test_without_baseline_rows_there_is_nothing_to_compare():
    only_model = paired([[1, 2]])
    only_model = only_model[only_model["model"] == "m"]

    assert len(backtest.compare_to_baseline(only_model)) == 0


def test_a_reference_column_is_scored_as_it_is_next_to_the_baseline():
    frame = made_up_frame()
    frame["pts_median_last10"] = 7.0
    predictions = backtest.walk_forward(
        frame,
        FEATURES,
        "pts_avg_last10",
        models={},
        references={backtest.MEDIAN_BASELINE: "pts_median_last10"},
        min_train_rows=200,
    )

    assert set(predictions["model"]) == {"baseline_last10", "baseline_median10"}
    median_rows = predictions[predictions["model"] == "baseline_median10"]
    assert (median_rows["predicted_value"] == 7.0).all()


def test_the_median_reference_is_not_a_model_feature():
    for market in dataset.MARKETS:
        assert dataset.median_baseline_column(market) not in dataset.FEATURES


# --- Averages and typical games ---------------------------------------------------


def skewed_frame():
    """A stat that is usually small and now and then large, like blocks."""
    frame = made_up_frame(days=80)
    rng = np.random.default_rng(1)
    frame["target"] = np.where(rng.random(len(frame)) < 0.2, 10.0, 0.0)
    return frame


def test_the_mean_model_aims_at_the_average_and_the_other_at_the_typical_game():
    predictions = backtest.walk_forward(
        skewed_frame(),
        FEATURES,
        "pts_avg_last10",
        models={"boosting": backtest.boosting, "boosting_mean": backtest.boosting_mean},
        min_train_rows=300,
    )
    average = predictions.groupby("model")["predicted_value"].mean()

    assert average["boosting"] < 0.5  # the typical game is 0
    assert 1.2 < average["boosting_mean"] < 2.8  # the average is 2
