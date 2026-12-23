-- Regra: as notas de um ano se acumulam. Uma queda grande indica arquivo incompleto.
-- Compara a ultima carga com a maior dos 7 dias anteriores a ela. A camada de negocio
-- espera este resultado: se falhar, ela fica como estava e o alerta por e-mail e enviado.
-- Se a queda for legitima, aumente a variavel queda_maxima_volume.
with ultima as (
    select ano, max(extraido_em) as extraido_em from {{ ref('ctl_cargas') }} group by ano
),

comparacao as (
    select
        u.ano,
        max(case when c.extraido_em = u.extraido_em then c.qtd_linhas end) as qtd_atual,
        max(case when c.extraido_em < u.extraido_em then c.qtd_linhas end) as qtd_referencia
    from ultima u
    join {{ ref('ctl_cargas') }} c
        on c.ano = u.ano
        and c.extraido_em >= {{ dbt.dateadd('day', -7, 'u.extraido_em') }}
    group by u.ano
)

select ano, qtd_atual, qtd_referencia
from comparacao
where qtd_atual < qtd_referencia * (1 - {{ var('queda_maxima_volume') }})
