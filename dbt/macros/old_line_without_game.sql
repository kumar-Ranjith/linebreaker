{#- A line is saved before its game is played, and the game only reaches the
    lake once it is final. So an empty game_id is normal for a few days.
    This fails for lines whose game tipped more than `days` days ago and
    still has no game_id: those were never matched. -#}
{% test old_line_without_game(model, days=4) %}
select event_id, commence_time_utc
from {{ model }}
where game_id is null
  and commence_time_utc < (select max(snapshot_ts) from {{ model }}) - interval '{{ days }} days'
{% endtest %}
