-- A situacao atual do historico precisa ser igual a da STAGING
select
    d.deputado_id,
    d.partido_sigla,
    s.partido_sigla as partido_no_historico
from {{ ref('stg_deputados') }} as d
left join {{ ref('snap_deputados') }} as s
    on d.deputado_id = s.deputado_id
    and s.dbt_valid_to is null
where s.deputado_id is null
    or coalesce(d.partido_sigla, '') <> coalesce(s.partido_sigla, '')
    or coalesce(d.uf, '') <> coalesce(s.uf, '')
