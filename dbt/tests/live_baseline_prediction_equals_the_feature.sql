-- The same check for live predictions, as a warning only.
--
-- A live prediction is never rewritten, so it keeps the history that was
-- known when it was made. The score table works out the baseline again
-- from the history known at tip-off. The two differ when the player's
-- history changed in between: he played another game after the prediction
-- was saved (a failed nightly run leaves an older copy as the last one), or
-- earlier seasons were loaded later. Rows here are worth a look, not a fix.
{{ config(severity='warn') }}

select prediction_id, predicted_value, baseline_value
from {{ ref('fct_prediction_score') }}
where model_name = 'baseline_last10'
  and prediction_mode = 'live'
  and abs(predicted_value - baseline_value) > 1e-9
