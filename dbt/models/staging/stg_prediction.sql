-- Saved predictions: every row of every append-only Parquet file the model
-- runs have written. Nothing is removed here; choosing which copy of a
-- prediction counts happens in fct_prediction.
--
-- Before the first run there are no files, and reading a folder with no
-- files is an error, so the model first looks and gives an empty table then.
{% set pattern = env_var('PREDICTIONS_ROOT') ~ '/predictions/*/*/*.parquet' %}
{% set found = 0 %}
{% if execute %}
    {% set found = run_query("select count(*) from glob('" ~ pattern ~ "')").columns[0].values()[0] %}
{% endif %}

{% if found > 0 %}
select
    prediction_id,
    prediction_mode,
    market_key,
    model_name,
    model_version,
    player_id,
    game_id,
    predicted_value,
    predicted_at_ts,
    train_end_date,
    filename as source_file
from read_parquet('{{ pattern }}', hive_partitioning = false, filename = true, union_by_name = true)
{% else %}
select
    null::varchar as prediction_id,
    null::varchar as prediction_mode,
    null::varchar as market_key,
    null::varchar as model_name,
    null::varchar as model_version,
    null::bigint as player_id,
    null::bigint as game_id,
    null::double as predicted_value,
    null::timestamptz as predicted_at_ts,
    null::date as train_end_date,
    null::varchar as source_file
where false
{% endif %}
