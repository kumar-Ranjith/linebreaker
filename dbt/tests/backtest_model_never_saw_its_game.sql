-- A backtest prediction must come from a model whose training data ended
-- before the day of the game it predicts.
select p.prediction_id, p.train_end_date, g.game_date
from {{ ref('fct_prediction') }} as p
join {{ ref('dim_game') }} as g on p.game_id = g.game_id
where p.prediction_mode = 'backtest'
  and p.model_name not like 'baseline%'
  and p.train_end_date >= g.game_date
