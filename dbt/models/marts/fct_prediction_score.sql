-- One row per prediction that can be scored: the game is final and the
-- player played. Next to the prediction sit the three things it is compared
-- with: what happened, the last-10 average, and the sportsbook line where
-- one was saved. For a combo, the actual and the baseline are the sums of
-- its parts.
{% set stat_markets = var('stat_markets') %}
{% set combos = var('combo_markets') %}

with played as (
    select f.*
    from {{ ref('fct_player_game') }} as f
    join {{ ref('dim_game') }} as g on f.game_id = g.game_id
    where g.is_final and f.played
),

actual as (
    {% for market, stat in stat_markets.items() %}
    select player_id, game_id, '{{ market }}' as market_key, {{ stat }}::double as actual_value from played
    union all
    {% endfor %}
    {% for combo, parts in combos.items() %}
    select player_id, game_id, '{{ combo }}',
        ({% for part in parts %}{{ stat_markets[part] }}{{ " + " if not loop.last }}{% endfor %})::double
    from played
    {{ "union all" if not loop.last }}
    {% endfor %}
),

baseline as (
    {% for market, stat in stat_markets.items() %}
    select player_id, game_id, '{{ market }}' as market_key, {{ stat }}_avg_last10 as baseline_value
    from {{ ref('fct_player_features') }}
    union all
    {% endfor %}
    {% for combo, parts in combos.items() %}
    select player_id, game_id, '{{ combo }}',
        {% for part in parts %}{{ stat_markets[part] }}_avg_last10{{ " + " if not loop.last }}{% endfor %}

    from {{ ref('fct_player_features') }}
    {{ "union all" if not loop.last }}
    {% endfor %}
),

line as (
    -- The middle of the books' main lines for the player and game.
    select player_id, game_id, market_key, median(line) as line_value
    from {{ ref('fct_player_prop_line') }}
    where is_main_line and player_id is not null and game_id is not null
    group by player_id, game_id, market_key
)

select
    p.prediction_id,
    p.prediction_mode,
    p.market_key,
    p.model_name,
    p.model_version,
    p.player_id,
    p.game_id,
    p.predicted_value,
    actual.actual_value,
    baseline.baseline_value,
    line.line_value,
    abs(p.predicted_value - actual.actual_value) as abs_error,
    abs(baseline.baseline_value - actual.actual_value) as baseline_abs_error,
    abs(line.line_value - actual.actual_value) as line_abs_error
from {{ ref('fct_prediction') }} as p
join actual
    on p.player_id = actual.player_id and p.game_id = actual.game_id and p.market_key = actual.market_key
left join baseline
    on p.player_id = baseline.player_id and p.game_id = baseline.game_id and p.market_key = baseline.market_key
left join line
    on p.player_id = line.player_id and p.game_id = line.game_id and p.market_key = line.market_key
