-- A team's form as it stood right after each game: offence, defence and pace
-- over its last 10 games. Read from the previous game's row, like player form.
with games as (
    select
        t.team_id,
        t.game_id,
        t.game_date,
        coalesce(g.tip_time_utc, t.game_date::timestamptz) as game_ts,
        t.off_rating,
        t.def_rating,
        t.game_possessions
    from {{ ref('fct_team_game') }} as t
    join {{ ref('dim_game') }} as g on t.game_id = g.game_id
    where g.is_final
)

select
    team_id,
    game_id,
    game_date,
    game_ts,
    avg(off_rating) over last_10 as off_rating_avg_last10,
    avg(def_rating) over last_10 as def_rating_avg_last10,
    avg(game_possessions) over last_10 as pace_avg_last10
from games
window last_10 as (partition by team_id order by game_ts, game_id rows between 9 preceding and current row)
