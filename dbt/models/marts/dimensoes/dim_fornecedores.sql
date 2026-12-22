select
    fornecedor_id,
    max(fornecedor_nome) as nome,
    max(fornecedor_tipo) as tipo,
    max(fornecedor_cnpj) as cnpj
from {{ ref('stg_despesas') }}
group by fornecedor_id
