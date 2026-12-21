-- One row per calendar day, from the first game in the lake to the last.
with bounds as (
    select min(game_date) as first_day, max(game_date) as last_day
    from {{ ref('stg_game') }}
),

days as (
    select unnest(generate_series(first_day, last_day, interval 1 day))::date as date_day
    from bounds
)

select
    date_day,
    year(date_day) as year,
    month(date_day) as month,
    dayname(date_day) as day_name,
    isodow(date_day) in (6, 7) as is_weekend
from days
