-- One row per game, played or upcoming: what was known about the two teams
-- before it started. The input to the team models (total points, margin,
-- who wins).
--
-- As in the player features, each team's form is read from the last game it
-- finished BEFORE this one, with an asof join on start time. The three
-- baseline columns are the naive forecasts the team models are scored
-- against; they use nothing but each team's last 10 games.
with games as (
    select
        game_id,
        game_date,
        season,
        is_final,
        home_team_id,
        away_team_id,
        {{ game_start('tip_time_utc', 'game_date') }} as game_ts
    from {{ ref('dim_game') }}
    where not is_postponed
)

select
    games.game_id,
    games.game_date,
    games.season,
    games.game_ts,
    games.is_final,
    games.home_team_id,
    games.away_team_id,
    -- The start time of the newest game any feature came from.
    greatest(home.game_ts, away.game_ts) as features_as_of_ts,

    home.off_rating_avg_last10 as home_off_rating_last10,
    home.def_rating_avg_last10 as home_def_rating_last10,
    home.pace_avg_last10 as home_pace_last10,
    home.pts_avg_last10 as home_pts_avg_last10,
    home.opponent_pts_avg_last10 as home_opponent_pts_avg_last10,
    home.win_rate_last10 as home_win_rate_last10,
    coalesce(home.games_in_last_10, 0) as home_games_in_last_10,
    -- Season figures only count if the previous game was in this season.
    case when home.season = games.season then home.games_played_season else 0 end as home_games_played_season,
    case when home.season = games.season then home.pts_avg_season end as home_pts_avg_season,
    case when home.season = games.season then home.opponent_pts_avg_season end as home_opponent_pts_avg_season,
    case when home.season = games.season then home.margin_avg_season end as home_margin_avg_season,
    home.pts_avg_last30 as home_pts_avg_last30,
    home.opponent_pts_avg_last30 as home_opponent_pts_avg_last30,
    home.margin_avg_last30 as home_margin_avg_last30,
    date_diff('day', home.game_date, games.game_date) as home_days_rest,
    coalesce(date_diff('day', home.game_date, games.game_date) = 1, false) as home_is_back_to_back,
    coalesce(home_out.regulars_out, 0) as home_regulars_out,
    coalesce(home_out.minutes_out, 0) as home_minutes_out,
    coalesce(home_out.pts_out, 0) as home_pts_out,

    away.off_rating_avg_last10 as away_off_rating_last10,
    away.def_rating_avg_last10 as away_def_rating_last10,
    away.pace_avg_last10 as away_pace_last10,
    away.pts_avg_last10 as away_pts_avg_last10,
    away.opponent_pts_avg_last10 as away_opponent_pts_avg_last10,
    away.win_rate_last10 as away_win_rate_last10,
    coalesce(away.games_in_last_10, 0) as away_games_in_last_10,
    -- Season figures only count if the previous game was in this season.
    case when away.season = games.season then away.games_played_season else 0 end as away_games_played_season,
    case when away.season = games.season then away.pts_avg_season end as away_pts_avg_season,
    case when away.season = games.season then away.opponent_pts_avg_season end as away_opponent_pts_avg_season,
    case when away.season = games.season then away.margin_avg_season end as away_margin_avg_season,
    away.pts_avg_last30 as away_pts_avg_last30,
    away.opponent_pts_avg_last30 as away_opponent_pts_avg_last30,
    away.margin_avg_last30 as away_margin_avg_last30,
    date_diff('day', away.game_date, games.game_date) as away_days_rest,
    coalesce(date_diff('day', away.game_date, games.game_date) = 1, false) as away_is_back_to_back,
    coalesce(away_out.regulars_out, 0) as away_regulars_out,
    coalesce(away_out.minutes_out, 0) as away_minutes_out,
    coalesce(away_out.pts_out, 0) as away_pts_out,

    -- Naive forecasts from the last 10 games of each team.
    home.pts_avg_last10 + away.pts_avg_last10 as baseline_total,
    (
        (home.pts_avg_last10 - home.opponent_pts_avg_last10)
        - (away.pts_avg_last10 - away.opponent_pts_avg_last10)
    ) / 2 as baseline_home_margin,
    -- Never 0 or 1: a forecast of "certain" that is wrong cannot be scored.
    -- greatest and least skip empty values, so a team with no earlier game
    -- has to be ruled out first or it would get 0.95.
    case
        when home.win_rate_last10 is not null and away.win_rate_last10 is not null
            then greatest(0.05, least(0.95, (home.win_rate_last10 + 1 - away.win_rate_last10) / 2))
    end as baseline_home_win_prob
from games
asof left join {{ ref('int_team_form') }} as home
    on games.home_team_id = home.team_id and games.game_ts > home.game_ts
asof left join {{ ref('int_team_form') }} as away
    on games.away_team_id = away.team_id and games.game_ts > away.game_ts
left join {{ ref('int_team_availability') }} as home_out
    on games.game_id = home_out.game_id and games.home_team_id = home_out.team_id
left join {{ ref('int_team_availability') }} as away_out
    on games.game_id = away_out.game_id and games.away_team_id = away_out.team_id
