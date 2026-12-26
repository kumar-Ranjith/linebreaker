"""Read the model inputs from the warehouse.

One row per player per game from ``features.fct_player_features``, with the
actual result attached for games that have been played. The feature columns
hold only what was known before tip-off; dbt tests enforce that.
"""

import duckdb
import numpy as np
import pandas as pd

# Market key -> the box score column it predicts.
MARKETS = {
    "player_points": "pts",
    "player_rebounds": "reb",
    "player_assists": "ast",
    "player_threes": "fg3m",
    "player_steals": "stl",
    "player_blocks": "blk",
    "player_turnovers": "tov",
}

FORM_STATS = ["minutes", "pts", "reb", "ast", "fg3m", "stl", "blk", "tov", "fga", "fg3a", "fta"]
# From the last 3 games to every game in the data. ``season`` starts again
# each season; ``career`` does not, so it is there on opening night.
FORM_WINDOWS = ["last3", "last5", "last10", "last20", "season", "career"]

FEATURES = (
    [f"{stat}_avg_{window}" for stat in FORM_STATS for window in FORM_WINDOWS]
    # The game just played, on its own.
    + [f"{stat}_last1" for stat in FORM_STATS]
    + [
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
)

# Rest longer than this is treated the same: a summer break is not 150 days
# "more rested" than a week off.
MAX_DAYS_REST = 10


def baseline_column(market_key: str) -> str:
    """The naive forecast every model is compared with: the last-10 average."""
    return f"{MARKETS[market_key]}_avg_last10"


def median_baseline_column(market_key: str) -> str:
    """A second naive forecast: the middle value of the last 10 games. It is
    a reference only and is not given to the models as a feature."""
    return f"{MARKETS[market_key]}_median_last10"


def load_frame(con: duckdb.DuckDBPyConnection, market_key: str, schema: str = "") -> pd.DataFrame:
    """Features for every player and game, with ``target`` and ``played``
    filled in for finished games, and ``line`` where sportsbooks posted one.
    ``schema`` is a prefix such as ``gold.`` when the warehouse file is
    attached under a name.

    ``line`` is the middle (median) of the books' main lines. Each game is
    pulled once, so there is one snapshot per book."""
    stat = MARKETS[market_key]
    frame = con.execute(
        f"""
        with lines as (
            select player_id, game_id, median(line) as line, count(distinct book_key) as books
            from {schema}marts.fct_player_prop_line
            where market_key = ? and is_main_line and player_id is not null and game_id is not null
            group by player_id, game_id
        )
        select
            f.*,
            p.{stat} as target,
            coalesce(p.played, false) as played,
            lines.line,
            lines.books as line_books
        from {schema}features.fct_player_features as f
        left join {schema}marts.fct_player_game as p
            on f.player_id = p.player_id and f.game_id = p.game_id
        left join lines
            on f.player_id = lines.player_id and f.game_id = lines.game_id
        order by f.game_ts, f.game_id, f.player_id
        """,
        [market_key],
    ).df()
    return prepare(frame)


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    """Small fixes that are the same for training and for predicting."""
    frame = frame.copy()
    frame["game_date"] = pd.to_datetime(frame["game_date"]).dt.date
    frame["days_rest"] = frame["days_rest"].clip(upper=MAX_DAYS_REST)
    for column in ("is_back_to_back", "is_home"):
        frame[column] = frame[column].astype(float)
    # A division by zero upstream would arrive as infinity, which the
    # models cannot take. Treat it as missing.
    present = [column for column in FEATURES if column in frame.columns]
    frame[present] = frame[present].replace([np.inf, -np.inf], np.nan)
    return frame


def scoreable(frame: pd.DataFrame, market_key: str) -> pd.DataFrame:
    """Rows a prediction can be made for and scored on: a finished game the
    player played in, with enough history for the baseline to exist."""
    keep = frame["is_final"] & frame["played"] & frame[baseline_column(market_key)].notna()
    return frame[keep & frame["target"].notna()]
