select uf, ano, mes
from {{ ref('agg_variacao_mensal') }}
group by uf, ano, mes
having count(*) > 1
