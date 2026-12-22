-- Falha se as participacoes de um deputado no ano nao somarem 1, ou se faltar um lider.
select deputado_id, ano
from {{ ref('agg_concentracao_fornecedores') }}
group by deputado_id, ano
having abs(sum(participacao) - 1) > 0.001 or min(posicao) <> 1
