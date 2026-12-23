-- How many of the five double-double stats reached 10 in a game.
{% macro tens_count() %}
    ((pts >= 10)::int + (reb >= 10)::int + (ast >= 10)::int + (stl >= 10)::int + (blk >= 10)::int)
{% endmacro %}
