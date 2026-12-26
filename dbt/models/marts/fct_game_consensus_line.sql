-- One row per game: what the market said before tip-off, as one number per
-- question.
--
--   total_line          the middle of the sportsbooks' totals
--   home_margin_line    points the home team was expected to win by (the
--                       spread with its sign turned round: -6.5 becomes 6.5)
--   home_prob_books     the home team's chance of winning by the moneylines
--   home_prob_exchanges the same from the prediction markets, kept apart
--   total_line_exchanges, home_margin_line_exchanges
--                       the prediction markets' total and margin, kept apart
--
-- A book's two moneyline prices add up to more than 100%: the extra is its
-- margin. Each book's pair is scaled to add up to exactly 100% first, then
-- the middle book is taken. Only each book's last snapshot before tip-off
-- is used.
with latest as (
    select lines.*, books.is_exchange
    from {{ ref('fct_game_line') }} as lines
    join {{ ref('dim_book') }} as books on lines.book_key = books.book_key
    where lines.game_id is not null
    qualify row_number() over (
        partition by lines.game_id, lines.book_key, lines.market_key, lines.outcome_side
        order by lines.snapshot_ts desc
    ) = 1
),

moneyline as (
    select
        game_id,
        book_key,
        is_exchange,
        max({{ implied_probability('price') }}) filter (where outcome_side = 'home') as home_raw,
        max({{ implied_probability('price') }}) filter (where outcome_side = 'away') as away_raw
    from latest
    where market_key = 'h2h'
    group by game_id, book_key, is_exchange
),

fair as (
    select game_id, book_key, is_exchange, home_raw / (home_raw + away_raw) as home_prob
    from moneyline
    where home_raw is not null and away_raw is not null
),

win as (
    select
        game_id,
        median(home_prob) filter (where not is_exchange) as home_prob_books,
        count(*) filter (where not is_exchange) as moneyline_books,
        median(home_prob) filter (
            where book_key in ({% for key in var('reference_exchanges') %}'{{ key }}'{{ ", " if not loop.last }}{% endfor %})
        ) as home_prob_exchanges
    from fair
    group by game_id
),

points as (
    select
        game_id,
        median(line) filter (
            where market_key = 'totals' and outcome_side = 'over' and not is_exchange
        ) as total_line,
        median(-line) filter (
            where market_key = 'spreads' and outcome_side = 'home' and not is_exchange
        ) as home_margin_line,
        median(line) filter (
            where market_key = 'totals' and outcome_side = 'over' and book_key in ({% for key in var('reference_exchanges') %}'{{ key }}'{{ ", " if not loop.last }}{% endfor %})
        ) as total_line_exchanges,
        median(-line) filter (
            where market_key = 'spreads' and outcome_side = 'home' and book_key in ({% for key in var('reference_exchanges') %}'{{ key }}'{{ ", " if not loop.last }}{% endfor %})
        ) as home_margin_line_exchanges
    from latest
    where market_key in ('totals', 'spreads')
    group by game_id
)

select
    coalesce(points.game_id, win.game_id) as game_id,
    points.total_line,
    points.home_margin_line,
    win.home_prob_books,
    win.home_prob_exchanges,
    points.total_line_exchanges,
    points.home_margin_line_exchanges,
    coalesce(win.moneyline_books, 0) as moneyline_books
from points
full join win on points.game_id = win.game_id
