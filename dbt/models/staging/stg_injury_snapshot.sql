select
    player_id,
    snapshot_ts,
    status,
    is_out,
    return_date,
    description,
    team_id
from {{ source('silver', 'injury_snapshot') }}
