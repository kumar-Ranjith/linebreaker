{#- A line is matched to its game by the nightly load, so a line saved
    since the last load has no game_id yet. This fails for lines whose game
    tipped more than `days` days ago and still has no game_id: those were
    never matched. -#}
{% test old_line_without_game(model, days=2) %}
select event_id, commence_time_utc
from {{ model }}
where game_id is null
  and commence_time_utc < (select max(snapshot_ts) from {{ model }}) - interval '{{ days }} days'
{% endtest %}
