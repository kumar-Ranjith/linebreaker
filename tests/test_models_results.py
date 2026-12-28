"""Tests for the results report. Every number is made up."""

import json
from datetime import date

import pytest

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("sklearn")

import pandas as pd  # noqa: E402

from models import results  # noqa: E402


def player_rows():
    """Two player games in the backtest and one live. The model misses by 1
    and 3, the baseline by 4 and 4, the line (first game only) by 2."""
    base = {"market_key": "player_points", "model": "ridge", "game_date": date(2026, 12, 1)}
    return pd.DataFrame(
        [
            base
            | {
                "prediction_mode": "backtest",
                "player_id": 1,
                "game_id": 1,
                "predicted_value": 21.0,
                "actual_value": 20.0,
                "baseline_value": 16.0,
                "line_value": 18.0,
                "minutes_avg_last10": 34.0,
            },
            base
            | {
                "prediction_mode": "backtest",
                "player_id": 2,
                "game_id": 1,
                "predicted_value": 7.0,
                "actual_value": 10.0,
                "baseline_value": 6.0,
                "line_value": None,
                "minutes_avg_last10": 12.0,
            },
            base
            | {
                "prediction_mode": "live",
                "player_id": 1,
                "game_id": 2,
                "predicted_value": 15.0,
                "actual_value": 10.0,
                "baseline_value": None,
                "line_value": None,
                "minutes_avg_last10": None,
            },
        ]
    )


def team_rows():
    """Two finished games. The model gave the home team 0.8 and 0.4; it won
    the first and lost the second. Only the first has a moneyline."""
    rows = []
    for game_id, chance, won, line, exchange in [
        (1, 0.8, 1.0, 0.7, 0.6),
        (2, 0.4, 0.0, None, None),
    ]:
        rows.append(
            {
                "prediction_mode": "backtest",
                "market_key": "h2h",
                "model": "logistic",
                "game_id": game_id,
                "game_date": date(2026, 12, game_id),
                "predicted_value": chance,
                "actual_value": won,
                "baseline_value": 0.5,
                "line_value": line,
                "exchange_value": exchange,
            }
        )
    return pd.DataFrame(rows)


def test_live_and_backtest_are_counted_apart():
    table = results.coverage(player_rows()).set_index("prediction_mode")
    assert table.loc["backtest", "predictions"] == 2
    assert table.loc["backtest", "games"] == 1
    assert table.loc["live", "predictions"] == 1


def test_model_and_baseline_error_are_taken_on_the_same_rows():
    table = results.error_against_baseline(player_rows())
    # The live row has no baseline, so it is not compared at all.
    assert list(table["prediction_mode"]) == ["backtest"]
    row = table.iloc[0]
    assert row["predictions"] == 2
    assert row["mae"] == pytest.approx(2.0)
    assert row["baseline_mae"] == pytest.approx(4.0)
    assert row["difference_pct"] == pytest.approx(-50.0)


def test_the_line_comparison_uses_only_rows_with_a_line():
    table = results.error_against_line(player_rows())
    assert len(table) == 1
    row = table.iloc[0]
    assert row["predictions"] == 1
    assert row["mae"] == pytest.approx(1.0)
    assert row["line_mae"] == pytest.approx(2.0)
    # The model said over 18 and the player went over.
    assert row["sides_taken"] == 1
    assert row["side_hit_rate"] == pytest.approx(1.0)


def test_a_result_exactly_on_the_line_takes_no_side():
    rows = player_rows().iloc[[0]].assign(actual_value=18.0)
    row = results.error_against_line(rows).iloc[0]
    assert row["sides_taken"] == 0
    assert pd.isna(row["side_hit_rate"])


def test_team_line_table_scores_the_prediction_markets_where_they_have_a_number():
    # Three games with a books total of 220; the model says 222 each time.
    # Only the first two also have a prediction market total.
    rows = pd.DataFrame(
        {
            "prediction_mode": "backtest",
            "market_key": "totals",
            "model": "ridge",
            "game_id": [1, 2, 3],
            "predicted_value": 222.0,
            "actual_value": [225.0, 215.0, 220.0],
            "baseline_value": 210.0,
            "line_value": 220.0,
            "exchange_value": [224.0, 218.0, None],
        }
    )
    row = results.error_against_line(rows).iloc[0]
    assert row["predictions"] == 3
    assert row["line_mae"] == pytest.approx(10 / 3)
    assert row["exchange_games"] == 2
    assert row["exchange_mae"] == pytest.approx(2.0)
    # On those two games only: the model misses by 3 and 7, the books by 5 and 5.
    assert row["mae_same_games"] == pytest.approx(5.0)
    assert row["line_mae_same_games"] == pytest.approx(5.0)


def test_player_line_table_has_no_prediction_market_columns():
    assert "exchange_mae" not in results.error_against_line(player_rows()).columns


def test_players_are_grouped_by_recent_minutes():
    table = results.error_by_minutes(player_rows()).set_index("minutes_group")
    assert table.loc["32 and up", "mae"] == pytest.approx(1.0)
    assert table.loc["under 15", "mae"] == pytest.approx(3.0)
    assert "15 to 25" not in table.index


