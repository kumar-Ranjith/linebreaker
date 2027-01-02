-- One row per player, game and stat, for every game that has a live
-- prediction: the reading a person would want before tip-off, and the
-- result once the game is over.
--
-- Next to the prediction sit the sportsbook line (where one was saved), the
-- player's recent form, how he has done against this opponent, and two
-- track records for this player and stat: how far the model has missed
-- before, and how far the line has. Every track record and every matchup
-- number is counted from games that started BEFORE this one, so a finished
-- game's row still reads as it did before tip-off.
--
-- Sportsbook lines exist for points only, and only since the project
-- started saving them, so the line's track record is short.
{% set stat_markets = var('stat_markets') %}
{% set headline = var('headline_model') %}
{% set average = var('average_model') %}

with games as (
    select
        game_id,
        game_date,
        tip_time_utc,
        is_final,
        {{ game_start('tip_time_utc', 'game_date') }} as game_ts
    from {{ ref('dim_game') }}
),

-- The headline model's live prediction, with the forecast of his average
-- and the two naive baselines that were saved in the same run.
live as (
    select
        player_id,
        game_id,
        market_key,
        max(predicted_value) filter (where model_name = '{{ headline }}') as predicted_value,
        max(predicted_at_ts) filter (where model_name = '{{ headline }}') as predicted_at_ts,
        max(predicted_value) filter (where model_name = '{{ average }}') as expected_value,
        max(predicted_value) filter (where model_name = 'baseline_last10') as avg_last10,
        max(predicted_value) filter (where model_name = 'baseline_median10') as median_last10
    from {{ ref('fct_prediction') }}
    where prediction_mode = 'live'
      and market_key in ({% for market in stat_markets %}'{{ market }}'{{ ", " if not loop.last }}{% endfor %})
    group by player_id, game_id, market_key
    having max(predicted_value) filter (where model_name = '{{ headline }}') is not null
),

-- The middle of the books' main lines, as in fct_prediction_score.
line as (
    select
        player_id,
        game_id,
        market_key,
        median(line) as line_value,
        count(distinct book_key) as line_books,
        max(snapshot_ts) as line_snapshot_ts
    from {{ ref('fct_player_prop_line') }}
    where is_main_line and player_id is not null and game_id is not null
    group by player_id, game_id, market_key
),

-- What each player did in each finished game he played, one row per stat.
stat_long as (
    {% for market, stat in stat_markets.items() %}
    select
        f.player_id, f.game_id, f.opponent_team_id, g.game_ts,
        '{{ market }}' as market_key, f.{{ stat }}::double as actual_value
    from {{ ref('fct_player_game') }} as f
    join games as g on f.game_id = g.game_id
    where g.is_final and f.played
    {{ "union all" if not loop.last }}
    {% endfor %}
),

-- One scored headline prediction per player, game and stat. A game can
-- have both a live and a backtest prediction; the live one is the real one.
scored as (
    select s.*, g.game_ts
    from {{ ref('fct_prediction_score') }} as s
    join games as g on s.game_id = g.game_id
    where s.model_name = '{{ headline }}'
    qualify row_number() over (
        partition by s.player_id, s.game_id, s.market_key
        order by (s.prediction_mode = 'live') desc
    ) = 1
),

side as (
    select
        player_id, game_id, team_id, opponent_team_id, is_home,
        days_rest, is_back_to_back, minutes_avg_last10
    from {{ ref('fct_player_features') }}
),

track as (
    select
        live.player_id,
        live.game_id,
        live.market_key,
        count(*) as model_games,
        avg(scored.abs_error) as model_avg_miss,
        -- Above zero: the model has tended to predict too high for him.
        avg(scored.predicted_value - scored.actual_value) as model_avg_lean,
        count(scored.line_value) as line_games,
        avg(scored.line_abs_error) as line_avg_miss,
        avg(scored.line_value - scored.actual_value) as line_avg_lean,
        avg((scored.actual_value > scored.line_value)::int)
            filter (where scored.line_value is not null) as went_over_line_rate,
        -- The model's miss on the same games the line has, for a fair pair.
        avg(scored.abs_error) filter (where scored.line_value is not null) as model_avg_miss_line_games,
        max(scored.game_ts) as track_last_game_ts
    from live
    join games on live.game_id = games.game_id
    join scored
        on scored.player_id = live.player_id
        and scored.market_key = live.market_key
        and scored.game_ts < games.game_ts
    group by live.player_id, live.game_id, live.market_key
),

