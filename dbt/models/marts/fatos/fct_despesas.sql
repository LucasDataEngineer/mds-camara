{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='ano'
) }}

-- Grao: um lancamento da cota parlamentar. Um documento pode ter mais de um.
-- Para somar gastos, use valor_liquido: valor_documento se repete em cada lancamento.
-- Substitui o ano inteiro a cada carga, igual a ingestao.
-- Assim, notas corrigidas ou removidas na origem tambem somem daqui.
select
    d.despesa_id,
    d.deputado_id,
    d.fornecedor_id,
    md5(d.tipo_despesa) as tipo_despesa_id,
    d.ano * 100 + d.mes as mes_id,
    coalesce(c.data_id, -1) as data_documento_id,
    d.ano, -- so para o controle da carga incremental; para analise, use dim_meses
    d.num_documento,
    d.valor_documento,
    d.valor_glosa,
    d.valor_liquido,
    d.url_documento,
    d.extraido_em
from {{ ref('stg_despesas') }} d
left join {{ ref('dim_datas') }} c on c.data = d.data_documento
{% if is_incremental() %}
where d.extraido_em > (select max(extraido_em) from {{ this }})
{% endif %}
