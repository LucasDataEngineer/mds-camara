"""Fontes falsas com os defeitos conhecidos das reais: lista cortada, deputado repetido e gasto de lideranca."""

import csv
import io
import json
import os
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

QTD_DESPESAS = int(os.getenv("QTD_DESPESAS", "150"))
QTD_DEPUTADOS = int(os.getenv("QTD_DEPUTADOS", "3"))
estado = {"corrigido": False, "falhas": 1, "listas_cortadas": 0, "sem_coluna": False, "travar": 0, "ano_sem_arquivo": None}


def deputado(i, partido="AAA"):
    return {"id": i, "uri": "", "nome": f"Deputado {i}", "siglaPartido": partido, "uriPartido": "",
            "siglaUf": "CE", "idLegislatura": 57, "urlFoto": "", "email": None}


COLUNAS = ["txNomeParlamentar", "cpf", "ideCadastro", "nuCarteiraParlamentar", "nuLegislatura", "sgUF", "sgPartido",
           "codLegislatura", "numSubCota", "txtDescricao", "numEspecificacaoSubCota", "txtDescricaoEspecificacao",
           "txtFornecedor", "txtCNPJCPF", "txtNumero", "indTipoDocumento", "datEmissao", "vlrDocumento", "vlrGlosa",
           "vlrLiquido", "numMes", "numAno", "numParcela", "txtPassageiro", "txtTrecho", "numLote", "numRessarcimento",
           "datPagamentoRestituicao", "vlrRestituicao", "nuDeputadoId", "ideDocumento", "urlDocumento"]


def despesa(id_deputado, i, ano):
    """Imita o arquivo real: sinal do liquido trocado nos reembolsos, normal nas passagens,
    documento dividido em duas linhas, UUID nas passagens e mascara estranha no CNPJ/CPF."""
    passagem, telefone, dividida = i % 10 == 0, i % 10 == 5, i % 10 in (6, 7)
    valor = (-50.25 if i % 20 else 300.0) if passagem else 295.5 if dividida else 100.0 + i
    glosa = 0 if passagem or telefone or dividida else 10
    liquido = valor if passagem else 0 if telefone else -(valor - glosa)
    if dividida:
        liquido = -283.5 if i % 10 == 6 else -12.0
    tipo = "PASSAGEM A\u00c9REA - SIGEPA" if passagem else "TELEFONIA" if telefone else "COMPLEMENTA\u00c7\u00c3O DO AUX\u00cdLIO-MORADIA" if i % 10 == 8 else "COMBUST\u00cdVEIS E LUBRIFICANTES."
    linha = dict.fromkeys(COLUNAS, "")
    linha.update({
        "txNomeParlamentar": f"Deputado {id_deputado}" if id_deputado else "LIDERAN\u00c7A DO AAA",
        "cpf": "11122233344", "ideCadastro": id_deputado or "", "sgUF": "CE" if id_deputado else "NA",
        "sgPartido": "AAA", "codLegislatura": 57, "numSubCota": 3, "txtDescricao": tipo,
        "txtFornecedor": f"Fornecedor; {i % 3}", "txtCNPJCPF": ["025.581.570/0016-2", "123.456.789/01  -", ""][i % 3],
        "txtNumero": "S/N", "indTipoDocumento": 0, "datEmissao": f"{ano}-01-15T00:00:00" if i % 7 else "",
        "vlrDocumento": valor, "vlrGlosa": glosa or "", "vlrLiquido": liquido,
        "numMes": 1 + i % 12, "numAno": ano, "numParcela": 0, "txtPassageiro": "FULANO" if passagem else "",
        "numLote": 1, "vlrRestituicao": 40.5 if i == 25 else "", "ideDocumento": f"C1ABEDD3-242C-4AF5-A1CC-{i:012d}" if passagem else 1000 + i // 2})
    return linha


def arquivo_anual(ano):
    # Inclui um deputado que nao esta na API (999) e uma lideranca, sem id
    linhas = []
    for d in [*range(1, QTD_DEPUTADOS + 1), 999, None]:
        do_deputado = [despesa(d, i, ano) for i in range(QTD_DESPESAS)]
        do_deputado.append(dict(do_deputado[1]))  # linha repetida de verdade
        linhas += do_deputado[:-20] if estado["corrigido"] else do_deputado
    colunas = [c for c in COLUNAS if not (estado["sem_coluna"] and c == "vlrLiquido")]
    texto = io.StringIO()
    escritor = csv.DictWriter(texto, colunas, delimiter=";", quoting=csv.QUOTE_ALL, extrasaction="ignore")
    escritor.writeheader()
    escritor.writerows(linhas)
    pacote = io.BytesIO()
    with zipfile.ZipFile(pacote, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"Ano-{ano}.csv", texto.getvalue().encode("utf-8-sig"))
    return pacote.getvalue()


class Api(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def responder(self, corpo, status=200, total=None):
        self.send_response(status)
        if total is not None:
            self.send_header("X-Total-Count", str(total))
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        parte = url.path.strip("/").split("/")[-1]
        if parte.startswith("Ano-"):
            if estado["falhas"]:
                estado["falhas"] -= 1
                return self.responder(b"", 503)
            if int(parte[4:8]) == estado["ano_sem_arquivo"]:
                return self.responder(b"", 404)
            corpo = arquivo_anual(int(parte[4:8]))
            if estado["travar"]:  # manda metade e para, sem fechar a conexao
                estado["travar"] -= 1
                self.send_response(200)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo[: len(corpo) // 2])
                self.wfile.flush()
                time.sleep(3)
                return None
            return self.responder(corpo)
        ids = range(1, QTD_DEPUTADOS + 1)
        if parte == "partidos":
            dados = [{"id": 1, "sigla": "AAA", "nome": "Partido A", "uri": ""},
                     {"id": 2, "sigla": "BBB", "nome": "Partido B", "uri": ""}]
        elif "idLegislatura" in q:  # o deputado 1 trocou de partido e aparece duas vezes
            dados = [deputado(1, "BBB")] + [deputado(i) for i in ids]
        else:
            dados = [deputado(1, "BBB")] + [deputado(i) for i in ids if i > 1]
        pagina, itens = int(q.get("pagina", 1)), int(q["itens"])
        inicio, total, links = (pagina - 1) * itens, len(dados), []
        if pagina * itens < total:
            host = f"http://{self.headers['Host']}{url.path}"
            links.append({"rel": "next", "href": f"{host}?{urlencode({**q, 'pagina': pagina + 1})}"})
        fatia = dados[inicio: inicio + itens]
        if estado["listas_cortadas"] and parte == "deputados" and pagina == (2 if total > itens else 1):
            estado["listas_cortadas"] -= 1  # defeito real: pagina vazia, total 0 e sem link "next"
            fatia, links, total = [], [], 0
        self.responder(json.dumps({"dados": fatia, "links": links}).encode(), total=total)


def iniciar(porta=0):
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Api)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{servidor.server_port}"


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8099), Api).serve_forever()
