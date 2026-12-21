{#- Use the schema named in dbt_project.yml as it is (staging, marts),
    without dbt's default prefix of the target schema. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name | trim if custom_schema_name else target.schema }}
{%- endmacro %}
