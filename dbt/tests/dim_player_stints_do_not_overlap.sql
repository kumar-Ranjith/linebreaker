-- A player has one team on any day: each stint must start after the one
-- before it ended, and exactly one stint per player is the current one.
with ordered as (
    select
        player_id,
        valid_from,
        valid_to,
        lag(valid_to) over (partition by player_id order by valid_from) as previous_valid_to,
        count(*) filter (where is_current) over (partition by player_id) as current_rows
    from {{ ref('dim_player') }}
)

select *
from ordered
where valid_to < valid_from
   or previous_valid_to >= valid_from
   or current_rows != 1
