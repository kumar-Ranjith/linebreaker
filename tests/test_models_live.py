"""Tests for the nightly live predictions. The data is made up."""

from datetime import UTC, date, datetime, timedelta

import pytest

pytest.importorskip("sklearn")
duckdb = pytest.importorskip("duckdb")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from models import backtest, dataset, predict_live, store  # noqa: E402

NOW = datetime(2026, 12, 22, 10, 30, tzinfo=UTC)
MARKET = "player_points"


def made_up_frame(days=40, players=8, seed=3):
    """Finished games up to yesterday with every feature filled in, where
    points follow the last-10 average plus noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for day in range(days):
        game_date = date(2026, 12, 21) - timedelta(days=days - 1 - day)
        for player in range(players):
            row = {name: rng.normal() for name in dataset.FEATURES}
            row["pts_avg_last10"] = 8.0 + 2 * player
            row |= {
                "player_id": player,
                "game_id": day * 100 + player,
                "game_date": game_date,
                "game_ts": pd.Timestamp(game_date, tz="UTC") + pd.Timedelta(hours=24),
                "is_final": True,
                "played": True,
                "games_played_season": day,
                "pts_median_last10": 8.0 + 2 * player,
                "target": 8.0 + 2 * player + rng.normal(),
            }
            rows.append(row)
    return pd.DataFrame(rows)


def upcoming(frame, game_id, tip, players=(0, 1, 2), **overrides):
    """Rows for a game that has not been played, for the given players."""
    rows = []
    for player in players:
        row = frame[frame["player_id"] == player].iloc[-1].to_dict()
        row |= {"game_id": game_id, "game_ts": pd.Timestamp(tip), "game_date": tip.date()}
        row |= {"is_final": False, "played": False, "target": np.nan, **overrides}
        rows.append(row)
    return pd.DataFrame(rows)


TONIGHT = datetime(2026, 12, 23, 0, 10, tzinfo=UTC)
ALREADY_STARTED = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


def frame_with(*extra):
    history = made_up_frame()
    return pd.concat([history, *[make(history) for make in extra]], ignore_index=True)


def test_every_model_and_reference_predicts_each_player_in_a_game_tonight():
    frame = frame_with(lambda history: upcoming(history, 9001, TONIGHT))
    made = predict_live.live_predictions(frame, MARKET, NOW)

    assert set(made["game_id"]) == {9001}
    assert set(made["model"]) == {"baseline_last10", "baseline_median10", *backtest.MODELS}
    assert len(made) == (len(backtest.MODELS) + 2) * 3
    assert (made["predicted_value"] >= 0).all()


def test_a_game_that_has_already_started_is_not_predicted():
    frame = frame_with(
        lambda history: upcoming(history, 9001, TONIGHT),
        lambda history: upcoming(history, 9002, ALREADY_STARTED),
    )
    made = predict_live.live_predictions(frame, MARKET, NOW)

    assert set(made["game_id"]) == {9001}


def test_a_game_starting_exactly_now_is_not_predicted():
    frame = frame_with(lambda history: upcoming(history, 9001, NOW))

    assert len(predict_live.live_predictions(frame, MARKET, NOW)) == 0


def test_a_player_with_no_history_gets_no_prediction():
    frame = frame_with(
        lambda history: upcoming(history, 9001, TONIGHT, players=(0,)),
        lambda history: upcoming(history, 9001, TONIGHT, players=(1,), pts_avg_last10=np.nan),
    )
    made = predict_live.live_predictions(frame, MARKET, NOW)

    assert set(made["player_id"]) == {0}


def test_a_missing_median_drops_that_reference_only():
    frame = frame_with(
        lambda history: upcoming(history, 9001, TONIGHT, players=(0,), pts_median_last10=np.nan)
    )
    made = predict_live.live_predictions(frame, MARKET, NOW)

    assert set(made["model"]) == {"baseline_last10", *backtest.MODELS}


def test_training_uses_finished_games_only_and_records_the_last_day_seen():
    frame = frame_with(lambda history: upcoming(history, 9001, TONIGHT))
    made = predict_live.live_predictions(frame, MARKET, NOW)

    assert set(made["train_end_date"]) == {date(2026, 12, 21)}


def test_no_upcoming_games_or_no_history_gives_nothing():
    history = made_up_frame()
    only_upcoming = upcoming(history, 9001, TONIGHT)

    assert len(predict_live.live_predictions(history, MARKET, NOW)) == 0
    assert len(predict_live.live_predictions(only_upcoming, MARKET, NOW)) == 0


def test_the_model_tracks_the_made_up_rule():
    frame = frame_with(lambda history: upcoming(history, 9001, TONIGHT, players=(0, 7)))
    made = predict_live.live_predictions(frame, MARKET, NOW)
    ridge = made[made["model"] == "ridge"].set_index("player_id")["predicted_value"]

    assert abs(ridge[0] - 8.0) < 1.5 and abs(ridge[7] - 22.0) < 1.5


def test_saved_rows_are_live_and_stamped_with_the_time_made(tmp_path):
    frame = frame_with(lambda history: upcoming(history, 9001, TONIGHT))
    made = predict_live.live_predictions(frame, MARKET, NOW)
    records = store.to_records(made, "live", MARKET, NOW)
    path = store.write(
        duckdb.connect(), records, store.run_path(str(tmp_path), "live", MARKET, NOW)
    )

    assert "prediction_mode=live/market_key=player_points/run=20261222T103000Z" in path
    assert set(records["prediction_mode"]) == {"live"}
    assert (records["predicted_at_ts"] < pd.Timestamp(TONIGHT)).all()
    assert records["prediction_id"].is_unique


def saved_history(frame):
    """A saved backtest in the warehouse's shape, where Ridge was right."""
    rows = frame[frame["is_final"]].tail(800)
    out = []
    for model, miss in (("baseline_last10", 6.0), ("ridge", 0.0), ("boosting_mean", 3.0)):
        block = rows[["player_id", "game_id"]].copy()
        block["model"] = model
        block["predicted_value"] = rows["target"] + miss
        block["actual_value"] = rows["target"]
        out.append(block)
    return pd.concat(out, ignore_index=True)


def test_blends_are_added_when_a_backtest_has_been_saved():
    frame = frame_with(lambda history: upcoming(history, 9001, TONIGHT))
    made = predict_live.live_predictions(frame, MARKET, NOW, saved_history(frame))
    by_model = made[made["player_id"] == 0].set_index("model")["predicted_value"]

    assert {"blend", "blend_mean"} <= set(made["model"])
    # Ridge was the forecast that had been right, so the blend follows it.
    assert by_model["blend_mean"] == pytest.approx(by_model["ridge"], abs=0.5)


def test_no_saved_backtest_means_no_blend_and_everything_else_as_before():
    frame = frame_with(lambda history: upcoming(history, 9001, TONIGHT))
    empty = pd.DataFrame(
        columns=["player_id", "game_id", "model", "predicted_value", "actual_value"]
    )
    made = predict_live.live_predictions(frame, MARKET, NOW, empty)

    assert not {"blend", "blend_mean"} & set(made["model"])
    assert len(made) == (len(backtest.MODELS) + 2) * 3
