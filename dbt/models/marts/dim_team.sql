select team_id, abbreviation, city, name, full_name, conference, division
from {{ ref('stg_team') }}
