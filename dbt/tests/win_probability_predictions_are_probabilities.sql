-- A predicted chance of winning must lie strictly between 0 and 1.
select prediction_id, model_name, predicted_value
from {{ ref('fct_prediction') }}
where market_key = 'h2h' and (predicted_value <= 0 or predicted_value >= 1)
