-- One row per prediction that can be scored: the game is final and the
-- player played. Next to the prediction sit the three things it is compared
-- with: what happened, the last-10 average, and the sportsbook line where
-- one was saved. For a combo, the actual and the baseline are the sums of
-- its parts. For fantasy points, the actual is the site's score for the
-- game (bonuses included) and the baseline is the site's points applied to
-- the last-10 averages.
{% set stat_markets = var('stat_markets') %}
{% set stats = var('predicted_stats') %}
{% set combos = var('combo_markets') %}

with played as (
    select f.*
    from {{ ref('fct_player_game') }} as f
    join {{ ref('dim_game') }} as g on f.game_id = g.game_id
    where g.is_final and f.played
),

-- What a fantasy site pays for, one row per player, game and stat: the seven
-- box score stats, plus a 1 or 0 for a double-double (10 or more in two of
-- points, rebounds, assists, steals, blocks) and for a triple-double (three
-- of them). A triple-double counts as a double-double too, as on DraftKings.
fantasy_event as (
    {% for stat in stats %}
    select player_id, game_id, '{{ stat }}' as stat, {{ stat }}::double as amount from played
    union all
    {% endfor %}
    select player_id, game_id, 'double_double', ({{ tens_count() }} >= 2)::int::double from played
    union all
    select player_id, game_id, 'triple_double', ({{ tens_count() }} >= 3)::int::double from played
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
    union all
    {% endfor %}
    select e.player_id, e.game_id, s.market_key, sum(e.amount * s.points)::double
    from fantasy_event as e
    join {{ ref('fantasy_scoring') }} as s on e.stat = s.stat
    group by e.player_id, e.game_id, s.market_key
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
    union all
    {% endfor %}
    -- No bonus here: an average cannot be a double-double. A player missing
    -- any of the seven averages gets no fantasy baseline.
    select f.player_id, f.game_id, s.market_key,
        sum(s.points * case s.stat
            {% for stat in stats %}
            when '{{ stat }}' then f.{{ stat }}_avg_last10
            {% endfor %}
        end)
    from {{ ref('fct_player_features') }} as f
    join {{ ref('fantasy_scoring') }} as s
        on s.stat in ({% for stat in stats %}'{{ stat }}'{{ ", " if not loop.last }}{% endfor %})
    where {% for stat in stats %}f.{{ stat }}_avg_last10 is not null{{ " and " if not loop.last }}{% endfor %}

    group by f.player_id, f.game_id, s.market_key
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
