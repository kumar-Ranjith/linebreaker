-- A chance of winning lies strictly between 0 and 1, and an NBA total is
-- never tiny. Anything else means a price or a line was read wrongly.
select game_id, total_line, home_margin_line, home_prob_books, home_prob_exchanges
from {{ ref('fct_game_consensus_line') }}
where home_prob_books <= 0 or home_prob_books >= 1
   or home_prob_exchanges <= 0 or home_prob_exchanges >= 1
   or total_line < 150 or total_line > 320
   or abs(home_margin_line) > 40
