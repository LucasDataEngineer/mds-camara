-- A RAW traz o deputado repetido quando ele troca de partido ou de lista.
-- Vale a carga mais recente, depois a lista de quem esta em exercicio e,
-- por fim, a ultima posicao em que ele apareceu.
with ordenados as (
    select
        *,
        row_number() over (
            partition by id
            order by
                extraido_em desc,
                case when lista = 'em_exercicio' then 0 else 1 end,
                legislatura_consulta desc,
                posicao desc
        ) as ordem
    from {{ source('camara', 'deputados') }}
)

select
    id as deputado_id,
    trim(nome) as nome,
    upper(trim(sigla_partido)) as partido_sigla,
    upper(trim(sigla_uf)) as uf,
    id_legislatura as legislatura,
    extraido_em
from ordenados
where ordem = 1
