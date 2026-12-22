-- Leakage test 2. Work out two features again a different way, with no
-- window functions: join every row to the games the player played strictly
-- before it, keep the last 10, and average. If a feature ever included the
-- game being predicted, or a later one, the two numbers would differ.
with earlier as (
    select
        f.player_id,
        f.game_id,
        p.pts,
        p.minutes,
        row_number() over (
            partition by f.player_id, f.game_id
            order by coalesce(g.tip_time_utc, p.game_date::timestamptz) desc, p.game_id desc
        ) as games_back
    from {{ ref('fct_player_features') }} as f
    join {{ ref('fct_player_game') }} as p
        on p.player_id = f.player_id and p.played
    join {{ ref('dim_game') }} as g
        on g.game_id = p.game_id and g.is_final
    where coalesce(g.tip_time_utc, p.game_date::timestamptz) < f.game_ts
),

recount as (
    select
        player_id,
        game_id,
        avg(pts) filter (where games_back <= 10) as pts_avg_last10,
        avg(minutes) filter (where games_back <= 5) as minutes_avg_last5
    from earlier
    group by player_id, game_id
)

select f.player_id, f.game_id, f.pts_avg_last10, r.pts_avg_last10 as recounted
from {{ ref('fct_player_features') }} as f
left join recount as r on f.player_id = r.player_id and f.game_id = r.game_id
where abs(coalesce(f.pts_avg_last10, -1) - coalesce(r.pts_avg_last10, -1)) > 1e-9
   or abs(coalesce(f.minutes_avg_last5, -1) - coalesce(r.minutes_avg_last5, -1)) > 1e-9
