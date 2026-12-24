-- No team can be missing more regulars than it has, a finished game is
-- judged by its box score, and an upcoming game by the injury report.
--
-- The limit on regulars is 20, not the 15 of a standard roster. A regular
-- stays counted for {{ var('regular_days') }} days after his last game, so a team that loses
-- many players late in a season and plays their replacements real minutes
-- can show more regulars than it has roster places (18 was seen once in
-- four seasons). The limit is there to catch a join that repeats players.
select a.game_id, a.team_id, a.regulars, a.regulars_out, a.availability_source
from {{ ref('int_team_availability') }} as a
join {{ ref('dim_game') }} as g on a.game_id = g.game_id
where a.regulars_out > a.regulars
   or a.regulars > 20
   or a.minutes_out < 0
   or (a.regulars_out = 0 and a.minutes_out != 0)
   or (g.is_final and a.availability_source != 'box_score')
   or (not g.is_final and a.availability_source != 'injury_report')
