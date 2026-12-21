select
    game_id,
    game_date,
    season,
    is_postseason,
    home_team_id,
    away_team_id,
    tip_time_utc,
    is_final,
    went_to_overtime,
    home_score,
    away_score
from {{ ref('stg_game') }}
