-- Regra: variacao do gasto de cada UF em relacao ao mes anterior do calendario.
-- Se o mes anterior nao tem gasto positivo, a variacao fica nula.
with mensal as (
    select
        d.uf,
        m.ano,
        m.mes,
        m.ano * 12 + m.mes as mes_sequencial,
        sum(f.valor_liquido) as valor_liquido
    from {{ ref('fct_despesas') }} f
    join {{ ref('dim_deputados') }} d on d.deputado_id = f.deputado_id
    join {{ ref('dim_meses') }} m on m.mes_id = f.mes_id
    group by d.uf, m.ano, m.mes
)

select
    atual.uf,
    atual.ano,
    atual.mes,
    atual.valor_liquido,
    anterior.valor_liquido as valor_mes_anterior,
    cast(case
        when anterior.valor_liquido > 0
            then (atual.valor_liquido - anterior.valor_liquido) / anterior.valor_liquido
    end as decimal(18, 6)) as variacao,
    -- Meses recentes ainda recebem notas: a queda neles pode ser so atraso
    atual.mes_sequencial
        > extract(year from current_date) * 12 + extract(month from current_date)
        - {{ var('meses_para_consolidar') }} as dados_parciais
from mensal atual
left join mensal anterior
    on anterior.uf = atual.uf
    and anterior.mes_sequencial = atual.mes_sequencial - 1
