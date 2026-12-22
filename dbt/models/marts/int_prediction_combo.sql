-- Combo predictions, such as points + rebounds + assists. No model is
-- trained for these: a combo is the sum of the same model's predictions for
-- its parts, for the same player and game.
--
-- Only models that forecast an average are added up (see additive_models in
-- dbt_project.yml). A combo is made only when every part is there.
{% set combos = var('combo_markets') %}

{% for combo, parts in combos.items() %}
select
    substr(md5(concat_ws('|', prediction_mode, '{{ combo }}', model_name, model_version, player_id, game_id)), 1, 16) as prediction_id,
    prediction_mode,
    '{{ combo }}' as market_key,
    model_name,
    model_version,
    player_id,
    game_id,
    sum(predicted_value) as predicted_value,
    -- The combo is as old as its newest part and as informed as its least.
    max(predicted_at_ts) as predicted_at_ts,
    min(train_end_date) as train_end_date
from {{ ref('int_prediction_saved') }}
where market_key in ({% for part in parts %}'{{ part }}'{{ ", " if not loop.last }}{% endfor %})
  and model_name in ({% for name in var('additive_models') %}'{{ name }}'{{ ", " if not loop.last }}{% endfor %})
group by prediction_mode, model_name, model_version, player_id, game_id
having count(distinct market_key) = {{ parts | length }}
{{ "union all" if not loop.last }}
{% endfor %}
