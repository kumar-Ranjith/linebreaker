"""The per-player page: who is listed, what the night summary says, what the page shows."""

import re
from datetime import UTC, date, datetime

import pandas as pd

from models import outlook

TIP = pd.Timestamp("2026-12-30 00:30", tz="UTC")


def row(player_id, market="player_points", **changes):
    base = {
        "player_id": player_id,
        "game_id": 1,
        "market_key": market,
        "game_date": date(2026, 12, 29),
        "tip_time_utc": TIP,
        "is_final": False,
        "player_name": f"Player {player_id}",
        "position": "G",
        "team": "AAA",
        "opponent": "BBB",
        "is_home": True,
        "days_rest": 2,
        "is_back_to_back": False,
        "minutes_avg_last10": 30.0,
        "injury_status": None,
        "is_listed_out": False,
        "predicted_value": 20.0,
        "expected_value": 20.5,
        "predicted_at_ts": TIP - pd.Timedelta(hours=8),
        "line_value": 21.5,
        "line_books": 5,
        "line_snapshot_ts": TIP - pd.Timedelta(hours=1),
        "prediction_minus_line": -1.5,
        "avg_last10": 19.0,
        "median_last10": 18.0,
        "opponent_games": 3,
        "opponent_avg": 22.0,
        "model_games": 100,
        "model_avg_miss": 5.0,
        "model_avg_lean": 0.2,
        "line_games": 4,
        "line_avg_miss": 4.0,
        "line_avg_lean": -0.5,
        "went_over_line_rate": 0.5,
        "model_avg_miss_line_games": 4.5,
        "actual_value": None,
        "abs_error": None,
        "line_abs_error": None,
    }
    return base | changes


def frame(rows):
    return pd.DataFrame(rows).astype(
        {"actual_value": "float64", "abs_error": "float64", "line_abs_error": "float64"}
    )


def test_a_player_listed_out_is_not_shown_for_an_upcoming_game():
    table = outlook.players(frame([row(1), row(2, is_listed_out=True)]))
    assert list(table["player_id"]) == [1]


def test_a_bench_player_is_shown_only_if_he_has_a_line():
    rows = [
        row(1, minutes_avg_last10=8.0, line_value=None),
        row(2, minutes_avg_last10=8.0, line_value=6.5),
    ]
    assert list(outlook.players(frame(rows))["player_id"]) == [2]


def test_a_finished_game_lists_only_players_who_played():
    rows = [
        row(1, is_final=True, actual_value=25.0, abs_error=5.0, line_abs_error=3.5),
        row(
            2,
            is_final=True,
            is_listed_out=True,
            actual_value=11.0,
            abs_error=9.0,
            line_abs_error=10.5,
        ),
        row(3, is_final=True),
    ]
    assert list(outlook.players(frame(rows))["player_id"]) == [1, 2]


def test_the_other_stats_sit_beside_the_points_row():
    rows = [row(1), row(1, market="player_rebounds", predicted_value=7.0, expected_value=7.4)]
    table = outlook.players(frame(rows))
    assert len(table) == 1
    # The other stats show the forecast average, not the typical game.
    assert table.iloc[0]["REB_predicted"] == 7.4
    assert pd.isna(table.iloc[0]["AST_predicted"])


def test_night_summary_uses_only_players_with_a_line():
    rows = [
        row(1, is_final=True, actual_value=25.0, abs_error=5.0, line_abs_error=3.5),
        row(2, is_final=True, actual_value=10.0, abs_error=1.0, line_abs_error=2.5),
        row(3, is_final=True, line_value=None, actual_value=4.0, abs_error=16.0),
    ]
    summary = outlook.night_summary(outlook.players(frame(rows)))
    assert summary == {"players": 2, "model_avg_miss": 3.0, "line_avg_miss": 3.0}


def test_night_summary_is_empty_without_lines():
    rows = [row(1, is_final=True, line_value=None, actual_value=4.0, abs_error=16.0)]
    assert outlook.night_summary(outlook.players(frame(rows))) is None


def test_the_page_carries_the_disclaimer_and_makes_no_pick():
    rows = [
        row(1, player_name="A <b>Name</b>", injury_status="Questionable"),
        row(
            2,
            game_id=2,
            game_date=date(2026, 12, 28),
            is_final=True,
            actual_value=25.0,
            abs_error=5.0,
            line_abs_error=3.5,
        ),
    ]
    page = outlook.render(outlook.players(frame(rows)), datetime(2026, 12, 29, 20, 0, tzinfo=UTC))
    assert "not account for everything" in page
    assert "betting or financial advice" in page
    assert "A &lt;b&gt;Name&lt;/b&gt;" in page and "<b>Name</b>" not in page
    assert "Questionable" in page
    assert "-1.5" in page  # the gap, as a plain number
    assert "the model missed by 5.00 points" in page
    visible = re.sub(r"<style>.*?</style>|<[^>]+>", " ", page, flags=re.S).lower()
    for word in ("over", "under", "bet on", "pick", "lock", "edge"):
        assert not re.search(rf"\b{word}\b", visible), word


def test_the_page_says_so_when_no_line_is_saved_yet():
    page = outlook.render(
        outlook.players(
            frame([row(1, line_value=None, prediction_minus_line=None, line_snapshot_ts=None)])
        ),
        datetime(2026, 12, 29, 20, 0, tzinfo=UTC),
    )
    assert "No lines have been saved for these games yet." in page


def test_an_empty_table_still_makes_a_page():
    page = outlook.render(
        outlook.players(pd.DataFrame()), datetime(2026, 12, 29, 20, 0, tzinfo=UTC)
    )
    assert "No upcoming games have a prediction yet." in page


def test_the_fragment_has_the_tables_but_not_the_page_around_them():
    table = outlook.players(frame([row(1)]))
    fragment = outlook.render_fragment(table, datetime(2026, 12, 29, 20, 0, tzinfo=UTC))
    assert "<table>" in fragment and "Updated December 29, 2026, 3:00 PM ET." in fragment
    assert "Lines as they stood at 6:30 PM ET." in fragment
    assert "<html" not in fragment and "<style" not in fragment and "<h1" not in fragment
    assert fragment in outlook.render(table, datetime(2026, 12, 29, 20, 0, tzinfo=UTC))
