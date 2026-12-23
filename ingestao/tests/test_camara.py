import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import dlt
import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
import api_falsa
import camara


NOTAS_POR_ANO = 5 * 151  # 3 deputados da API, 1 fora dela e 1 lideranca


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    endereco = api_falsa.iniciar()
    monkeypatch.setattr(camara, "API", endereco)
    monkeypatch.setattr(camara, "ARQUIVOS", f"{endereco}/cotas")
    monkeypatch.setattr(camara, "PAUSA_SEGUNDOS", 0)
    api_falsa.estado.update(corrigido=False, falhas=1, listas_cortadas=0, sem_coluna=False, travar=0, ano_sem_arquivo=None)
    return dlt.pipeline("teste", pipelines_dir=str(tmp_path / "p"),
                        destination=dlt.destinations.duckdb(str(tmp_path / "t.duckdb")), dataset_name="camara")


def consultar(pipeline, sql):
    with pipeline.sql_client() as cliente:
        return cliente.execute_sql(sql)


def test_carga_repetida_nao_duplica(pipeline):
    for _ in range(2):
        pipeline.run(camara.camara([2025, 2026]))
    assert consultar(pipeline, "select count(*) from despesas") == [(2 * NOTAS_POR_ANO,)]


def test_correcao_na_fonte_remove_linhas_antigas(pipeline):
    pipeline.run(camara.camara([2025, 2026]))
    api_falsa.estado["corrigido"] = True
    pipeline.run(camara.camara([2026]))
    assert consultar(pipeline, "select num_ano, count(*) from despesas group by 1 order by 1") == [
        (2025, NOTAS_POR_ANO), (2026, 5 * 131)]


def test_raw_guarda_as_repeticoes_da_api(pipeline):
    for _ in range(2):
        pipeline.run(camara.camara([2026]))
    # A lista da legislatura traz o deputado 1 duas vezes, e a RAW preserva isso
    assert consultar(pipeline, "select lista, count(*) from deputados group by lista order by lista") == [
        ("em_exercicio", 3), ("legislatura", 4)]


def test_lista_cortada_e_buscada_de_novo(pipeline, monkeypatch):
    monkeypatch.setattr(api_falsa, "QTD_DEPUTADOS", 150)
    monkeypatch.setattr(api_falsa, "QTD_DESPESAS", 5)
    api_falsa.estado["listas_cortadas"] = 1
    pipeline.run(camara.camara([2026]))
    assert consultar(pipeline, "select count(*) from deputados where lista = 'legislatura'") == [(151,)]


def test_lista_sempre_vazia_interrompe_a_carga(pipeline):
    api_falsa.estado["listas_cortadas"] = 1000
    with pytest.raises(Exception, match="a API informou"):
        pipeline.run(camara.camara([2026]))


def test_mudanca_no_arquivo_interrompe_a_carga(pipeline):
    api_falsa.estado["sem_coluna"] = True
    with pytest.raises(Exception, match="colunas ausentes"):
        pipeline.run(camara.camara([2026]))


def test_download_travado_comeca_de_novo(pipeline, monkeypatch, capsys):
    monkeypatch.setattr(camara, "ESPERA", (1, 1))
    api_falsa.estado["travar"] = 1
    pipeline.run(camara.camara([2026]))
    assert consultar(pipeline, "select count(*) from despesas") == [(NOTAS_POR_ANO,)]
    assert "(tentativa 1)" in capsys.readouterr().out


def test_virada_do_ano_sem_o_arquivo_novo(pipeline):
    ano = date.today().year
    api_falsa.estado["ano_sem_arquivo"] = ano
    pipeline.run(camara.camara([ano - 1, ano]))
    assert consultar(pipeline, "select distinct num_ano from despesas") == [(ano - 1,)]


def test_ano_passado_sem_arquivo_interrompe_a_carga(pipeline):
    ano = date.today().year
    api_falsa.estado["ano_sem_arquivo"] = ano - 1
    with pytest.raises(Exception, match="ainda nao existe"):
        pipeline.run(camara.camara([ano - 1, ano]))


def test_tipos_e_dados_pessoais(pipeline):
    pipeline.run(camara.camara([2026]))
    colunas = dict(consultar(pipeline, """select column_name, data_type from information_schema.columns
        where table_schema = 'camara' and table_name = 'despesas'"""))
    assert {colunas[c] for c in ("vlr_documento", "vlr_glosa", "vlr_liquido", "vlr_restituicao")} == {"DECIMAL(14,2)"}
    assert not {"cpf", "txt_passageiro"} & set(colunas)


def test_limite_de_deputados(pipeline):
    pipeline.run(camara.camara([2026], max_deputados=2))
    assert consultar(pipeline, "select count(distinct ide_cadastro) from despesas") == [(2,)]


def test_formatos_de_numero():
    assert camara.converter("1234.5", camara.VALOR) == camara.converter("1.234,50", camara.VALOR) == Decimal("1234.5")
    assert camara.converter("7.0", camara.INTEIRO) == 7
    assert camara.converter(" ", camara.TEXTO) is None
    with pytest.raises(ValueError, match="coluna numLote: 'C1AB'"):
        camara.converter("C1AB", camara.INTEIRO, "numLote")


def test_legislaturas_e_anos():
    assert camara.legislatura_em(date(2023, 1, 31)) == 56
    assert camara.legislatura_em(date(2027, 2, 1)) == 58
    assert camara.legislaturas_dos_anos([2027], date(2027, 3, 1)) == [57, 58]
    assert camara.anos_padrao(date(2027, 1, 5)) == [2026, 2027]
    assert camara.anos_padrao(date(2026, 12, 22)) == [2026]
