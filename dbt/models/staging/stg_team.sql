select
    team_id,
    abbreviation,
    city,
    name,
    full_name,
    conference,
    division
from {{ source('silver', 'team') }}
