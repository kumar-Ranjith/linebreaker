-- One row per game, played or still to come. An upcoming game has
-- is_final false and no score: the source sends 0-0 until the game ends,
-- which would read as a real result.
select
    game_id,
    game_date,
    season,
    is_postseason,
    is_postponed,
    home_team_id,
    away_team_id,
    tip_time_utc,
    is_final,
    case when is_final then went_to_overtime end as went_to_overtime,
    case when is_final then home_score end as home_score,
    case when is_final then away_score end as away_score
from {{ ref('stg_game') }}
