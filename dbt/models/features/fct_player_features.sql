-- One row per player per game: what was known about the player, his team and
-- his opponent before the game started. This is the input to every player
-- model, for games already played (training and backtests) and for games
-- still to come (live predictions).
--
-- The rule that keeps the future out: every feature is read from the last
-- game that tipped off BEFORE this one. The asof joins below pick, for each
-- row, the newest form row with an earlier start time. A game's own stats
-- are never in its own features.
{% set stats = var('form_stats') %}

with played_games as (
    -- Every player listed in a finished game's box score, whether he played.
    -- The source now and then lists a player in two box scores on one date
    -- (the game he played, and a did-not-play row for a former team). He
    -- can only be in one, so the row with the most minutes is kept.
    select
        f.player_id,
        f.game_id,
        f.team_id,
        f.opponent_team_id,
        f.is_home,
        f.season,
        f.game_date,
        {{ game_start('g.tip_time_utc', 'f.game_date') }} as game_ts,
        true as is_final
    from {{ ref('fct_player_game') }} as f
    join {{ ref('dim_game') }} as g on f.game_id = g.game_id
    where g.is_final
    qualify row_number() over (
        partition by f.player_id, f.game_date
        order by f.played desc, f.minutes desc, f.game_id
    ) = 1
),

upcoming_sides as (
    select game_id, season, game_date, tip_time_utc, home_team_id as team_id, away_team_id as opponent_team_id, true as is_home
    from {{ ref('dim_game') }}
    where not is_final and not is_postponed
    union all
    select game_id, season, game_date, tip_time_utc, away_team_id, home_team_id, false
    from {{ ref('dim_game') }}
    where not is_final and not is_postponed
),

upcoming_games as (
    -- For a game not yet played: the players now on each team who have
    -- been in a box score recently.
    select
        p.player_id,
        s.game_id,
        s.team_id,
        s.opponent_team_id,
        s.is_home,
        s.season,
        s.game_date,
        {{ game_start('s.tip_time_utc', 's.game_date') }} as game_ts,
        false as is_final
    from upcoming_sides as s
    join {{ ref('dim_player') }} as p
        on p.team_id = s.team_id
        and p.is_current
        and p.last_game_date >= s.game_date - {{ var('recent_days') }}
),

spine as (
    select * from played_games
    union all
    select * from upcoming_games
)

select
    spine.player_id,
    spine.game_id,
    spine.team_id,
    spine.opponent_team_id,
    spine.season,
    spine.game_date,
    spine.game_ts,
    spine.is_final,
    spine.is_home,

    -- The start time of the newest game any player feature came from.
    form.game_ts as features_as_of_ts,
    date_diff('day', form.game_date, spine.game_date) as days_rest,
    coalesce(date_diff('day', form.game_date, spine.game_date) = 1, false) as is_back_to_back,
    -- Season figures only count if the previous game was in this season.
    case when form.season = spine.season then form.games_played_season else 0 end as games_played_season,
    coalesce(form.games_in_last_10, 0) as games_in_last_10,
    {% for stat in stats %}
    form.{{ stat }}_last1,
    form.{{ stat }}_avg_last3,
    form.{{ stat }}_avg_last5,
    form.{{ stat }}_avg_last10,
    form.{{ stat }}_avg_last20,
    case when form.season = spine.season then form.{{ stat }}_avg_season end as {{ stat }}_avg_season,
    form.{{ stat }}_avg_career,
    {% endfor %}
    {% for stat in var('predicted_stats') %}
    form.{{ stat }}_median_last10,
    {% endfor %}

    team.off_rating_avg_last10 as team_off_rating_last10,
    team.pace_avg_last10 as team_pace_last10,
    opponent.def_rating_avg_last10 as opponent_def_rating_last10,
    opponent.pace_avg_last10 as opponent_pace_last10,

    -- Regular players missing from each side. A team with no regulars yet
    -- (the first games in the data) has no row, which reads as none missing.
    coalesce(team_out.regulars_out, 0) as team_regulars_out,
    coalesce(team_out.minutes_out, 0) as team_minutes_out,
    coalesce(team_out.pts_out, 0) as team_pts_out,
    coalesce(opponent_out.regulars_out, 0) as opponent_regulars_out,
    coalesce(opponent_out.minutes_out, 0) as opponent_minutes_out,
    coalesce(opponent_out.pts_out, 0) as opponent_pts_out,
    case when spine.is_final then 'box_score' else 'injury_report' end as availability_source
from spine
asof left join {{ ref('int_player_form') }} as form
    on spine.player_id = form.player_id and spine.game_ts > form.game_ts
asof left join {{ ref('int_team_form') }} as team
    on spine.team_id = team.team_id and spine.game_ts > team.game_ts
asof left join {{ ref('int_team_form') }} as opponent
    on spine.opponent_team_id = opponent.team_id and spine.game_ts > opponent.game_ts
left join {{ ref('int_team_availability') }} as team_out
    on spine.game_id = team_out.game_id and spine.team_id = team_out.team_id
left join {{ ref('int_team_availability') }} as opponent_out
    on spine.game_id = opponent_out.game_id and spine.opponent_team_id = opponent_out.team_id
