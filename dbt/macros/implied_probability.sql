{#- The chance of winning that American odds stand for, before the book's
    margin is taken out. -150 means risk 150 to win 100: 150 / 250 = 0.6.
    +130 means risk 100 to win 130: 100 / 230 = 0.435. -#}
{% macro implied_probability(price) -%}
    case
        when {{ price }} < 0 then -{{ price }} / (-{{ price }} + 100.0)
        when {{ price }} > 0 then 100.0 / ({{ price }} + 100.0)
    end
{%- endmacro %}
