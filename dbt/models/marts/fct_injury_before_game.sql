-- What the injury report said about each team's players before a game.
--
-- For every game, take the last report saved before tip-off (and no more
-- than 36 hours before it), then keep the players on the two teams. A player
-- who is not in that report was not listed as injured. Reports exist only
-- from the day the project started saving them, so earlier games have no rows.
with reports as (
    select distinct snapshot_ts from {{ ref('stg_injury_snapshot') }}
),

last_report as (
    select
        games.game_id,
        games.tip_time_utc,
        games.home_team_id,
        games.away_team_id,
        max(reports.snapshot_ts) as snapshot_ts
    from {{ ref('dim_game') }} as games
    join reports
        on reports.snapshot_ts < games.tip_time_utc
        and reports.snapshot_ts >= games.tip_time_utc - interval 36 hours
    group by all
)

select
    last_report.game_id,
    injuries.player_id,
    injuries.team_id,
    injuries.status,
    injuries.is_out,
    injuries.return_date,
    last_report.snapshot_ts,
    date_diff('minute', last_report.snapshot_ts, last_report.tip_time_utc) as minutes_before_tip
from last_report
join {{ ref('stg_injury_snapshot') }} as injuries
    on injuries.snapshot_ts = last_report.snapshot_ts
    and injuries.team_id in (last_report.home_team_id, last_report.away_team_id)
