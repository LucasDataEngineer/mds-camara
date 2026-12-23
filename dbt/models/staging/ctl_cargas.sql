{{ config(materialized='incremental', incremental_strategy='append') }}

-- Historico de volume: uma linha por ano a cada carga. A RAW e a STAGING so guardam
-- o estado atual, entao sem esta tabela nao da para saber se o volume caiu.
select
    ano,
    extraido_em,
    count(*) as qtd_linhas,
    sum(valor_liquido) as valor_liquido
from {{ ref('stg_despesas') }}
{% if is_incremental() %}
where extraido_em > (select max(extraido_em) from {{ this }})
{% endif %}
group by ano, extraido_em
