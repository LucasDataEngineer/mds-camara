{# Remove os schemas de teste de um PR no banco DEV. So aceita target dev e schema PR_<numero>. #}
{% macro apagar_schemas_do_pr() %}
    {% if target.name != 'dev' or not modules.re.match('^PR_[0-9]+$', target.schema) %}
        {{ exceptions.raise_compiler_error("Recusado: target " ~ target.name ~ ", schema " ~ target.schema) }}
    {% endif %}
    {% for camada in ['staging', 'marts'] %}
        {% set schema = api.Relation.create(database=target.database, schema=target.schema ~ '_' ~ camada) %}
        {% do adapter.drop_schema(schema) %}
        {% do log("Apagado: " ~ schema, info=True) %}
    {% endfor %}
{% endmacro %}
