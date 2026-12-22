-- One row per saved prediction: a model's forecast of one stat for one
-- player in one game, as the model runs wrote it.
--
-- The files can hold several copies of the same prediction, because runs
-- only ever add files. Which copy counts depends on the mode:
--   live      the last one saved BEFORE tip-off. A copy saved after the
--             game started is not a prediction and is dropped.
--   backtest  the one from the most recent run.
with saved as (
    select
        p.*,
        {{ game_start('g.tip_time_utc', 'g.game_date') }} as game_ts
    from {{ ref('stg_prediction') }} as p
    join {{ ref('dim_game') }} as g on p.game_id = g.game_id
),

allowed as (
    select *
    from saved
    where prediction_mode = 'backtest'
       or (prediction_mode = 'live' and predicted_at_ts < game_ts)
)

select
    prediction_id,
    prediction_mode,
    market_key,
    model_name,
    model_version,
    player_id,
    game_id,
    predicted_value,
    predicted_at_ts,
    train_end_date
from allowed
qualify row_number() over (partition by prediction_id order by predicted_at_ts desc, source_file desc) = 1
