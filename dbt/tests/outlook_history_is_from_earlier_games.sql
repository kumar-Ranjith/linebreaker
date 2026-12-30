-- A player's track record and matchup numbers must come from games that
-- started before the game they sit next to. Otherwise a finished game's
-- row would know its own result.
select o.player_id, o.game_id, o.market_key
from {{ ref('fct_player_outlook') }} as o
join {{ ref('dim_game') }} as g on o.game_id = g.game_id
where o.track_last_game_ts >= {{ game_start('g.tip_time_utc', 'g.game_date') }}
   or o.opponent_last_game_ts >= {{ game_start('g.tip_time_utc', 'g.game_date') }}
