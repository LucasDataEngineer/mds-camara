-- O valor pago nao pode passar do documento menos a glosa.
-- E um aviso: a origem pode ter excecoes.
{{ config(severity='warn') }}
select despesa_id, valor_documento, valor_glosa, valor_liquido
from {{ ref('stg_despesas') }}
where abs(valor_liquido) > abs(valor_documento - valor_glosa) + 0.01
