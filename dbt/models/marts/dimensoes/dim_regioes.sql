{% set regioes = [(1, 'NORTE'), (2, 'NORDESTE'), (3, 'SUDESTE'), (4, 'SUL'), (5, 'CENTRO-OESTE'),
                  (99, 'NAO INFORMADA')] %}
{% for id, nome in regioes %}
select {{ id }} as regiao_id, '{{ nome }}' as nome
{% if not loop.last %}union all{% endif %}
{% endfor %}
