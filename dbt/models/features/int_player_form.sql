-- A player's form as it stood right after each game he played.
--
-- Every average here includes the game on the row. That is safe because of
-- how the table is used: a game's features are read from the row of the
-- player's previous game, never from its own row (see fct_player_features).
{% set stats = var('form_stats') %}

with played as (
    select
        f.player_id,
        f.game_id,
        f.team_id,
        f.season,
        f.game_date,
        {{ game_start('g.tip_time_utc', 'f.game_date') }} as game_ts,
        {% for stat in stats %}f.{{ stat }}{{ "," if not loop.last }}
        {% endfor %}
    from {{ ref('fct_player_game') }} as f
    join {{ ref('dim_game') }} as g on f.game_id = g.game_id
    where g.is_final and f.played
)

select
    player_id,
    game_id,
    team_id,
    season,
    game_date,
    game_ts,
    -- When the player next played. Until then this row is his latest form.
    lead(game_ts) over (partition by player_id order by game_ts, game_id) as next_game_ts,
    count(*) over season_to_date as games_played_season,
    count(*) over last_10 as games_in_last_10,
    {% for stat in stats %}
    avg({{ stat }}) over last_5 as {{ stat }}_avg_last5,
    avg({{ stat }}) over last_10 as {{ stat }}_avg_last10,
    avg({{ stat }}) over season_to_date as {{ stat }}_avg_season,
    {% endfor %}
    -- The middle value of the last 10 games: a second naive forecast. For
    -- stats that are often zero it is harder to beat than the average.
    {% for stat in var('predicted_stats') %}
    median({{ stat }}) over last_10 as {{ stat }}_median_last10{{ "," if not loop.last }}
    {% endfor %}
from played
window
    last_5 as (partition by player_id order by game_ts, game_id rows between 4 preceding and current row),
    last_10 as (partition by player_id order by game_ts, game_id rows between 9 preceding and current row),
    season_to_date as (partition by player_id, season order by game_ts, game_id rows between unbounded preceding and current row)
