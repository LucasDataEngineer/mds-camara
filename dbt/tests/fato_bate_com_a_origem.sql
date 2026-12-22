-- Falha se a quantidade ou o valor do fato divergir da staging em algum ano.
with origem as (
    select ano, count(*) as qtd, sum(valor_liquido) as valor from {{ ref('stg_despesas') }} group by ano
),
fato as (
    select ano, count(*) as qtd, sum(valor_liquido) as valor from {{ ref('fct_despesas') }} group by ano
)
select o.ano
from origem o
left join fato f on f.ano = o.ano
where f.ano is null or f.qtd <> o.qtd or f.valor <> o.valor
