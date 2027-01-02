-- A player is shown in one game a day. Two would mean a prediction saved
-- before a team change is still being shown next to the one that replaced it.
select player_id, game_date, count(distinct game_id) as games
from {{ ref('fct_player_outlook') }}
group by player_id, game_date
having count(distinct game_id) > 1
