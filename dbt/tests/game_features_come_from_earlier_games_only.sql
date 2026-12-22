-- Leakage test for the team features: the newest game behind a row must
-- have started before the game on the row, and on an earlier US date.
select game_id, game_ts, features_as_of_ts, home_days_rest, away_days_rest
from {{ ref('fct_game_features') }}
where features_as_of_ts >= game_ts
   or home_days_rest <= 0
   or away_days_rest <= 0
