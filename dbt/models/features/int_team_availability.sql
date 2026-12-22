-- For each team in each game: how many of its regular players were missing,
-- and how many minutes and points a game they usually bring.
--
-- A regular is a player whose latest game before this one was for this
-- team, no more than {{ var('regular_days') }} days earlier, and who averaged at least
-- {{ var('regular_minutes') }} minutes over his last 10 games. Who counts as a regular
-- uses only earlier games.
--
-- Whether a regular is missing comes from two different sources:
--   a finished game   he did not play in it (from the box score)
--   an upcoming game  the last injury report before tip-off lists him as out
-- The box score is only known after the game. That is accepted for training
-- on past seasons, which have no injury reports, and it means this feature
-- is a little cleaner in training than it is live.
with team_games as (
    select game_id, home_team_id as team_id, game_date, is_final,
        {{ game_start('tip_time_utc', 'game_date') }} as game_ts
    from {{ ref('dim_game') }}
    where not is_postponed
    union all
    select game_id, away_team_id, game_date, is_final,
        {{ game_start('tip_time_utc', 'game_date') }}
    from {{ ref('dim_game') }}
    where not is_postponed
),

regulars as (
    select
        tg.game_id,
        tg.team_id,
        tg.is_final,
        form.player_id,
        form.minutes_avg_last10,
        form.pts_avg_last10
    from team_games as tg
    join {{ ref('int_player_form') }} as form
        on form.team_id = tg.team_id
        -- his latest game before this one ...
        and form.game_ts < tg.game_ts
        and (form.next_game_ts is null or form.next_game_ts >= tg.game_ts)
        -- ... was recent, and he plays real minutes
        and form.game_date >= tg.game_date - {{ var('regular_days') }}
        and form.minutes_avg_last10 >= {{ var('regular_minutes') }}
),

marked as (
    select
        regulars.*,
        case
            when regulars.is_final then played.player_id is null
            else coalesce(report.is_out, false)
        end as is_missing
    from regulars
    left join {{ ref('fct_player_game') }} as played
        on played.game_id = regulars.game_id
        and played.player_id = regulars.player_id
        -- Playing in this game for the other side (his first game after a
        -- trade, against his old team) still leaves this team without him.
        and played.team_id = regulars.team_id
        and played.played
    left join {{ ref('fct_injury_before_game') }} as report
        on report.game_id = regulars.game_id
        and report.player_id = regulars.player_id
)

select
    game_id,
    team_id,
    case when is_final then 'box_score' else 'injury_report' end as availability_source,
    count(*) as regulars,
    count(*) filter (where is_missing) as regulars_out,
    coalesce(sum(minutes_avg_last10) filter (where is_missing), 0) as minutes_out,
    coalesce(sum(pts_avg_last10) filter (where is_missing), 0) as pts_out
from marked
group by game_id, team_id, is_final
