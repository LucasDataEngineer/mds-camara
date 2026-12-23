"""Carrega dados abertos da Camara dos Deputados com dlt.

Uso:
    python camara.py --verificar                             # so testa o acesso a API
    python camara.py --destino duckdb --max-deputados 5      # teste local, sem Snowflake
    python camara.py                                         # carga diaria no Snowflake
    python camara.py --anos 2023,2024,2025,2026              # carga historica
"""

import argparse
import os
import time
from datetime import date, datetime, timezone
from functools import cache
from pathlib import Path

import dlt
from dlt.sources.helpers import requests

API = os.getenv("CAMARA_API", "https://dadosabertos.camara.leg.br/api/v2")
ITENS_POR_PAGINA = 100  # maximo aceito pela API
TENTATIVAS = 3  # quando a quantidade de itens nao bate com o total
PAUSA_SEGUNDOS = 10

TEXTO = {"data_type": "text"}
INTEIRO = {"data_type": "bigint"}
VALOR = {"data_type": "decimal", "precision": 14, "scale": 2}

# Nomes como vem da API; o dlt converte para snake_case no destino.
# Tipos declarados: sem isso, 750 e 750.50 virariam colunas diferentes.
COLUNAS_DESPESAS = {
    "id_deputado": INTEIRO,
    "ano": INTEIRO,
    "mes": INTEIRO,
    "tipoDespesa": TEXTO,
    "codDocumento": TEXTO,
    "tipoDocumento": TEXTO,
    "codTipoDocumento": INTEIRO,
    "dataDocumento": TEXTO,
    "numDocumento": TEXTO,
    "valorDocumento": VALOR,
    "valorGlosa": VALOR,
    "valorLiquido": VALOR,
    "urlDocumento": TEXTO,
    "nomeFornecedor": TEXTO,
    "cnpjCpfFornecedor": TEXTO,
    "numRessarcimento": TEXTO,
    "codLote": INTEIRO,
    "parcela": INTEIRO,
}


def copiar(colunas: dict) -> dict:
    """O dlt altera os dicionarios que recebe, entao cada coluna precisa do seu."""
    return {nome: dict(tipo) for nome, tipo in colunas.items()}


def legislatura_em(dia: date) -> int:
    """Cada legislatura dura 4 anos e comeca em 1 de fevereiro. A 57a comecou em 2023."""
    ano = dia.year if dia >= date(dia.year, 2, 1) else dia.year - 1
    return 57 + (ano - 2023) // 4


def legislaturas_dos_anos(anos: list[int], hoje: date) -> list[int]:
    dias = [d for ano in anos for d in (date(ano, 1, 1), min(hoje, date(ano, 12, 31)))]
    return sorted({legislatura_em(d) for d in dias})


def anos_padrao(hoje: date) -> list[int]:
    """Ano atual e, ate abril, tambem o anterior: notas chegam com atraso."""
    return [hoje.year - 1, hoje.year] if hoje.month <= 4 else [hoje.year]


def ler_paginas(caminho: str, parametros: dict) -> tuple[list[dict], int]:
    """Le todas as paginas. Devolve as linhas e o maior total que a API informou."""
    url, linhas, total = f"{API}/{caminho}", [], 0
    while url:
        # O requests do dlt ja repete em erro 429, 5xx e timeout
        resposta = requests.get(url, params=parametros, headers={"Accept": "application/json"}, timeout=60)
        resposta.raise_for_status()
        corpo = resposta.json()
        linhas.extend(corpo["dados"])
        # Nem toda pagina informa o total certo: ha respostas com 0 mesmo havendo itens
        total = max(total, int(resposta.headers.get("X-Total-Count") or 0))
        url = next((x["href"] for x in corpo.get("links", []) if x["rel"] == "next"), None)
        parametros = None  # o link "next" ja traz os parametros
    return linhas, total


