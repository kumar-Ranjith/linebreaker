-- Leakage test 3. It does not rely on tip-off times: the newest game behind
-- a row's features must be on an earlier US date than the game on the row,
-- so rest is always at least one day.
select player_id, game_id, game_date, features_as_of_ts, days_rest
from {{ ref('fct_player_features') }}
where days_rest <= 0
   or (features_as_of_ts at time zone 'America/New_York')::date >= game_date
