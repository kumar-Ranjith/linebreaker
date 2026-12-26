-- A team's form as it stood right after each game: offence, defence and pace
-- over its last 10 games, plus two longer views of how good the team is
-- (this season so far, and its last 30 games, which can reach back into the
-- season before). Read from the previous game's row, like player form.
with games as (
    select
        t.team_id,
        t.game_id,
        t.game_date,
        g.season,
        {{ game_start('g.tip_time_utc', 't.game_date') }} as game_ts,
        t.off_rating,
        t.def_rating,
        t.game_possessions,
        t.pts,
        t.opponent_pts,
        t.won
    from {{ ref('fct_team_game') }} as t
    join {{ ref('dim_game') }} as g on t.game_id = g.game_id
    where g.is_final
)

select
    team_id,
    game_id,
    game_date,
    season,
    game_ts,
    avg(off_rating) over last_10 as off_rating_avg_last10,
    avg(def_rating) over last_10 as def_rating_avg_last10,
    avg(game_possessions) over last_10 as pace_avg_last10,
    avg(pts) over last_10 as pts_avg_last10,
    avg(opponent_pts) over last_10 as opponent_pts_avg_last10,
    avg(won::int) over last_10 as win_rate_last10,
    count(*) over last_10 as games_in_last_10,
    count(*) over season_to_date as games_played_season,
    avg(pts) over season_to_date as pts_avg_season,
    avg(opponent_pts) over season_to_date as opponent_pts_avg_season,
    avg(pts - opponent_pts) over season_to_date as margin_avg_season,
    -- Fewer than 5 games is too few to call a long-run level.
    case when count(*) over last_30 >= 5 then avg(pts) over last_30 end as pts_avg_last30,
    case when count(*) over last_30 >= 5 then avg(opponent_pts) over last_30 end as opponent_pts_avg_last30,
    case when count(*) over last_30 >= 5 then avg(pts - opponent_pts) over last_30 end as margin_avg_last30
from games
window
    last_10 as (partition by team_id order by game_ts, game_id rows between 9 preceding and current row),
    last_30 as (partition by team_id order by game_ts, game_id rows between 29 preceding and current row),
    season_to_date as (partition by team_id, season order by game_ts, game_id rows between unbounded preceding and current row)
