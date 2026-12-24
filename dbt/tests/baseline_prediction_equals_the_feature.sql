-- In a backtest, the baseline's saved prediction must be the last-10 average
-- from the feature table. If the two ever differ, the model code and the
-- warehouse disagree about what a player's history is.
--
-- After new history is loaded for dates already backtested, rerun the
-- backtests: predictions saved before the load no longer match.
select prediction_id, predicted_value, baseline_value
from {{ ref('fct_prediction_score') }}
where model_name = 'baseline_last10'
  and prediction_mode = 'backtest'
  and abs(predicted_value - baseline_value) > 1e-9
