select
    game_id,
    game_date,
    tip_time_utc,
    season,
    status,
    is_final,
    is_postseason,
    is_postponed,
    periods,
    went_to_overtime,
    home_team_id,
    visitor_team_id as away_team_id,
    home_score,
    visitor_score as away_score
from {{ source('silver', 'game') }}