versus as (
    select
        live.player_id,
        live.game_id,
        live.market_key,
        count(*) as opponent_games,
        avg(stat_long.actual_value) as opponent_avg,
        max(stat_long.game_ts) as opponent_last_game_ts
    from live
    join games on live.game_id = games.game_id
    join side on side.player_id = live.player_id and side.game_id = live.game_id
    join stat_long
        on stat_long.player_id = live.player_id
        and stat_long.market_key = live.market_key
        and stat_long.opponent_team_id = side.opponent_team_id
        and stat_long.game_ts < games.game_ts
    group by live.player_id, live.game_id, live.market_key
),

injury as (
    select game_id, player_id, any_value(status) as injury_status, bool_or(is_out) as is_listed_out
    from {{ ref('fct_injury_before_game') }}
    group by game_id, player_id
),

player as (
    select player_id, any_value(full_name) as player_name, any_value(position) as position
    from {{ ref('dim_player') }}
    where is_current
    group by player_id
)

select
    live.player_id,
    live.game_id,
    live.market_key,
    games.game_date,
    games.tip_time_utc,
    games.is_final,
    player.player_name,
    player.position,
    team.abbreviation as team,
    opponent.abbreviation as opponent,
    side.is_home,
    side.days_rest,
    side.is_back_to_back,
    side.minutes_avg_last10,
    injury.injury_status,
    coalesce(injury.is_listed_out, false) as is_listed_out,

    live.predicted_value,
    live.predicted_at_ts,
    -- His forecast average, which can sit between whole numbers.
    live.expected_value,
    line.line_value,
    line.line_books,
    line.line_snapshot_ts,
    live.predicted_value - line.line_value as prediction_minus_line,
    live.avg_last10,
    live.median_last10,

    coalesce(versus.opponent_games, 0) as opponent_games,
    versus.opponent_avg,
    versus.opponent_last_game_ts,

    coalesce(track.model_games, 0) as model_games,
    track.model_avg_miss,
    track.model_avg_lean,
    coalesce(track.line_games, 0) as line_games,
    track.line_avg_miss,
    track.line_avg_lean,
    track.went_over_line_rate,
    track.model_avg_miss_line_games,
    track.track_last_game_ts,

    -- Filled in once the game is final and the player played.
    result.actual_value,
    abs(live.predicted_value - result.actual_value) as abs_error,
    abs(line.line_value - result.actual_value) as line_abs_error
from live
join games on live.game_id = games.game_id
-- A saved prediction is never deleted. If the player is no longer part of
-- the game (he changed team after it was saved, or is not in the box
-- score), his row in the feature table is gone; the inner join drops that
-- leftover prediction.
join side on side.player_id = live.player_id and side.game_id = live.game_id
left join player on player.player_id = live.player_id
left join {{ ref('dim_team') }} as team on team.team_id = side.team_id
left join {{ ref('dim_team') }} as opponent on opponent.team_id = side.opponent_team_id
left join line
    on line.player_id = live.player_id and line.game_id = live.game_id and line.market_key = live.market_key
left join track
    on track.player_id = live.player_id and track.game_id = live.game_id and track.market_key = live.market_key
left join versus
    on versus.player_id = live.player_id and versus.game_id = live.game_id and versus.market_key = live.market_key
left join injury on injury.player_id = live.player_id and injury.game_id = live.game_id
left join stat_long as result
    on result.player_id = live.player_id and result.game_id = live.game_id and result.market_key = live.market_key
