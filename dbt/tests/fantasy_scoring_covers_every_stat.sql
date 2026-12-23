-- A fantasy prediction is made only when all seven stats have a points value,
-- so a site missing one would silently get no predictions at all.
select market_key, count(*) as stats_with_points
from {{ ref('fantasy_scoring') }}
where stat in ({% for stat in var('predicted_stats') %}'{{ stat }}'{{ ", " if not loop.last }}{% endfor %})
group by market_key
having count(*) != {{ var('predicted_stats') | length }}
