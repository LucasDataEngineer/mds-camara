-- Regra: quanto cada fornecedor pesa no gasto anual do deputado.
-- Fornecedores com saldo zero ou negativo (so estornos) ficam de fora.
with por_fornecedor as (
    select
        deputado_id,
        ano,
        fornecedor_id,
        count(*) as qtd_notas,
        sum(valor_liquido) as valor_liquido
    from {{ ref('fct_despesas') }}
    group by deputado_id, ano, fornecedor_id
    having sum(valor_liquido) > 0
)

select
    deputado_id,
    ano,
    fornecedor_id,
    qtd_notas,
    valor_liquido,
    cast(valor_liquido / sum(valor_liquido) over (partition by deputado_id, ano) as decimal(18, 8)) as participacao,
    row_number() over (
        partition by deputado_id, ano
        order by valor_liquido desc, fornecedor_id
    ) as posicao
from por_fornecedor
