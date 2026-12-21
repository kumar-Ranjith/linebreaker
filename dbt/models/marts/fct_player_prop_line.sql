-- One row per player prop line as it stood at one snapshot before tip-off.
-- player_id is empty when the sportsbook name could not be matched for
-- certain; those rows are kept so the gap can be counted.
select
    lines.event_id,
    events.game_id,
    players.player_id,
    lines.player_name,
    lines.market_key,
    lines.book_key,
    lines.line,
    lines.over_price,
    lines.under_price,
    lines.is_main_line,
    lines.snapshot_ts,
    lines.commence_time_utc
from {{ ref('stg_odds_prop_line') }} as lines
left join {{ ref('stg_odds_event_map') }} as events on lines.event_id = events.event_id
left join {{ ref('stg_odds_player_map') }} as players
    on lines.event_id = players.event_id and lines.player_name = players.player_name
