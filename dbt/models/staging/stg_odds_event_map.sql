select
    event_id,
    game_id,
    home_team_id,
    away_team_id,
    commence_time_utc,
    game_date
from {{ source('silver', 'odds_event_map') }}
