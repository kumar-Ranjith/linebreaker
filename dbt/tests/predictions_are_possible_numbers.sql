-- Nobody scores fewer than zero points, and a prediction must be a real number.
select prediction_id, market_key, model_name, predicted_value
from {{ ref('fct_prediction') }}
where isnan(predicted_value) or isinf(predicted_value)
   -- A home team can be predicted to lose, and turnovers cost fantasy points,
   -- so only a margin or a fantasy score may be negative.
   or (predicted_value < 0 and market_key != 'spreads' and market_key not like 'player_fantasy_%')
