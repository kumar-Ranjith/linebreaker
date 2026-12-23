-- The baseline's saved prediction must be the last-10 average from the
-- feature table. If the two ever differ, the model code and the warehouse
-- disagree about what a player's history is.
--
-- A warning, not a failure, while past seasons are still being loaded: each
-- night of backfill changes the "last 10 games" of early-season rows, so
-- predictions saved before it no longer match. Set back to a failure once
-- the backfill is done and the backtests have been rerun.
{{ config(severity='warn') }}

select prediction_id, predicted_value, baseline_value
from {{ ref('fct_prediction_score') }}
where model_name = 'baseline_last10'
  and abs(predicted_value - baseline_value) > 1e-9
