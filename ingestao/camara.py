"""Carrega dados abertos da Camara dos Deputados com dlt.

Partidos e deputados vem da API. As despesas vem do arquivo anual oficial, porque
o endpoint /deputados/{id}/despesas devolve paginas vazias de forma intermitente.

Uso:
    python camara.py --verificar                             # so testa o acesso as fontes
    python camara.py --destino duckdb --max-deputados 5      # teste local, sem Snowflake
    python camara.py                                         # carga diaria no Snowflake
    python camara.py --anos 2023,2024,2025,2026              # carga historica
"""

import argparse
import csv
import io
import os
import time
import zipfile
from collections.abc import Iterator
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from itertools import islice
from pathlib import Path

import dlt
from dlt.sources.helpers import requests

API = os.getenv("CAMARA_API", "https://dadosabertos.camara.leg.br/api/v2")
ARQUIVOS = os.getenv("CAMARA_ARQUIVOS", "https://www.camara.leg.br/cotas")
ITENS_POR_PAGINA = 100  # maximo aceito pela API
TENTATIVAS = 3  # quando a API devolve uma lista incompleta
PAUSA_SEGUNDOS = 10
LINHAS_POR_LOTE = 5000
# Segundos para conectar e para esperar dados. Curtos: uma conexao parada e refeita logo.
ESPERA = (10, 30)
LIMITE_DOWNLOAD = 180  # segundos para o arquivo inteiro

TEXTO = {"data_type": "text"}
INTEIRO = {"data_type": "bigint"}
VALOR = {"data_type": "decimal", "precision": 14, "scale": 2}

