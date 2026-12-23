-- Espera a conferencia de volume (teste volume_da_carga_nao_cai)
-- depends_on: {{ ref('ctl_cargas') }}
-- As categorias sao uma regra deste projeto, nao da Camara.
-- O _ no lugar das letras acentuadas aceita o texto com ou sem acento.
with tipos as (
    select distinct tipo_despesa
    from {{ ref('stg_despesas') }}
    where tipo_despesa is not null
)

select
    md5(tipo_despesa) as tipo_despesa_id,
    tipo_despesa as nome,
    case
        when tipo_despesa like '%PASSAGE%' then 1
        when tipo_despesa like 'COMBUST%' then 1
        when tipo_despesa like 'LOCA%FRETAMENTO%' then 1
        when tipo_despesa like '%T_XI%' then 1
        when tipo_despesa like 'HOSPEDAGEM%' then 2
        when tipo_despesa like '%ALIMENTA%' then 2
        when tipo_despesa like '%MORADIA%' then 2
        when tipo_despesa like 'DIVULGA%' then 3
        when tipo_despesa like 'MANUTEN%ESCRIT%' then 4
        when tipo_despesa like 'TELEFONIA%' then 4
        when tipo_despesa like '%POSTAIS%' then 4
        when tipo_despesa like 'ASSINATURA%' then 4
        when tipo_despesa like '%TOKEN%' then 4
        when tipo_despesa like 'CONSULTORIA%' then 5
        when tipo_despesa like '%SEGURAN%' then 5
        when tipo_despesa like 'PARTICIPA%CURSO%' then 5
        else 99
    end as categoria_id
from tipos
