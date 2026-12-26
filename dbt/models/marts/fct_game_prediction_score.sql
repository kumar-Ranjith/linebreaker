-- One row per scored team prediction, for finished games. Three markets:
--   totals   predicted_value is the points both teams score together
--   spreads  predicted_value is the points the home team wins by
--   h2h      predicted_value is the home team's chance of winning (0 to 1)
--
-- Each row carries the same question answered by the naive baseline, the
-- sportsbooks and the prediction markets (Kalshi and Polymarket), each where
-- one was saved. For h2h the squared error is the Brier score.
with results as (
    select
        game_id,
        (home_score + away_score)::double as total,
        (home_score - away_score)::double as home_margin,
        (home_score > away_score)::int::double as home_win
    from {{ ref('dim_game') }}
    where is_final and home_score is not null and away_score is not null
),

answers as (
    select
        p.*,
        case p.market_key when 'totals' then r.total when 'spreads' then r.home_margin else r.home_win end as actual_value,
        case p.market_key
            when 'totals' then f.baseline_total
            when 'spreads' then f.baseline_home_margin
            else f.baseline_home_win_prob
        end as baseline_value,
        case p.market_key
            when 'totals' then l.total_line
            when 'spreads' then l.home_margin_line
            else l.home_prob_books
        end as line_value,
        case p.market_key
            when 'totals' then l.total_line_exchanges
            when 'spreads' then l.home_margin_line_exchanges
            else l.home_prob_exchanges
        end as exchange_value
    from {{ ref('fct_prediction') }} as p
    join results as r on p.game_id = r.game_id
    left join {{ ref('fct_game_features') }} as f on p.game_id = f.game_id
    left join {{ ref('fct_game_consensus_line') }} as l on p.game_id = l.game_id
    where p.market_key in ('totals', 'spreads', 'h2h')
)

select
    prediction_id,
    prediction_mode,
    market_key,
    model_name,
    model_version,
    game_id,
    predicted_value,
    actual_value,
    baseline_value,
    line_value,
    exchange_value,
    abs(predicted_value - actual_value) as abs_error,
    abs(baseline_value - actual_value) as baseline_abs_error,
    abs(line_value - actual_value) as line_abs_error,
    abs(exchange_value - actual_value) as exchange_abs_error,
    power(predicted_value - actual_value, 2) as squared_error,
    power(baseline_value - actual_value, 2) as baseline_squared_error,
    power(line_value - actual_value, 2) as line_squared_error,
    power(exchange_value - actual_value, 2) as exchange_squared_error
from answers
