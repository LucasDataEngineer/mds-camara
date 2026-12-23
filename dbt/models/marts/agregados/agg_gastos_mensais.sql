select
    m.mes_id,
    m.ano,
    m.mes,
    r.nome as regiao,
    d.uf,
    c.nome as categoria,
    count(*) as qtd_notas,
    count(distinct f.deputado_id) as qtd_deputados,
    sum(f.valor_liquido) as valor_liquido,
    sum(f.valor_devolvido) as valor_devolvido
from {{ ref('fct_despesas') }} f
join {{ ref('dim_meses') }} m on m.mes_id = f.mes_id
join {{ ref('dim_deputados') }} d on d.deputado_id = f.deputado_id
join {{ ref('dim_ufs') }} u on u.uf = d.uf
join {{ ref('dim_regioes') }} r on r.regiao_id = u.regiao_id
join {{ ref('dim_tipos_despesa') }} t on t.tipo_despesa_id = f.tipo_despesa_id
join {{ ref('dim_categorias_despesa') }} c on c.categoria_id = t.categoria_id
group by m.mes_id, m.ano, m.mes, r.nome, d.uf, c.nome
