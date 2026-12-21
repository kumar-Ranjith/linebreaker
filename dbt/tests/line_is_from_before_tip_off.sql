-- Every saved line must be a pregame line.
select event_id, snapshot_ts, commence_time_utc from {{ ref('fct_game_line') }}
where snapshot_ts >= commence_time_utc
union all
select event_id, snapshot_ts, commence_time_utc from {{ ref('fct_player_prop_line') }}
where snapshot_ts >= commence_time_utc
