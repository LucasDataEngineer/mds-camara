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
),

da_api as (
    select
        id as deputado_id,
        trim(nome) as nome,
        upper(trim(sigla_partido)) as partido_sigla,
        upper(trim(sigla_uf)) as uf,
        id_legislatura as legislatura,
        extraido_em
    from ordenados
    where ordem = 1
),

-- Quem tem despesa mas nao aparece nas listas da API entra com os dados do arquivo
so_no_arquivo as (
    select
        ide_cadastro as deputado_id,
        max(trim(tx_nome_parlamentar)) as nome,
        max(upper(trim(sg_partido))) as partido_sigla,
        max(upper(trim(sg_uf))) as uf,
        max(cod_legislatura) as legislatura,
        max(extraido_em) as extraido_em
    from {{ source('camara', 'despesas') }}
    where ide_cadastro is not null
        and ide_cadastro not in (select deputado_id from da_api)
    group by ide_cadastro
)

select * from da_api
union all
select * from so_no_arquivo
union all
-- Gastos das liderancas partidarias, que nao pertencem a um deputado
select -1, 'LIDERANCAS PARTIDARIAS', null, 'NI', null, null
