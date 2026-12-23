-- Espera a conferencia de volume (teste volume_da_carga_nao_cai)
-- depends_on: {{ ref('ctl_cargas') }}
select
    fornecedor_id,
    max(fornecedor_nome) as nome,
    max(fornecedor_tipo) as tipo,
    max(fornecedor_cnpj) as cnpj
from {{ ref('stg_despesas') }}
group by fornecedor_id
