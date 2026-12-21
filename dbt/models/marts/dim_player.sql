-- One row per player per stint with a team (a type 2 history).
--
-- A stint is a run of games in a row for the same team. A trade ends one
-- stint and starts the next, so a join on player_id plus a date between
-- valid_from and valid_to gives the team a player was on that day.
--
-- The source sometimes lists a player in two box scores on one date: the
-- game he played in, and a did-not-play row for a former team. One player
-- cannot be on two teams in one day, so only the row with the most minutes
-- on a date counts towards his history.
with one_row_per_day as (
    select *
    from {{ ref('stg_player_game') }}
    where team_id is not null and game_date is not null
    qualify row_number() over (
        partition by player_id, game_date
        order by played desc, minutes desc, game_id
    ) = 1
),

games as (
    select
        player_id,
        team_id,
        game_date,
        game_id,
        player_first_name,
        player_last_name,
        position,
        lag(team_id) over (partition by player_id order by game_date, game_id) as previous_team_id
    from one_row_per_day
),

numbered as (
    -- The stint number goes up by one each time the team changes.
    select
        *,
        sum(case when previous_team_id is null or previous_team_id != team_id then 1 else 0 end)
            over (partition by player_id order by game_date, game_id) as stint_number
    from games
),

stints as (
    select
        player_id,
        stint_number,
        team_id,
        min(game_date) as first_game_date,
        max(game_date) as last_game_date,
        count(*) as games_listed,
        arg_max(player_first_name, game_date) as first_name,
        arg_max(player_last_name, game_date) as last_name,
        arg_max(position, game_date) as position
    from numbered
    group by player_id, stint_number, team_id
),

with_next as (
    select
        *,
        lead(first_game_date) over (partition by player_id order by stint_number) as next_stint_start
    from stints
)

select
    player_id || '-' || stint_number as player_team_key,
    player_id,
    first_name,
    last_name,
    first_name || ' ' || last_name as full_name,
    position,
    team_id,
    first_game_date as valid_from,
    -- The day before the next stint starts. Empty for the current team.
    (next_stint_start - interval 1 day)::date as valid_to,
    next_stint_start is null as is_current,
    last_game_date,
    games_listed
from with_next
