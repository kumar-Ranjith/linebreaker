select
    event_id,
    player_name,
    player_id,
    match_method
from {{ source('silver', 'odds_player_map') }}