# Nomes como vem do arquivo; o dlt converte para snake_case no destino.
# Ficam de fora o CPF do deputado e o nome do passageiro: dados pessoais sem uso aqui.
COLUNAS_DESPESAS = {
    "txNomeParlamentar": TEXTO,
    "ideCadastro": INTEIRO,  # o mesmo id da API; vazio quando o gasto e de uma lideranca
    "sgUF": TEXTO,
    "sgPartido": TEXTO,
    "codLegislatura": INTEIRO,
    "numSubCota": INTEIRO,
    "txtDescricao": TEXTO,
    "txtDescricaoEspecificacao": TEXTO,
    "txtFornecedor": TEXTO,
    "txtCNPJCPF": TEXTO,
    "txtNumero": TEXTO,
    "indTipoDocumento": INTEIRO,
    "datEmissao": TEXTO,
    "vlrDocumento": VALOR,
    "vlrGlosa": VALOR,
    "vlrLiquido": VALOR,
    "numMes": INTEIRO,
    "numAno": INTEIRO,
    "numParcela": INTEIRO,
    "txtTrecho": TEXTO,
    "numLote": INTEIRO,
    "numRessarcimento": TEXTO,
    "datPagamentoRestituicao": TEXTO,
    "vlrRestituicao": VALOR,
    "ideDocumento": TEXTO,  # numero nos reembolsos, UUID nas passagens
    "urlDocumento": TEXTO,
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
        resposta = requests.get(url, params=parametros, headers={"Accept": "application/json"}, timeout=ESPERA)
        resposta.raise_for_status()
        corpo = resposta.json()
        linhas.extend(corpo["dados"])
        # Uma pagina vazia informa total 0, entao vale o maior
        total = max(total, int(resposta.headers.get("X-Total-Count") or 0))
        url = next((x["href"] for x in corpo.get("links", []) if x["rel"] == "next"), None)
        parametros = None  # o link "next" ja traz os parametros
    return linhas, total


def buscar_tudo(caminho: str, **parametros) -> list[dict]:
    """Busca uma lista completa. Se vier vazia ou cortada, tenta de novo."""
    for tentativa in range(1, TENTATIVAS + 1):
        linhas, total = ler_paginas(caminho, {**parametros, "itens": ITENS_POR_PAGINA})
        if linhas and total == len(linhas):
            print(f"API {caminho} {parametros or ''}: {len(linhas)} itens")
            return linhas
        print(f"AVISO {caminho}: a API informou {total} itens, mas vieram {len(linhas)} (tentativa {tentativa})")
        if tentativa < TENTATIVAS:
            time.sleep(PAUSA_SEGUNDOS)
    raise RuntimeError(f"{caminho}: a API informou {total} itens, mas vieram {len(linhas)}")


def converter(texto: str | None, tipo: dict, coluna: str = ""):
    """Vazio vira nulo. Aceita decimal com ponto (1234.56) ou no formato brasileiro (1.234,56)."""
    texto = (texto or "").strip()
    if not texto or tipo is TEXTO:
        return texto or None
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return Decimal(texto) if tipo is VALOR else int(texto.removesuffix(".0"))
    except (InvalidOperation, ValueError):
        raise ValueError(f"coluna {coluna}: '{texto}' nao e um numero") from None


def baixar(url: str) -> bytes:
    """Baixa um arquivo. Se a conexao parar ou ficar lenta demais, comeca de novo."""
    for tentativa in range(1, TENTATIVAS + 1):
        inicio = time.monotonic()
        try:
            partes = []
            with requests.get(url, timeout=ESPERA, stream=True) as resposta:
                resposta.raise_for_status()
                for parte in resposta.iter_content(256 * 1024):
                    partes.append(parte)
                    if time.monotonic() - inicio > LIMITE_DOWNLOAD:
                        raise TimeoutError(f"passou de {LIMITE_DOWNLOAD} segundos")
            conteudo = b"".join(partes)
            print(f"Baixado {url}: {len(conteudo) / 1e6:.1f} MB em {time.monotonic() - inicio:.0f} s")
            return conteudo
        except (requests.RequestException, TimeoutError) as erro:
            if getattr(getattr(erro, "response", None), "status_code", None) == 404:
                raise FileNotFoundError(f"{url} ainda nao existe") from None
            print(f"AVISO {url}: {type(erro).__name__}: {erro} (tentativa {tentativa})")
            if tentativa == TENTATIVAS:
                raise
            time.sleep(PAUSA_SEGUNDOS)


def ler_despesas(ano: int) -> Iterator[dict]:
    """Baixa o arquivo anual e devolve uma linha por nota. O zip confere a integridade."""
    nome = f"Ano-{ano}.csv.zip"
    with zipfile.ZipFile(io.BytesIO(baixar(f"{ARQUIVOS}/{nome}"))) as pacote:
        interno = next(n for n in pacote.namelist() if n.lower().endswith(".csv"))
        with pacote.open(interno) as binario:
            leitor = csv.DictReader(io.TextIOWrapper(binario, "utf-8-sig", newline=""), delimiter=";")
            faltando = set(COLUNAS_DESPESAS) - set(leitor.fieldnames or [])
            if faltando:
                raise RuntimeError(f"{nome}: colunas ausentes {sorted(faltando)}; vieram {leitor.fieldnames}")
            for linha in leitor:
                yield {coluna: converter(linha[coluna], tipo, coluna) for coluna, tipo in COLUNAS_DESPESAS.items()}


@dlt.source(name="camara", max_table_nesting=0)
def camara(anos: list[int], max_deputados: int | None = None):
    extraido_em = datetime.now(timezone.utc)
    legislaturas = legislaturas_dos_anos(anos, date.today())

    # Camada RAW: grava o que a fonte devolveu, inclusive repeticoes. Quem escolhe
    # o registro certo e a camada STAGING, no dbt. As colunas extras so registram
    # de onde e quando cada linha veio.
    @dlt.resource(write_disposition="merge", merge_key="legislatura_consulta")
    def partidos():
        for legislatura in legislaturas:
            fixos = {"legislatura_consulta": legislatura, "extraido_em": extraido_em}
            yield [{**p, **fixos} for p in buscar_tudo("partidos", idLegislatura=legislatura)]

    @dlt.resource(
        write_disposition="merge",
        merge_key=["lista", "legislatura_consulta"],
        columns=copiar({"email": TEXTO, "urlFoto": TEXTO}),
    )
    def deputados():
        listas = [("legislatura", n, {"idLegislatura": n}) for n in legislaturas]
        for lista, legislatura, filtro in [*listas, ("em_exercicio", legislaturas[-1], {})]:
            fixos = {"lista": lista, "legislatura_consulta": legislatura, "extraido_em": extraido_em}
            yield [{**d, **fixos, "posicao": i} for i, d in enumerate(buscar_tudo("deputados", **filtro))]

    # O arquivo e refeito todo dia pela Camara e nao tem chave unica. Por isso cada
    # carga substitui o ano inteiro, o que tambem captura correcoes e exclusoes.
    @dlt.resource(write_disposition="merge", merge_key="ano_arquivo", columns=copiar(COLUNAS_DESPESAS))
    def despesas():
        for ano in anos:
            fixos = {"ano_arquivo": ano, "extraido_em": extraido_em}
            linhas, total = ler_despesas(ano), 0
            if max_deputados:
                escolhidos: set = set()
                linhas = (x for x in linhas if x["ideCadastro"] in escolhidos
                          or (len(escolhidos) < max_deputados and not escolhidos.add(x["ideCadastro"])))
            try:
                while lote := [{**x, **fixos} for x in islice(linhas, LINHAS_POR_LOTE)]:
                    total += len(lote)
                    yield lote
            except FileNotFoundError as erro:
                # Na virada do ano, a Camara pode demorar a publicar o arquivo novo
                if ano < date.today().year or len(anos) == 1:
                    raise
                print(f"AVISO {erro}: segue sem o ano {ano}")
                continue
            print(f"Despesas de {ano}: {total} notas")
            if not total and ano < date.today().year:
                raise RuntimeError(f"Ano-{ano}.csv.zip veio sem nenhuma despesa")

    return partidos, deputados, despesas


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--anos", help="Anos separados por virgula. Padrao: carga diaria.")
    parser.add_argument("--destino", default="snowflake", choices=["snowflake", "duckdb"])
    parser.add_argument("--max-deputados", type=int, help="Limita a carga, para testes")
    parser.add_argument("--verificar", action="store_true", help="So testa o acesso as fontes")
    args = parser.parse_args()

    if args.verificar:
        print(f"dlt {dlt.__version__}: a API respondeu com {len(buscar_tudo('partidos'))} partidos")
        ano = date.today().year
        print(f"Arquivo de {ano}: {sum(1 for _ in ler_despesas(ano))} despesas")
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
