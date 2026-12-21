{#- Fails for every combination of the given columns that appears on more
    than one row. Written here so the project needs no extra packages. -#}
{% test unique_key_combination(model, columns) %}
select {{ columns | join(', ') }}, count(*) as row_count
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
