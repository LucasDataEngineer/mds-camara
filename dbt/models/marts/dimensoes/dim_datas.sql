-- Data do documento. Notas sem data, ou com data fora do calendario, usam o registro -1.
with dias as (
    {{ dbt.date_spine('day', "cast('" ~ var('calendario_inicio') ~ "' as date)", "cast('" ~ var('calendario_fim') ~ "' as date)") }}
),

calendario as (
    select
        cast(date_day as date) as data,
        -- 2001-01-01 foi uma segunda-feira: 1 = segunda, 7 = domingo
        cast(mod({{ dbt.datediff("cast('2001-01-01' as date)", "date_day", "day") }}, 7) + 1 as integer) as dia_semana
    from dias
)

select
    cast(extract(year from data) * 10000 + extract(month from data) * 100 + extract(day from data) as integer) as data_id,
    cast(extract(year from data) * 100 + extract(month from data) as integer) as mes_id,
    data,
    cast(extract(day from data) as integer) as dia,
    dia_semana,
    dia_semana >= 6 as fim_de_semana
from calendario

union all

select -1, null, null, null, null, null
