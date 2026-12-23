"""Tests for blending forecasts. The numbers are made up."""

from datetime import date, timedelta

import pytest

pytest.importorskip("sklearn")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from models import backtest, blend  # noqa: E402


def made_up_predictions(blocks=4, per_block=600, seed=2, team=False):
    """Walk-forward output for three forecasts: one good, one noisy, one
    that is always 5 too high."""
    rng = np.random.default_rng(seed)
    rows = []
    for block in range(blocks):
        train_end = date(2026, 11, 1) + timedelta(days=14 * block)
        for index in range(per_block):
            actual = rng.gamma(3.0, 4.0)
            forecasts = {
                "good": actual + rng.normal(scale=1.0),
                "noisy": actual + rng.normal(scale=6.0),
                "high": actual + 5 + rng.normal(scale=1.0),
            }
            for model, value in forecasts.items():
                row = {
                    "game_id": block * 10_000 + index,
                    "game_date": train_end + timedelta(days=1 + index % 14),
                    "model": model,
                    "predicted_value": value,
                    "actual_value": actual,
                    "train_end_date": train_end,
                }
                if not team:
                    row["player_id"] = index % 50
                rows.append(row)
    return pd.DataFrame(rows)


MEMBERS = ["good", "noisy", "high"]


def mae(predictions, model):
    rows = predictions[predictions["model"] == model]
    return (rows["predicted_value"] - rows["actual_value"]).abs().mean()


# --- Weights -------------------------------------------------------------------------


@pytest.mark.parametrize("loss", ["absolute", "squared"])
def test_the_better_forecast_gets_the_weight(loss):
    rng = np.random.default_rng(0)
    actual = rng.gamma(3.0, 4.0, size=2000)
    forecasts = np.column_stack(
        [actual + rng.normal(scale=1, size=2000), actual + rng.normal(scale=8, size=2000)]
    )
    weights = blend.fit_weights(forecasts, actual, loss)

    assert weights[0] > 0.8 and weights[1] < 0.2
    assert (weights >= 0).all()


def test_too_few_rows_gives_every_forecast_the_same_weight():
    weights = blend.fit_weights(np.ones((10, 4)), np.ones(10))

    assert weights.tolist() == [0.25, 0.25, 0.25, 0.25]


def test_a_forecast_that_always_points_the_wrong_way_gets_next_to_nothing_never_a_negative_weight():
    rng = np.random.default_rng(1)
    actual = rng.normal(10, 3, size=1500)
    forecasts = np.column_stack([actual + rng.normal(size=1500), 20 - actual])

    weights = blend.fit_weights(forecasts, actual)

    assert 0 <= weights[1] < 0.05 and weights[0] > 0.9


def test_an_unknown_loss_is_refused():
    with pytest.raises(ValueError):
        blend.fit_weights(np.ones((600, 2)), np.ones(600), "cubic")


def test_many_rows_are_sampled_and_still_give_the_same_answer():
    rng = np.random.default_rng(3)
    actual = rng.normal(10, 3, size=blend.MAX_ROWS + 5000)
    forecasts = np.column_stack([actual + rng.normal(size=len(actual)), np.full(len(actual), 10.0)])
    weights = blend.fit_weights(forecasts, actual)

    assert weights[0] == pytest.approx(0.9, abs=0.08)


# --- Blending a backtest -------------------------------------------------------------


def test_the_blend_is_one_more_model_for_every_row():
    predictions = made_up_predictions()
    blended = blend.add_blend(predictions, members=MEMBERS)

    assert (blended["model"] == blend.BLEND).sum() == len(predictions) // 3
    assert not blended.duplicated(["model", "player_id", "game_id"]).any()
    assert list(blended.columns) == list(predictions.columns)


def test_the_blend_is_at_least_as_good_as_the_best_forecast_once_it_has_history():
    blended = blend.add_blend(made_up_predictions(), members=MEMBERS)
    later = blended[blended["train_end_date"] > blended["train_end_date"].min()]

    assert mae(later, blend.BLEND) < mae(later, "good") + 0.02
    assert mae(later, blend.BLEND) < mae(later, "noisy") - 1


