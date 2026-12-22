-- Nobody scores fewer than zero points, and a prediction must be a real number.
select prediction_id, market_key, model_name, predicted_value
from {{ ref('fct_prediction') }}
where isnan(predicted_value) or isinf(predicted_value)
   -- A home team can be predicted to lose, so only a margin may be negative.
   or (predicted_value < 0 and market_key != 'spreads')
