"""API falsa com os defeitos conhecidos da real: paginacao, deputado repetido e sinal trocado."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

QTD_DESPESAS = int(os.getenv("QTD_DESPESAS", "150"))
QTD_DEPUTADOS = int(os.getenv("QTD_DEPUTADOS", "3"))
estado = {"corrigido": False, "falhas": 1, "total_errado": 0, "pagina_final_vazia": False, "sem_total": False}


def deputado(i, partido="AAA"):
    return {"id": i, "uri": "", "nome": f"Deputado {i}", "siglaPartido": partido, "uriPartido": "",
            "siglaUf": "CE", "idLegislatura": 57, "urlFoto": "", "email": None}


def despesa(i, ano):
    passagem = i % 10 == 0
    valor = -50.25 if passagem else 100 + i  # inteiro e decimal misturados, como na API
    documento = ["02558157000162", "12345678901", ""][i % 3]
    return {"ano": ano, "mes": 1 + i % 12, "tipoDespesa": "PASSAGEM" if passagem else "COMBUSTIVEIS",
            "codDocumento": 1000 + i // 2, "tipoDocumento": "Nota Fiscal", "codTipoDocumento": 0,
            "dataDocumento": f"{ano}-01-15T00:00:00" if i % 7 else None, "numDocumento": "S/N",
            "valorDocumento": valor, "valorGlosa": 0 if passagem else 10,
            "valorLiquido": valor if passagem else -(valor - 10), "urlDocumento": None,
            "nomeFornecedor": f"Fornecedor {i % 3}", "cnpjCpfFornecedor": documento,
            "numRessarcimento": "", "codLote": 1, "parcela": 0}


class Api(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        partes = url.path.strip("/").split("/")
        if estado["falhas"] and partes[-1] == "despesas":
            estado["falhas"] -= 1
            self.send_response(503)
            self.end_headers()
            return
        ids = range(1, QTD_DEPUTADOS + 1)
        if partes[0] == "partidos":
            dados = [{"id": 1, "sigla": "AAA", "nome": "Partido A", "uri": ""},
                     {"id": 2, "sigla": "BBB", "nome": "Partido B", "uri": ""}]
        elif partes[-1] == "despesas":
            dados = [despesa(i, int(q["ano"])) for i in range(QTD_DESPESAS)]
            dados.append(dict(dados[1]))  # linha repetida de verdade
            if estado["corrigido"]:
                dados = dados[:-20]
        elif "idLegislatura" in q:  # o deputado 1 trocou de partido e aparece duas vezes
            dados = [deputado(1, "BBB")] + [deputado(i) for i in ids]
        else:
            dados = [deputado(1, "BBB")] + [deputado(i) for i in ids if i > 1]
        pagina, itens = int(q.get("pagina", 1)), int(q["itens"])
        links = []
        if pagina * itens < len(dados) or (estado["pagina_final_vazia"] and pagina * itens == len(dados)):
            host = f"http://{self.headers['Host']}{url.path}"
            links.append({"rel": "next", "href": f"{host}?{urlencode({**q, 'pagina': pagina + 1})}"})
        corpo = json.dumps({"dados": dados[(pagina - 1) * itens: pagina * itens], "links": links}).encode()
        total = len(dados)
        if estado["total_errado"] and partes[-1] == "despesas":
            estado["total_errado"] -= 1
            total += 1
        if estado["sem_total"] or (pagina - 1) * itens >= len(dados):
            total = 0  # como a API real em algumas respostas
        self.send_response(200)
        self.send_header("X-Total-Count", str(total))
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


def iniciar(porta=0):
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Api)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{servidor.server_port}"


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8099), Api).serve_forever()
