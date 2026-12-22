-- No team can be missing more regulars than it has, a finished game is
-- judged by its box score, and an upcoming game by the injury report.
select a.game_id, a.team_id, a.regulars, a.regulars_out, a.availability_source
from {{ ref('int_team_availability') }} as a
join {{ ref('dim_game') }} as g on a.game_id = g.game_id
where a.regulars_out > a.regulars
   or a.regulars > 15
   or a.minutes_out < 0
   or (a.regulars_out = 0 and a.minutes_out != 0)
   or (g.is_final and a.availability_source != 'box_score')
   or (not g.is_final and a.availability_source != 'injury_report')
