-- Os periodos de um deputado precisam emendar: cada um termina quando o proximo comeca
with periodos as (
    select
        deputado_id,
        dbt_valid_from,
        dbt_valid_to,
        lead(dbt_valid_from) over (partition by deputado_id order by dbt_valid_from) as proximo_inicio
    from {{ ref('snap_deputados') }}
)

select *
from periodos
where proximo_inicio is not null
    and (dbt_valid_to is null or dbt_valid_to <> proximo_inicio)
