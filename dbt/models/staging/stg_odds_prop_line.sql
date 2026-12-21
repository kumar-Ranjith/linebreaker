select
    event_id,
    book_key,
    book_title,
    market_key,
    player_name,
    line,
    over_price,
    under_price,
    is_main_line,
    snapshot_ts,
    commence_time_utc
from {{ source('silver', 'odds_prop_line') }}