def test_win_chances_are_scored_on_all_games_and_again_where_a_moneyline_exists():
    table = results.win_probability(team_rows()).set_index(["games_covered", "source"])
    # (0.2^2 + 0.4^2) / 2
    assert table.loc[("all", "logistic"), "brier"] == pytest.approx(0.10)
    assert table.loc[("all", "logistic"), "games"] == 2
    with_line = "games with a moneyline"
    assert table.loc[(with_line, "logistic"), "brier"] == pytest.approx(0.04)
    assert table.loc[(with_line, "sportsbooks"), "brier"] == pytest.approx(0.09)
    assert table.loc[(with_line, "prediction_markets"), "brier"] == pytest.approx(0.16)


def test_models_and_books_are_scored_on_the_games_every_model_forecast():
    # Two games with a moneyline. A second model, added later, only has the
    # second game, so the moneyline rows must all use that game alone.
    rows = team_rows()
    rows["line_value"] = [0.7, 0.3]
    late = rows[rows["game_id"] == 2].assign(model="blend", predicted_value=0.1)
    table = results.win_probability(pd.concat([rows, late])).set_index(["games_covered", "source"])
    with_line = "games with a moneyline"
    assert table.loc[(with_line, "logistic"), "games"] == 1
    assert table.loc[(with_line, "blend"), "games"] == 1
    assert table.loc[(with_line, "sportsbooks"), "games"] == 1
    assert table.loc[(with_line, "logistic"), "brier"] == pytest.approx(0.16)
    assert table.loc[(with_line, "sportsbooks"), "brier"] == pytest.approx(0.09)
    # Every game still counts in the rows for all games.
    assert table.loc[("all", "logistic"), "games"] == 2


def test_empty_tables_do_not_break_the_report_pieces(tmp_path):
    empty_players = player_rows().iloc[0:0]
    assert results.error_against_baseline(empty_players).empty
    assert results.error_against_line(empty_players).empty
    assert results.error_by_minutes(empty_players).empty
    assert results.win_probability(team_rows().iloc[0:0]).empty
    assert results.markdown_table(empty_players) == "_No rows yet._\n"
    chart = results.plot_error_against_baseline(
        results.error_against_baseline(empty_players), "live", tmp_path / "none.png"
    )
    assert chart is None


def test_markdown_table_rounds_numbers_and_leaves_gaps_empty():
    table = pd.DataFrame(
        {"model": ["ridge"], "games": [1200], "mae": [4.5678], "line": [float("nan")]}
    )
    text = results.markdown_table(table)
    assert "| ridge | 1,200 | 4.568 |  |" in text


def test_market_names_are_shortened_for_charts():
    assert results.short_market("player_points_rebounds") == "points + rebounds"
    assert results.short_market("player_fantasy_draftkings") == "fantasy, draftkings"


def test_the_report_is_written_from_a_warehouse_and_holds_no_player_rows(tmp_path):
    con = duckdb.connect()
    con.execute("create schema marts; create schema features")
    players = player_rows().rename(columns={"model": "model_name"})
    teams = team_rows().rename(columns={"model": "model_name"})
    games = pd.DataFrame({"game_id": [1, 2], "game_date": [date(2026, 12, 1), date(2026, 12, 2)]})
    features = players[["player_id", "game_id", "minutes_avg_last10"]]
    con.register("players", players.drop(columns=["game_date", "minutes_avg_last10"]))
    con.register("teams", teams.drop(columns=["game_date"]))
    con.register("games", games)
    con.register("feature_rows", features)
    con.execute("create table marts.fct_prediction_score as select * from players")
    con.execute("create table marts.fct_game_prediction_score as select * from teams")
    con.execute("create table marts.dim_game as select * from games")
    con.execute("create table features.fct_player_features as select * from feature_rows")

    written = results.write_report(con, tmp_path / "results")

    names = {path.name for path in written}
    assert "results.md" in names
    assert "player_error_backtest.png" in names
    assert "win_probability_calibration_backtest.png" in names
    text = (tmp_path / "results" / "results.md").read_text()
    assert "## Backtest" in text and "## Live" in text
    assert "player_id" not in text

    # The JSON file holds the same tables and, like the report, no player rows.
    assert "results.json" in names
    raw = (tmp_path / "results" / "results.json").read_text()
    assert "player_id" not in raw and "NaN" not in raw
    saved = json.loads(raw)
    assert saved["baselines"] == ["baseline_last10", "baseline_median10"]
    backtest = [
        row
        for row in saved["player_error_against_baseline"]
        if row["prediction_mode"] == "backtest"
    ]
    assert backtest == [
        {
            "prediction_mode": "backtest",
            "market_key": "player_points",
            "model": "ridge",
            "predictions": 2,
            "mae": 2.0,
            "baseline_mae": 4.0,
            "difference_pct": -50.0,
        }
    ]
    assert saved["player_coverage"][0]["first_date"] == "2026-12-01"
    assert set(saved["win_probability_calibration"]) == {"backtest", "live"}


def test_json_rows_turn_gaps_into_null_and_round_numbers():
    table = pd.DataFrame(
        {"model": ["ridge"], "games": [3], "mae": [1.23456789], "line_mae": [float("nan")]}
    )
    assert results.table_records(table) == [
        {"model": "ridge", "games": 3, "mae": 1.2346, "line_mae": None}
    ]
