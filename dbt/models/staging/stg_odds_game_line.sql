select
    event_id,
    book_key,
    book_title,
    region,
    market_key,
    outcome_name,
    outcome_side,
    price,
    point,
    snapshot_ts,
    commence_time_utc
from {{ source('silver', 'odds_game_line') }}
