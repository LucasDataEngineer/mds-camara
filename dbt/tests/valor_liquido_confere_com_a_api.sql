-- Sem olhar o sinal, o valor recalculado deve bater com o da API.
-- E um aviso: a origem tem poucas excecoes conhecidas.
{{ config(severity='warn') }}
select despesa_id, valor_liquido, valor_liquido_api
from {{ ref('stg_despesas') }}
where abs(valor_liquido) <> abs(valor_liquido_api)
