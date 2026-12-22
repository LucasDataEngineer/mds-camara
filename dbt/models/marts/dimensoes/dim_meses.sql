-- Mes de competencia: nivel acima do dia, com trimestre, semestre e ano.
with dias as (
    {{ dbt.date_spine('day', "cast('" ~ var('calendario_inicio') ~ "' as date)", "cast('" ~ var('calendario_fim') ~ "' as date)") }}
),

meses as (
    select distinct
        cast(extract(year from date_day) as integer) as ano,
        cast(extract(month from date_day) as integer) as mes
    from dias
)

select
    ano * 100 + mes as mes_id,
    ano,
    cast(ceil(mes / 6.0) as integer) as semestre,
    cast(ceil(mes / 3.0) as integer) as trimestre,
    mes,
    -- Eleicoes gerais: 2018, 2022, 2026...
    mod(ano, 4) = 2 as ano_eleicao_geral
from meses
