# Gastos da Camara dos Deputados: modern data stack

Dados Abertos da Camara (API e arquivo anual) > dlt > Snowflake > dbt, orquestrado pelo AWS Step Functions. O dlt e o dbt rodam no ECS Fargate, sem nenhum servidor ligado o tempo todo.

```
EventBridge Scheduler > Step Functions > dlt (Fargate) > dbt (Fargate)
                              falha > SNS (e-mail)
```

| Pasta | Conteudo |
| --- | --- |
| `ingestao/` | Pipeline dlt e testes com uma API falsa |
| `dbt/` | Modelos de staging e marts, com testes |
| `orquestracao/` | Definicao do fluxo no Step Functions |
| `.github/workflows/` | CI em cada PR e deploy na AWS |

## Rodar no seu computador, sem Snowflake

Use Python 3.12 e dois ambientes virtuais.

```bash
cd ingestao
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python camara.py --destino duckdb
cd ../dbt
python -m venv .venv && .venv/bin/pip install -r requirements.txt dbt-duckdb==1.12.0
.venv/bin/dbt build --profiles-dir . --target duckdb
```

## Camadas de dados

| Camada | Schema | O que faz | Equivale a |
| --- | --- | --- | --- |
| Bruta | `RAW.CAMARA` | Guarda o que a fonte devolveu, com a data da carga | Bronze |
| Qualidade | `STAGING` | Remove repeticoes, corrige valores, padroniza e testa | Silver |
| Negocio | `MARTS` | Modelo dimensional floco de neve e regras de negocio | Gold |

As tres camadas sao tabelas. A camada de negocio so e atualizada se os testes de qualidade passarem.

## Modelo dimensional

`fct_despesas` tem uma linha por lancamento. As dimensoes sao normalizadas em niveis (floco de neve):

- `dim_deputados` > `dim_partidos`, e `dim_deputados` > `dim_ufs` > `dim_regioes`
- `dim_tipos_despesa` > `dim_categorias_despesa`
- `dim_datas` > `dim_meses` (a competencia da nota tambem aponta para `dim_meses`)
- `dim_fornecedores`

Os agregados `agg_` ja trazem as juncoes prontas para consulta.

## Testes

| Tipo | O que pega | Onde roda |
| --- | --- | --- |
| Unit test (dbt) | Erro na logica do SQL, com dados inventados | CI |
| Contrato | Coluna a mais, a menos ou de outro tipo na camada de negocio | CI e carga diaria |
| Data test | Nulo, repetido ou sem ligacao entre tabelas | CI e carga diaria |
| Regra de negocio | Total que nao fecha, volume que cai, mes no futuro | CI e carga diaria |

Se o volume de um ano cair mais de 5% em relacao a maior carga dos 7 dias anteriores, a camada de negocio nao e atualizada e o alerta por e-mail e enviado.

## Decisoes de arquitetura

- **Step Functions, e nao Airflow:** sao duas tarefas em sequencia. O Airflow exigiria uma maquina ligada e mantida so para isso. Com muitos DAGs, dependencias entre eles ou backfills frequentes, a escolha mudaria.
- **dlt, e nao Airbyte:** uma fonte com tres recursos nao justifica operar uma plataforma de ingestao.
- **Fargate:** cada carga dura minutos e cabe em 0,5 vCPU e 1 GB. O custo existe so durante a execucao.
- **Sem credencial fixa:** o GitHub entra na AWS por OIDC, e a chave do Snowflake fica no Parameter Store.

## Decisoes sobre os dados

- **Despesas pelo arquivo anual, e nao pela API:** o endpoint `/deputados/{id}/despesas` devolve paginas vazias de forma intermitente, o que cortaria os dados. O arquivo oficial `Ano-AAAA.csv.zip` traz todas as notas e e refeito todo dia. Partidos e deputados continuam vindo da API.
- **Valor liquido:** vem da origem, com o sinal corrigido. Nos reembolsos o sinal chega trocado; nas passagens, certo. Nao e recalculado como documento menos glosa, porque um documento pode ser dividido em varios lancamentos e seria contado mais de uma vez.
- **Sem chave na origem:** cada carga substitui o ano inteiro, o que tambem captura correcoes e notas atrasadas.
- **Liderancas partidarias:** os gastos sem deputado usam o registro `-1` em `dim_deputados`.
- **Partido atual:** `dim_deputados` traz o partido de hoje, nao o da epoca da despesa.
- **Dados pessoais:** o CPF do deputado e o nome do passageiro nao sao carregados. O CPF de fornecedor pessoa fisica fica so na camada raw.

Fonte: [Dados Abertos da Camara dos Deputados](https://dadosabertos.camara.leg.br).
