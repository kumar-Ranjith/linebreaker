-- Leakage test 1. The newest game behind a row's features must have started
-- before the game on the row.
select player_id, game_id, game_ts, features_as_of_ts
from {{ ref('fct_player_features') }}
where features_as_of_ts >= game_ts
