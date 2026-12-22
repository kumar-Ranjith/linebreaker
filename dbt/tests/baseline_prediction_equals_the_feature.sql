-- The baseline's saved prediction must be the last-10 average from the
-- feature table. If the two ever differ, the model code and the warehouse
-- disagree about what a player's history is.
select prediction_id, predicted_value, baseline_value
from {{ ref('fct_prediction_score') }}
where model_name = 'baseline_last10'
  and abs(predicted_value - baseline_value) > 1e-9
