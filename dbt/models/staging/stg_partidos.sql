with ordenados as (
    select
        *,
        row_number() over (partition by id order by extraido_em desc, legislatura_consulta desc) as ordem
    from {{ source('camara', 'partidos') }}
)

select
    id as partido_id,
    upper(trim(sigla)) as partido_sigla,
    trim(nome) as nome
from ordenados
where ordem = 1
