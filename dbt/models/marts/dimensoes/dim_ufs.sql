-- NI (nao informada) recebe os gastos das liderancas partidarias
{% set ufs_por_regiao = {
    1: ['AC', 'AM', 'AP', 'PA', 'RO', 'RR', 'TO'],
    2: ['AL', 'BA', 'CE', 'MA', 'PB', 'PE', 'PI', 'RN', 'SE'],
    3: ['ES', 'MG', 'RJ', 'SP'],
    4: ['PR', 'RS', 'SC'],
    5: ['DF', 'GO', 'MS', 'MT'],
    99: ['NI']
} %}
{% for regiao_id, ufs in ufs_por_regiao.items() %}
{% set ultima_regiao = loop.last %}
{% for uf in ufs %}
select '{{ uf }}' as uf, {{ regiao_id }} as regiao_id
{% if not (ultima_regiao and loop.last) %}union all{% endif %}
{% endfor %}
{% endfor %}