def buscar_tudo(caminho: str, **parametros) -> list[dict]:
    """Busca a lista completa e confere com o total informado. Se nao bater, tenta de novo."""
    for tentativa in range(1, TENTATIVAS + 1):
        linhas, total = ler_paginas(caminho, {**parametros, "itens": ITENS_POR_PAGINA})
        if total == len(linhas):
            return linhas
        if total == 0:
            print(f"AVISO {caminho}: a API nao informou o total; vieram {len(linhas)} itens")
            return linhas
        print(f"AVISO {caminho}: a API informou {total} itens, mas vieram {len(linhas)} (tentativa {tentativa})")
        if tentativa < TENTATIVAS:
            time.sleep(PAUSA_SEGUNDOS)
    raise RuntimeError(f"{caminho}: a API informou {total} itens, mas vieram {len(linhas)}")


@dlt.source(name="camara", max_table_nesting=0)
def camara(anos: list[int], max_deputados: int | None = None):
    extraido_em = datetime.now(timezone.utc)
    legislaturas = legislaturas_dos_anos(anos, date.today())

    # Camada RAW: grava o que a API devolveu, inclusive repeticoes. Quem escolhe
    # o registro certo e a camada STAGING, no dbt. As colunas extras so registram
    # de onde e quando cada linha veio.
    @dlt.resource(write_disposition="merge", merge_key="legislatura_consulta")
    def partidos():
        for legislatura in legislaturas:
            fixos = {"legislatura_consulta": legislatura, "extraido_em": extraido_em}
            yield [{**p, **fixos} for p in buscar_tudo("partidos", idLegislatura=legislatura)]

    @cache
    def listas_de_deputados():
        listas = [("legislatura", n, buscar_tudo("deputados", idLegislatura=n)) for n in legislaturas]
        return [*listas, ("em_exercicio", legislaturas[-1], buscar_tudo("deputados"))]

    @dlt.resource(
        write_disposition="merge",
        merge_key=["lista", "legislatura_consulta"],
        columns=copiar({"email": TEXTO, "urlFoto": TEXTO}),
    )
    def deputados():
        for lista, legislatura, linhas in listas_de_deputados():
            fixos = {"lista": lista, "legislatura_consulta": legislatura, "extraido_em": extraido_em}
            yield [{**d, **fixos, "posicao": i} for i, d in enumerate(linhas)]

    @dlt.resource(selected=False)
    def ids_deputados():
        """So alimenta as despesas: cada deputado uma vez. Nao vira tabela."""
        ids = sorted({d["id"] for _, _, linhas in listas_de_deputados() for d in linhas})
        yield from ids[:max_deputados]

    # A API nao fornece chave unica de despesa. Por isso cada carga substitui
    # o conjunto completo de um deputado em um ano, o que tambem captura correcoes.
    @dlt.transformer(
        data_from=ids_deputados,
        write_disposition="merge",
        merge_key=["id_deputado", "ano"],
        columns=copiar(COLUNAS_DESPESAS),
        parallelized=True,
    )
    def despesas(id_deputado):
        for ano in anos:
            linhas = buscar_tudo(f"deputados/{id_deputado}/despesas", ano=ano)
            if linhas:
                fixos = {"id_deputado": id_deputado, "extraido_em": extraido_em}
                yield [{**x, **fixos} for x in linhas]

    return partidos, deputados, ids_deputados, despesas


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--anos", help="Anos separados por virgula. Padrao: carga diaria.")
    parser.add_argument("--destino", default="snowflake", choices=["snowflake", "duckdb"])
    parser.add_argument("--max-deputados", type=int, help="Limita a carga, para testes")
    parser.add_argument("--verificar", action="store_true", help="So testa o acesso a API")
    args = parser.parse_args()

    if args.verificar:
        print(f"dlt {dlt.__version__}: a API respondeu com {len(buscar_tudo('partidos'))} partidos")
        return

    anos = [int(a) for a in args.anos.split(",")] if args.anos else anos_padrao(date.today())
    # Caminho absoluto: com um relativo, o dlt reusa a pasta da primeira execucao
    banco_local = str(Path(__file__).resolve().parent / "raw.duckdb")
    destino = dlt.destinations.duckdb(banco_local) if args.destino == "duckdb" else "snowflake"
    pipeline = dlt.pipeline(pipeline_name=f"camara_{args.destino}", destination=destino, dataset_name="camara")
    print(f"Carregando os anos {anos} em {args.destino}")
    print(pipeline.run(camara(anos, args.max_deputados)))
    print(pipeline.last_trace.last_normalize_info)


if __name__ == "__main__":
    main()
