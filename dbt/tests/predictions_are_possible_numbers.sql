-- Nobody scores fewer than zero points, and a prediction must be a real number.
select prediction_id, market_key, model_name, predicted_value
from {{ ref('fct_prediction') }}
where predicted_value < 0 or isnan(predicted_value) or isinf(predicted_value)
