{#- When a game starts, as one UTC moment that every model orders games by.

    Normally the tip-off time. If the source has none, midnight UTC at the
    end of the game's US date is used: evening games tip off around then, so
    the game still sorts after the day before and before the day after.
    Written with an explicit time zone so the answer is the same on any
    machine. -#}
{% macro game_start(tip_time, game_date) -%}
    coalesce({{ tip_time }}, ({{ game_date }} + 1)::timestamp at time zone 'UTC')
{%- endmacro %}
