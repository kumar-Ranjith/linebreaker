-- Team points summed from player rows must equal the final score.
select t.team_id, t.game_id, t.pts, g.home_score, g.away_score
from {{ ref('fct_team_game') }} as t
join {{ ref('dim_game') }} as g on t.game_id = g.game_id
where g.is_final
  and t.pts != case when t.is_home then g.home_score else g.away_score end
