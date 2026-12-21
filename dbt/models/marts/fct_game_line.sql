-- One row per game line as it stood at one snapshot before tip-off.
-- A moneyline or spread row belongs to a team; a total row (over or under)
-- has no team. game_id stays empty until the game itself is in the lake.
select
    lines.event_id,
    events.game_id,
    lines.market_key,
    lines.book_key,
    lines.outcome_side,
    case lines.outcome_side
        when 'home' then events.home_team_id
        when 'away' then events.away_team_id
    end as team_id,
    lines.point as line,
    lines.price,
    lines.snapshot_ts,
    lines.commence_time_utc
from {{ ref('stg_odds_game_line') }} as lines
left join {{ ref('stg_odds_event_map') }} as events on lines.event_id = events.event_id
