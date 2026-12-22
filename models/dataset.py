"""Read the model inputs from the warehouse.

One row per player per game from ``features.fct_player_features``, with the
actual result attached for games that have been played. The feature columns
hold only what was known before tip-off; dbt tests enforce that.
"""

import duckdb
import pandas as pd

# Market key -> the box score column it predicts.
MARKETS = {
    "player_points": "pts",
}

FORM_STATS = ["minutes", "pts", "reb", "ast", "fg3m", "stl", "blk", "tov", "fga", "fg3a", "fta"]
FORM_WINDOWS = ["last5", "last10", "season"]

FEATURES = [f"{stat}_avg_{window}" for stat in FORM_STATS for window in FORM_WINDOWS] + [
    "days_rest",
    "is_back_to_back",
    "is_home",
    "games_played_season",
    "games_in_last_10",
    "team_off_rating_last10",
    "team_pace_last10",
    "opponent_def_rating_last10",
    "opponent_pace_last10",
    "team_regulars_out",
    "team_minutes_out",
    "team_pts_out",
    "opponent_regulars_out",
    "opponent_minutes_out",
    "opponent_pts_out",
]

# Rest longer than this is treated the same: a summer break is not 150 days
# "more rested" than a week off.
MAX_DAYS_REST = 10


def baseline_column(market_key: str) -> str:
    """The naive forecast every model is compared with: the last-10 average."""
    return f"{MARKETS[market_key]}_avg_last10"


def load_frame(con: duckdb.DuckDBPyConnection, market_key: str, schema: str = "") -> pd.DataFrame:
    """Features for every player and game, with ``target`` and ``played``
    filled in for finished games. ``schema`` is a prefix such as ``gold.``
    when the warehouse file is attached under a name."""
    stat = MARKETS[market_key]
    frame = con.execute(
        f"""
        select
            f.*,
            p.{stat} as target,
            coalesce(p.played, false) as played
        from {schema}features.fct_player_features as f
        left join {schema}marts.fct_player_game as p
            on f.player_id = p.player_id and f.game_id = p.game_id
        order by f.game_ts, f.game_id, f.player_id
        """
    ).df()
    return prepare(frame)


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    """Small fixes that are the same for training and for predicting."""
    frame = frame.copy()
    frame["game_date"] = pd.to_datetime(frame["game_date"]).dt.date
    frame["days_rest"] = frame["days_rest"].clip(upper=MAX_DAYS_REST)
    for column in ("is_back_to_back", "is_home"):
        frame[column] = frame[column].astype(float)
    return frame


def scoreable(frame: pd.DataFrame, market_key: str) -> pd.DataFrame:
    """Rows a prediction can be made for and scored on: a finished game the
    player played in, with enough history for the baseline to exist."""
    keep = frame["is_final"] & frame["played"] & frame[baseline_column(market_key)].notna()
    return frame[keep & frame["target"].notna()]
