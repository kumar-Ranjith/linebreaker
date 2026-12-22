-- A live prediction only counts if it was saved before the game started.
select p.prediction_id, p.predicted_at_ts, g.tip_time_utc
from {{ ref('fct_prediction') }} as p
join {{ ref('dim_game') }} as g on p.game_id = g.game_id
where p.prediction_mode = 'live'
  and p.predicted_at_ts >= coalesce(g.tip_time_utc, g.game_date::timestamptz)
