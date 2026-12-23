{% set categorias = [
    (1, 'TRANSPORTE'),
    (2, 'MORADIA, HOSPEDAGEM E ALIMENTACAO'),
    (3, 'DIVULGACAO'),
    (4, 'ESCRITORIO E COMUNICACAO'),
    (5, 'SERVICOS ESPECIALIZADOS'),
    (99, 'NAO CLASSIFICADA')
] %}
{% for id, nome in categorias %}
select {{ id }} as categoria_id, '{{ nome }}' as nome
{% if not loop.last %}union all{% endif %}
{% endfor %}
