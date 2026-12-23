-- Fantasy point predictions for DraftKings and FanDuel. No model is trained
-- for these: each is the same model's seven stat predictions for a player
-- and game, each multiplied by the site's points for that stat (the
-- fantasy_scoring seed) and added up.
--
-- Only models that forecast an average are used (see additive_models in
-- dbt_project.yml), and only when all seven stats are there.
--
-- DraftKings also pays a bonus for a double-double and a triple-double. A
-- forecast of averages cannot say how likely those are, so the prediction
-- leaves the bonus out. The actual score it is compared with includes it.
with part as (
    select p.*, m.stat
    from {{ ref('int_prediction_saved') }} as p
    join {{ ref('dim_market') }} as m on p.market_key = m.market_key
    where p.model_name in ({% for name in var('additive_models') %}'{{ name }}'{{ ", " if not loop.last }}{% endfor %})
)

select
    substr(md5(concat_ws('|', part.prediction_mode, s.market_key, part.model_name, part.model_version, part.player_id, part.game_id)), 1, 16) as prediction_id,
    part.prediction_mode,
    s.market_key,
    part.model_name,
    part.model_version,
    part.player_id,
    part.game_id,
    sum(s.points * part.predicted_value) as predicted_value,
    -- As old as its newest part and as informed as its least, like a combo.
    max(part.predicted_at_ts) as predicted_at_ts,
    min(part.train_end_date) as train_end_date
from part
join {{ ref('fantasy_scoring') }} as s on part.stat = s.stat
group by part.prediction_mode, s.market_key, part.model_name, part.model_version, part.player_id, part.game_id
having count(*) = {{ var('predicted_stats') | length }}
