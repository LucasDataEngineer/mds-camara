with origem as (
    select
        *,
        upper(trim(nome_fornecedor)) as fornecedor_nome,
        replace(replace(replace(coalesce(cnpj_cpf_fornecedor, ''), '.', ''), '-', ''), '/', '') as documento
    from {{ source('camara', 'despesas') }}
),

tratado as (
    select
        id_deputado as deputado_id,
        ano,
        mes,
        rtrim(upper(trim(tipo_despesa)), '.') as tipo_despesa,
        cod_documento,
        num_documento,
        coalesce(parcela, 0) as parcela,
        try_cast(left(data_documento, 10) as date) as data_documento,
        fornecedor_nome,
        case
            when length(documento) = 14 then 'PJ'
            when length(documento) = 11 then 'PF'
            else 'NAO_INFORMADO'
        end as fornecedor_tipo,
        -- CPF nao segue adiante, nem em forma de hash
        case when length(documento) = 14 then documento end as fornecedor_cnpj,
        valor_documento,
        coalesce(valor_glosa, 0) as valor_glosa,
        -- A API devolve valor_liquido com o sinal trocado na maioria das notas,
        -- por isso o valor e recalculado
        valor_documento - coalesce(valor_glosa, 0) as valor_liquido,
        valor_liquido as valor_liquido_api,
        url_documento,
        extraido_em,
        _dlt_id
    from origem
),

com_chave as (
    select
        *,
        md5(coalesce(fornecedor_cnpj, fornecedor_tipo || '|' || coalesce(fornecedor_nome, ''))) as fornecedor_id,
        -- Sem chave na origem: atributos da nota mais um contador para notas identicas
        cast(deputado_id as varchar) || '|' || cast(ano as varchar) || '|' || cast(mes as varchar)
            || '|' || coalesce(cod_documento, '') || '|' || coalesce(num_documento, '')
            || '|' || cast(parcela as varchar) || '|' || coalesce(tipo_despesa, '')
            || '|' || coalesce(fornecedor_nome, '') || '|' || cast(valor_documento as varchar) as chave_nota
    from tratado
)

select
    md5(chave_nota || '|' || cast(row_number() over (partition by chave_nota order by _dlt_id) as varchar)) as despesa_id,
    deputado_id,
    fornecedor_id,
    fornecedor_nome,
    fornecedor_tipo,
    fornecedor_cnpj,
    ano,
    mes,
    data_documento,
    tipo_despesa,
    num_documento,
    valor_documento,
    valor_glosa,
    valor_liquido,
    valor_liquido_api,
    url_documento,
    extraido_em
from com_chave
