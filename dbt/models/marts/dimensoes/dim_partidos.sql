select
    partido_id,
    partido_sigla as sigla,
    nome
from {{ ref('stg_partidos') }}
