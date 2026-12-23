with origem as (
    select
        *,
        upper(trim(txt_fornecedor)) as fornecedor_nome,
        replace(replace(replace(replace(coalesce(txt_cnpjcpf, ''), '.', ''), '-', ''), '/', ''), ' ', '') as documento
    from {{ source('camara', 'despesas') }}
),

tratado as (
    select
        -- Gasto de lideranca partidaria nao tem deputado: usa o registro -1
        coalesce(ide_cadastro, -1) as deputado_id,
        num_ano as ano,
        num_mes as mes,
        rtrim(upper(trim(txt_descricao)), '.') as tipo_despesa,
        ide_documento as documento_id,
        txt_numero as num_documento,
        coalesce(num_parcela, 0) as parcela,
        try_cast(left(dat_emissao, 10) as date) as data_documento,
        tx_nome_parlamentar,
        fornecedor_nome,
        case
            when length(documento) = 14 then 'PJ'
            when length(documento) = 11 then 'PF'
            else 'NAO_INFORMADO'
        end as fornecedor_tipo,
        -- CPF nao segue adiante, nem em forma de hash
        case when length(documento) = 14 then documento end as fornecedor_cnpj,
        vlr_documento as valor_documento,
        coalesce(vlr_glosa, 0) as valor_glosa,
        -- Nos reembolsos, a origem traz o liquido com o sinal trocado; nas passagens,
        -- com o sinal certo. Por isso o sinal vem do documento.
        -- O liquido nao e recalculado: um documento pode ser dividido em varias linhas,
        -- cada uma com o valor cheio do documento e so a sua parte no liquido.
        case
            when vlr_documento < 0 then -abs(vlr_liquido)
            else abs(vlr_liquido)
        end as valor_liquido,
        vlr_liquido as valor_liquido_origem,
        -- A devolucao vem em uma linha propria, com liquido zero. Fica separada do gasto:
        -- custo final = soma de valor_liquido - soma de valor_devolvido
        coalesce(vlr_restituicao, 0) as valor_devolvido,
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
            || '|' || coalesce(documento_id, '') || '|' || coalesce(num_documento, '')
            || '|' || cast(parcela as varchar) || '|' || coalesce(tipo_despesa, '')
            || '|' || coalesce(tx_nome_parlamentar, '')
            || '|' || coalesce(fornecedor_nome, '') || '|' || cast(valor_documento as varchar)
            || '|' || cast(valor_liquido as varchar) as chave_nota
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
    valor_liquido_origem,
    valor_devolvido,
    url_documento,
    extraido_em
from com_chave
