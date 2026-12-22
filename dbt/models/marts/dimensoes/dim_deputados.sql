-- Partido e UF ficam em dimensoes proprias. O partido e o atual, nao o da epoca do gasto.
select
    d.deputado_id,
    d.nome,
    p.partido_id as partido_atual_id,
    d.uf,
    d.legislatura as ultima_legislatura
from {{ ref('stg_deputados') }} d
left join {{ ref('stg_partidos') }} p on p.partido_sigla = d.partido_sigla
