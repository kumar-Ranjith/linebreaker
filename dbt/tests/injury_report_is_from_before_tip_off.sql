-- A model may only see what was known before the game started.
select game_id, player_id, minutes_before_tip
from {{ ref('fct_injury_before_game') }}
where minutes_before_tip <= 0 or minutes_before_tip > 36 * 60
