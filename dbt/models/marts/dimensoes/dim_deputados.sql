-- Espera a conferencia de volume (teste volume_da_carga_nao_cai)
-- depends_on: {{ ref('ctl_cargas') }}
-- Partido e UF ficam em dimensoes proprias. O partido e o atual, nao o da epoca do gasto.
select
    d.deputado_id,
    d.nome,
    p.partido_id as partido_atual_id,
    d.uf,
    d.legislatura as ultima_legislatura
from {{ ref('stg_deputados') }} d
left join {{ ref('stg_partidos') }} p on p.partido_sigla = d.partido_sigla
