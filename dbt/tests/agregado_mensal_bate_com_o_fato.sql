-- Garante que as juncoes entre as dimensoes nao perdem nem duplicam notas.
select a.qtd, f.qtd as qtd_fato
from (select sum(qtd_notas) as qtd, sum(valor_liquido) as valor from {{ ref('agg_gastos_mensais') }}) a
cross join (select count(*) as qtd, sum(valor_liquido) as valor from {{ ref('fct_despesas') }}) f
where a.qtd <> f.qtd or a.valor <> f.valor
