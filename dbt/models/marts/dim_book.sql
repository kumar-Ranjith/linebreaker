-- Every sportsbook and prediction market that has given a line.
with seen as (
    select book_key, book_title, region, snapshot_ts from {{ ref('stg_odds_game_line') }}
    union all
    select book_key, book_title, null as region, snapshot_ts from {{ ref('stg_odds_prop_line') }}
)

select
    book_key,
    arg_max(book_title, snapshot_ts) as book_title,
    -- The Odds API lists exchanges and prediction markets (Kalshi,
    -- Polymarket) in their own region.
    coalesce(bool_or(region = 'us_ex'), false) as is_exchange
from seen
group by book_key