def test_the_first_block_has_nothing_to_learn_from_and_gets_the_plain_average():
    predictions = made_up_predictions()
    blended = blend.add_blend(predictions, members=MEMBERS, low=None)
    first = blended[blended["train_end_date"] == blended["train_end_date"].min()]
    average = first[first["model"].isin(MEMBERS)].groupby("game_id")["predicted_value"].mean()
    got = first[first["model"] == blend.BLEND].set_index("game_id")["predicted_value"]

    assert np.allclose(got.sort_index(), average.sort_index())


def test_weights_for_a_block_never_use_that_block_or_a_later_one():
    predictions = made_up_predictions()
    changed = predictions.copy()
    last = changed["train_end_date"] == changed["train_end_date"].max()
    changed.loc[last, "actual_value"] = 1000.0
    before = blend.add_blend(predictions, members=MEMBERS)
    after = blend.add_blend(changed, members=MEMBERS)
    pick = before["model"] == blend.BLEND

    assert np.allclose(before[pick]["predicted_value"], after[pick]["predicted_value"])


def test_the_blend_is_kept_inside_its_limits():
    predictions = made_up_predictions()
    predictions["predicted_value"] -= 30
    blended = blend.add_blend(predictions, members=MEMBERS, low=0.0)

    assert (blended[blended["model"] == blend.BLEND]["predicted_value"] >= 0).all()


def test_a_missing_forecast_falls_back_to_the_first_member():
    predictions = made_up_predictions()
    drop = (predictions["model"] == "noisy") & (predictions["game_id"] % 7 == 0)
    blended = blend.add_blend(predictions[~drop], members=MEMBERS)

    assert blended[blended["model"] == blend.BLEND]["predicted_value"].notna().all()
    assert (blended["model"] == blend.BLEND).sum() == len(predictions) // 3


def test_fewer_than_two_members_or_no_rows_changes_nothing():
    predictions = made_up_predictions(blocks=1, per_block=20)

    assert len(blend.add_blend(predictions, members=["good", "absent"])) == len(predictions)
    assert len(blend.add_blend(predictions.iloc[:0], members=MEMBERS)) == 0


def test_team_predictions_blend_without_a_player():
    blended = blend.add_blend(made_up_predictions(team=True), members=MEMBERS)

    assert (blended["model"] == blend.BLEND).sum() == 4 * 600


# --- Live ----------------------------------------------------------------------------


def test_live_weights_come_from_the_whole_backtest_and_are_applied_by_name():
    weights = blend.final_weights(made_up_predictions(), MEMBERS)
    tonight = {
        "good": np.array([10.0, 20.0]),
        "noisy": np.array([0.0, 0.0]),
        "high": np.array([15.0, 25.0]),
    }
    values = blend.apply_weights(tonight, weights)

    assert weights["good"] > 0.7
    assert values == pytest.approx([10.0, 20.0], abs=2.5)


def test_no_weights_or_a_missing_member_gives_no_live_blend():
    tonight = {"good": np.array([10.0])}

    assert blend.apply_weights(tonight, {}) is None
    assert blend.apply_weights(tonight, {"good": 0.5, "noisy": 0.5}) is None


def test_a_missing_live_value_takes_the_first_members_value():
    tonight = {"good": np.array([10.0]), "noisy": np.array([np.nan])}

    assert blend.apply_weights(tonight, {"good": 0.5, "noisy": 0.5}) == pytest.approx([10.0])


# --- The count model -----------------------------------------------------------------


def test_the_count_model_gives_whole_numbers_near_the_typical_game():
    rng = np.random.default_rng(4)
    features = pd.DataFrame({"rate": rng.choice([0.3, 2.5], size=3000)})
    target = rng.poisson(features["rate"])
    model = backtest.PoissonMedian().fit(features, target)
    low, high = model.predict(pd.DataFrame({"rate": [0.3, 2.5]}))

    assert low == 0 and high == 2
