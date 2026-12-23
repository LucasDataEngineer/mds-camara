-- Regra: nao existe gasto com mes de competencia depois do mes atual.
-- E um aviso: a origem pode ter erro de digitacao.
{{ config(severity='warn') }}
select despesa_id, ano, mes
from {{ ref('stg_despesas') }}
where ano * 12 + mes > extract(year from current_date) * 12 + extract(month from current_date)
