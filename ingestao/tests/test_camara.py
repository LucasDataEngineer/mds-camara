import sys
from datetime import date
from pathlib import Path

import dlt
import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
import api_falsa
import camara


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    monkeypatch.setattr(camara, "API", api_falsa.iniciar())
    api_falsa.estado.update(corrigido=False, falhas=1, total_errado=False)
    return dlt.pipeline("teste", pipelines_dir=str(tmp_path / "p"),
                        destination=dlt.destinations.duckdb(str(tmp_path / "t.duckdb")), dataset_name="camara")


def consultar(pipeline, sql):
    with pipeline.sql_client() as cliente:
        return cliente.execute_sql(sql)


def test_carga_repetida_nao_duplica(pipeline):
    for _ in range(2):
        pipeline.run(camara.camara([2025, 2026]))
    assert consultar(pipeline, "select count(*) from despesas") == [(3 * 2 * 151,)]


def test_correcao_na_api_remove_linhas_antigas(pipeline):
    pipeline.run(camara.camara([2025, 2026]))
    api_falsa.estado["corrigido"] = True
    pipeline.run(camara.camara([2026]))
    assert consultar(pipeline, "select ano, count(*) from despesas group by ano order by ano") == [
        (2025, 3 * 151), (2026, 3 * 131)]


def test_raw_guarda_tudo_o_que_a_api_devolveu(pipeline):
    for _ in range(2):
        pipeline.run(camara.camara([2026]))
    # A lista da legislatura traz o deputado 1 duas vezes, e a RAW preserva isso
    assert consultar(pipeline, "select lista, count(*) from deputados group by lista order by lista") == [
        ("em_exercicio", 3), ("legislatura", 4)]
    # ... mas as despesas dele sao buscadas uma vez so
    assert consultar(pipeline, "select count(*) from despesas where id_deputado = 1") == [(151,)]


def test_resposta_incompleta_interrompe_a_carga(pipeline):
    api_falsa.estado["total_errado"] = True
    with pytest.raises(Exception, match="a API informou"):
        pipeline.run(camara.camara([2026]))


def test_valores_monetarios_sao_decimais(pipeline):
    pipeline.run(camara.camara([2026]))
    assert consultar(pipeline, """select distinct data_type from information_schema.columns
        where table_schema = 'camara' and table_name = 'despesas' and column_name like 'valor%'""") == [("DECIMAL(14,2)",)]


def test_legislaturas_e_anos():
    assert camara.legislatura_em(date(2023, 1, 31)) == 56
    assert camara.legislatura_em(date(2027, 2, 1)) == 58
    assert camara.legislaturas_dos_anos([2027], date(2027, 3, 1)) == [57, 58]
    assert camara.anos_padrao(date(2027, 1, 5)) == [2026, 2027]
    assert camara.anos_padrao(date(2026, 12, 22)) == [2026]
