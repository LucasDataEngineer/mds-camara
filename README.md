# Pipeline de dados na AWS com dbt e Snowflake

Pipeline diário que busca os gastos dos deputados federais na Câmara, corrige e testa os dados e entrega tabelas prontas para análise no Snowflake. Ele roda sozinho às 8h, sem servidor ligado esperando, e toda mudança passa por testes antes de chegar à produção.

**Por que esse dado?** Todo deputado tem uma cota para passagens, combustível, escritório e outras despesas do mandato, e a Câmara publica cada gasto. É um dado público e real, com problemas parecidos com os de uma empresa: valores de sinal trocado, notas divididas em várias linhas e listas incompletas.

| O projeto em números | |
| --- | --- |
| Lançamentos de 2026 processados a cada carga | 184 mil |
| Valor analisado em 2026, até 23/12 | R$ 232 milhões |
| Tabelas no modelo de negócio | 13, em floco de neve |
| Custo estimado da AWS | menos de US$ 1 por mês |

**Tecnologias:** AWS (Step Functions, ECS Fargate, ECR, EventBridge, SNS, IAM, Parameter Store, CloudWatch), dlt, dbt, Snowflake, Docker, GitHub Actions, Python e SQL.

## Como funciona

**O caminho do dado.** O dlt só grava na RAW. O dbt lê a RAW e trabalha duas vezes: primeiro limpa, depois monta as tabelas de análise.

```mermaid
flowchart LR
    CAM[(Câmara<br/>API e arquivo)] -->|dlt| RAW[(RAW<br/>dado bruto)]
    RAW -->|dbt| STG[(STAGING<br/>limpo e testado)]
    STG -->|dbt| MARTS[(MARTS<br/>pronto para análise)]
```

**Quem comanda.** O dlt e o dbt não conversam entre si. Quem chama um e depois o outro é o Step Functions.

```mermaid
flowchart LR
    EB[EventBridge<br/>todo dia às 8h] --> SF[Step Functions<br/>controla a ordem]
    SF -->|1º| DLT[dlt<br/>no Fargate]
    SF -->|2º, se o dlt der certo| DBT[dbt<br/>no Fargate]
    SF -.->|se algo falhar| SNS[SNS<br/>envia e-mail]
```

Esta é uma execução real, vista no console da AWS:

<img src="docs/imagens/fluxo-step-functions.png" width="420" alt="Fluxo no Step Functions com as etapas do dlt e do dbt concluídas, em verde, e o caminho de falha que envia o alerta">

1. O **EventBridge** funciona como um despertador: às 8h, ele inicia o fluxo.
2. O **Step Functions** é o maestro. Ele chama o dlt, espera terminar e só então chama o dbt.
3. O **dlt** busca os dados na Câmara e grava na `RAW`, sem corrigir nada.
4. O **dbt** lê a `RAW`, limpa e testa na `STAGING` e, com ela aprovada, monta a `MARTS`. Se um teste importante falhar, as tabelas que dependem dele não são atualizadas.
5. Se qualquer etapa falhar, o **SNS** envia um e-mail.

## A AWS por dentro: o que usei e por quê

Duas perguntas guiaram as escolhas:

- **Precisa ficar ligado o dia todo?** Não. A carga dura poucos minutos, então cada container liga, trabalha e desliga.
- **Precisa de Spark?** Também não. O volume é pequeno, e quem transforma os dados é o Snowflake.

### Por que containers, e não Glue ou EMR?

Glue e EMR são as escolhas mais conhecidas para processar dados na AWS, então vale explicar por que ficaram de fora.

- **O volume não pede Spark.** O arquivo do ano tem cerca de 70 MB e 184 mil linhas. O Spark brilha quando o dado não cabe em uma máquina e precisa ser dividido entre várias. Aqui, ele gastaria mais tempo se preparando do que trabalhando.
- **O trabalho pesado já tem dono.** Quem transforma os dados é o Snowflake, com o SQL do dbt. Com o Spark, eu pagaria por dois motores de processamento para fazer o serviço de um.
- **A mesma imagem roda em qualquer lugar.** Quando uma carga travou no Fargate, rodei exatamente a mesma imagem no CloudShell para comparar. Isso facilita achar erros e não prende o projeto a um serviço.

**E o EMR?** Além de ser Spark para um volume que não pede, ele traz um cluster para dimensionar e configurar. O EMR Serverless tira o cluster do caminho, mas os dois primeiros motivos continuam valendo.

**E o Glue Python Shell, que não usa Spark?** Ele daria conta do dlt. Preferi containers porque o dlt e o dbt rodam do mesmo jeito, cada um com as suas bibliotecas fechadas na própria imagem, sem uma atrapalhar a outra. Também escolho a versão do Python, e os testes usam as mesmas versões do dlt e do dbt que vão para produção.

**Quando eu usaria cada um:**

- **Glue:** com centenas de gigabytes por carga, arquivos em um data lake no S3 ou transformações em PySpark antes de chegar ao Snowflake.
- **EMR:** com volumes ainda maiores, processamento por muitas horas ou necessidade de ajustar o Spark em detalhe.

### Execução: ECS Fargate

O dlt e o dbt rodam em containers. O Fargate liga o container, executa e desliga. Eu não administro máquina, e a cobrança é pelo tempo em que ele roda.

- **Por que não uma EC2?** Ela ficaria ligada, ou eu teria que cuidar de ligar, desligar e atualizar o sistema.
- **Por que não Lambda?** O limite é de 15 minutos por execução. A carga normal cabe, mas uma recarga de vários anos ou uma lentidão da fonte poderia passar disso.
- **Tamanho:** 0,5 vCPU e 1 GB. Em um teste com 236 mil lançamentos, o dlt usou cerca de 430 MB. No dbt, quem faz o trabalho pesado é o Snowflake.

### Orquestração: Step Functions

São duas tarefas em sequência, com nova tentativa e aviso de falha. O Step Functions faz isso sem servidor, conversa direto com o ECS e mostra cada execução em um desenho, com a etapa que falhou em vermelho.

- **O dlt tenta de novo** até duas vezes, porque uma falha de rede costuma ser passageira.
- **O dbt não tenta de novo**, porque um teste de dados reprovado seria reprovado outra vez.

### Agendamento: EventBridge Scheduler

Ele inicia o fluxo às 8h no fuso de Fortaleza. Entende fuso horário, então não preciso converter para UTC.

### Imagens: ECR

Guarda as imagens Docker do dlt e do dbt.

- **Tags imutáveis:** uma versão publicada não pode ser trocada por outra com o mesmo nome. A tag traz o código do commit, então sei exatamente o que está rodando.
- **Limpeza automática:** só as 5 imagens mais recentes de cada repositório são mantidas.

### Segurança: IAM, Parameter Store e rede

Cada peça tem a sua própria permissão, e só para o que precisa.

| Role | O que pode fazer |
| --- | --- |
| Execução dos containers | Baixar a imagem, ler as chaves do Snowflake e gravar logs |
| Step Functions | Rodar só as duas tasks do projeto e publicar o alerta |
| Agendador | Iniciar só este fluxo |
| GitHub, na branch `main` | Publicar imagens e atualizar as tasks e o fluxo |
| GitHub, em um pull request | Ler só a chave do usuário de teste do Snowflake |

- **Nenhuma senha no código.** As chaves do Snowflake ficam criptografadas no **Parameter Store**. Escolhi ele, e não o Secrets Manager, porque atende a este caso sem custo por segredo.
- **Nenhuma chave da AWS no GitHub.** O deploy usa **OIDC**: o GitHub prova quem é e recebe uma credencial temporária, válida só para este repositório.
- **Nenhuma porta aberta.** O security group não tem regra de entrada: os containers só fazem conexões de saída.
- **Sem NAT Gateway, por escolha.** Os containers rodam em sub-rede pública, com IP temporário e nenhuma porta de entrada aberta. Em uma empresa, eu os colocaria em sub-redes privadas, com NAT Gateway para chegar à Câmara e ao Snowflake e VPC endpoints para o tráfego com a AWS. Assim, um erro no security group não exporia nada. Aqui, isso custaria mais de US$ 30 por mês para proteger dados que já são públicos.

### Observação: CloudWatch e SNS

Cada passo da carga aparece nos logs, guardados por 14 dias. O alerta por e-mail foi testado com uma falha forçada: alerta que nunca foi testado pode não funcionar quando for preciso.

### Quanto custa

| Serviço | Custo |
| --- | --- |
| Fargate, ECR e logs | centavos por mês |
| Step Functions, EventBridge, SNS e Parameter Store | dentro da faixa gratuita neste volume |
| Snowflake | cobrado à parte, com limite mensal de créditos |

São estimativas para uma carga por dia em `us-east-1`. Um orçamento no AWS Budgets avisa se algo fugir do previsto.

## Do código à produção

Nenhuma mudança vai direto para produção:

```mermaid
flowchart LR
    PR[Pull request] --> CI[Testes rápidos<br/>com DuckDB]
    CI --> DEV[dbt no Snowflake<br/>banco DEV]
    DEV --> M[Merge na main]
    M --> IMG[Imagem nova<br/>no ECR]
    IMG --> REV[Revisão nova<br/>da task no ECS]
    REV --> RUN[Próxima carga<br/>usa a versão nova]
```

1. **DuckDB primeiro.** O pipeline inteiro roda com uma cópia falsa da Câmara, sem gastar Snowflake. Pega os erros de lógica.
2. **Snowflake DEV depois.** O dbt monta todas as tabelas no banco `DEV`, lendo a `RAW` de verdade. Pega o que só aparece no Snowflake, como diferença de tipo ou de permissão.
3. **Só então vem o merge**, que publica em produção.

Cada pull request que mexe no dbt ganha os seus próprios schemas no `DEV`, como `PR_12_MARTS`, apagados quando ele fecha. Assim, todo teste começa do zero e nenhuma tabela velha fica para trás. O usuário desse teste não tem acesso à `PROD`. Se algo passar batido, as últimas 5 imagens continuam no ECR e dá para voltar.

<img src="docs/imagens/checks-do-pr.png" width="560" alt="Aba Checks de um pull request no GitHub, com os testes validar e snowflake-dev e a limpeza do DEV concluídos">

*Um pull request real: os dois testes antes do merge e a limpeza do DEV depois dele.*

<img src="docs/imagens/deploy-github-actions.png" width="800" alt="Deploy concluído no GitHub Actions: imagens do dlt e do dbt publicadas e fluxo atualizado em 1 minuto e 31 segundos">

*Um deploy completo, das imagens ao fluxo, em um minuto e meio.*

## Snowflake: onde os dados ficam

| Banco | Para que serve | Quem escreve |
| --- | --- | --- |
| `RAW` | Dado bruto, como a Câmara publicou | Só o dlt |
| `PROD` | `STAGING` (limpo) e `MARTS` (pronto para análise) | Só o dbt |
| `DEV` | Testar cada pull request antes da produção | O teste do GitHub |

- **Um usuário para cada ferramenta.** O dlt não enxerga a `PROD`, e o dbt lê a `RAW`, mas não consegue alterá-la. Se uma credencial vazar, o estrago é limitado.
- **Sem senha.** São usuários de serviço, que entram com par de chaves. A chave privada fica no Parameter Store da AWS, e o container a recebe na hora de rodar.
- **Um warehouse para cada uso**, no menor tamanho (X-Small). Eles desligam após 60 segundos sem uso, e assim consigo ver quanto cada um gasta.
- **Limite de gasto.** Um resource monitor suspende os warehouses se o mês passar de 15 créditos.

## dbt: do dado bruto à análise

O dbt transforma os dados com SQL versionado no Git. São 17 modelos e um snapshot, todos gravados como tabela.

<img src="docs/imagens/tabelas-snowflake.png" width="800" alt="Consulta no Snowflake com parte das tabelas da STAGING e da MARTS e o número de linhas de cada uma">

*Parte das tabelas em produção, com o número de linhas.*

**`STAGING`: arrumar a casa.** Aqui ficam as correções: tira repetições, acerta o sinal dos valores, padroniza textos e cria uma chave para cada lançamento, porque a Câmara não fornece uma. O CPF de fornecedores fica na `RAW` e não chega até aqui.

**`MARTS`: responder perguntas.** É um modelo dimensional em floco de neve. A fato guarda os gastos, e as dimensões explicam quem gastou, com o quê, onde e quando.

```mermaid
flowchart LR
    F[fct_despesas<br/>um lançamento por linha]
    F --> D[dim_deputados] --> P[dim_partidos]
    D --> U[dim_ufs] --> R[dim_regioes]
    F --> T[dim_tipos_despesa] --> C[dim_categorias_despesa]
    F --> DT[dim_datas] --> M[dim_meses]
    F --> M
    F --> FO[dim_fornecedores]
```

Três tabelas de resumo já trazem as contas prontas: gasto por mês e região, peso de cada fornecedor e variação mensal.

**Carga incremental.** A fato substitui só os anos que vieram na carga. A Câmara corrige e remove notas antigas, então acrescentar apenas as novas deixaria erros para trás.

**Histórico de partidos.** As listas que o pipeline carrega trazem só o partido atual do deputado. Um snapshot do dbt compara cada carga com a anterior: se alguém mudou de partido, ele fecha a linha antiga com a data e abre uma nova. O histórico começa no dia em que o snapshot entrou no ar, porque ele não recupera o passado.

### Como o dbt vai para produção

O projeto dbt vira uma imagem Docker, como qualquer aplicação. Depois do merge, o GitHub Actions publica a imagem, e a próxima carga executa `dbt build --target prod` no Fargate. O SQL é o mesmo em todo lugar, e muda só o destino: DuckDB, Snowflake `DEV` ou Snowflake `PROD`.

### Testes

| Tipo | O que pega | Quantos |
| --- | --- | --- |
| Unit test | Erro na lógica do SQL, antes de tocar no dado real | 10 |
| Contrato | Coluna que sumiu ou mudou de tipo | 13 |
| Data test | Valor nulo, repetido ou sem ligação entre tabelas | 61 |
| Regra de negócio | Total que não fecha, volume que cai de repente ou histórico com falha | 9 |

O `dbt build` testa cada tabela antes de construir a seguinte, então um erro grave na `STAGING` não chega à `MARTS`. Se o volume de um ano cair mais de 5%, a `MARTS` fica como estava e o alerta é enviado.

Este é um dos unit tests, resumido. Ele garante que uma nota dividida em duas linhas não seja contada em dobro:

```yaml
- name: documento_dividido_nao_conta_em_dobro
  model: stg_despesas
  given:
    - input: source('camara', 'despesas')
      rows:
        - {ide_documento: '1', vlr_documento: 295.50, vlr_liquido: -283.50}
        - {ide_documento: '1', vlr_documento: 295.50, vlr_liquido: -12.00}
  expect:
    rows:
      - {valor_documento: 295.50, valor_liquido: 283.50}
      - {valor_documento: 295.50, valor_liquido: 12.00}
```

## Dados pessoais e LGPD

Os dados são públicos, mas isso não tira a proteção da LGPD: mesmo com dado público, é preciso ter uma finalidade e usar só o necessário. O objetivo aqui é analisar gasto público, e cada dado pessoal foi avaliado por essa régua.

| Dado | Decisão | Motivo |
| --- | --- | --- |
| CPF do deputado | Não é carregado | O código do deputado já o identifica |
| Nome do passageiro | Não é carregado | Pode ser de terceiros, e não muda a análise |
| CPF de fornecedor | Fica só na `RAW` | Serve para separar pessoa física de empresa, e não segue adiante |
| Nome do fornecedor | Chega à `MARTS` | Saber quem recebeu dinheiro público é o propósito da análise |

- **O CPF não vira hash.** São só 11 dígitos: dá para testar todas as combinações e descobrir o original. Esconder assim seria uma falsa segurança.
- **Acesso limitado.** Só o dlt, o dbt, o usuário de teste do GitHub e o administrador chegam à `RAW`. Quem consome a `MARTS` não precisa de acesso a ela.
- **Um teste vigia a regra.** Se alguém mudar o SQL e deixar um CPF passar da `RAW`, o unit test falha e a mudança não vai para produção.

Em uma empresa, eu acrescentaria prazo de retenção para a `RAW` e mascaramento de colunas no Snowflake.

## Problemas que encontrei no caminho

**As passagens aéreas sumiram da fonte.** Na primeira carga automática, em 24/12, o arquivo da Câmara veio com 24% menos linhas. O teste de volume barrou a carga, o alerta chegou por e-mail e as tabelas de gastos continuaram com os dados completos da véspera. Para achar a causa, comparei os dois dias por tipo de despesa:

| Tipo de despesa | 23/12 | 24/12 |
| --- | --- | --- |
| Passagem aérea (SIGEPA) | 44.000 | **0** |
| Combustíveis e lubrificantes | 66.123 | 66.266 |
| Manutenção de escritório | 16.896 | 16.917 |
| Total de lançamentos | 184.525 | 140.015 |

Baixei o arquivo direto do site da Câmara e confirmei: ele foi publicado sem essas passagens. Sem o teste, a análise mostraria uma queda de R$ 42 milhões que nunca aconteceu.

**A API entregava listas cortadas.** Algumas páginas voltavam vazias, sem erro nenhum. Só percebi porque o código comparava o que chegou com o total informado. Passei a usar o arquivo anual oficial para as despesas e deixei a API só para deputados e partidos.

**O valor seria contado em dobro.** Uma nota de R$ 295,50 aparecia em duas linhas, uma de R$ 283,50 e outra de R$ 12,00, e as duas repetiam o valor cheio. A minha primeira regra somaria a nota duas vezes, e nenhum teste reclamava. Descobri analisando o arquivo real, e hoje um unit test protege essa regra.

**Uma carga ficou parada 15 minutos no Fargate, sem erro.** Testei cada parte separada: a mesma imagem, com a mesma configuração, funcionou fora do Fargate em cerca de um minuto. Não consegui provar a causa. O que pude melhorar foi a reação: esperas curtas, nova tentativa e um registro por passo, para não ficar no escuro de novo.

## O que os dados mostram

Em 2026, até 23/12, o Sudeste é a região que mais gastou no total: R$ 78 milhões. Mas ele também tem mais deputados. Dividindo pelas cadeiras de cada região, a ordem muda:

| Região | Total | Por cadeira |
| --- | --- | --- |
| Norte | R$ 31,2 mi | **R$ 480 mil** |
| Nordeste | R$ 69,5 mi | R$ 461 mil |
| Sul | R$ 35,2 mi | R$ 457 mil |
| Sudeste | R$ 78,0 mi | R$ 436 mil |
| Centro-Oeste | R$ 17,0 mi | R$ 416 mil |

<img src="docs/imagens/gasto-por-regiao.png" width="800" alt="Resultado da consulta por região no Snowflake, com gasto em milhões, número de deputados e valor por deputado">

*O resultado no Snowflake, com o gasto em milhões e o valor por deputado em milhares de reais.*

Os totais são o valor pago pela Câmara. As devoluções feitas pelos deputados ficam em uma coluna separada e somaram R$ 213 mil, cerca de 0,1% do total.

Uma hipótese é a distância até Brasília, que encarece as passagens. Ela ainda não foi testada.

## O que eu faria em seguida

- **Terraform.** Criei os recursos pelo console para entender cada um. O próximo passo é descrevê-los em código.
- **Um ambiente de homologação na AWS.** O dbt já é testado no Snowflake antes do merge, mas os containers e o fluxo só rodam em produção.
- **Um teste por tipo de despesa.** O teste de volume percebe que faltam linhas, mas não diz quais. Um teste por tipo apontaria a causa já no alerta.
- **Partido na época do gasto.** O snapshot já guarda as trocas de partido. O próximo passo é ligar esse histórico à fato, para somar cada gasto no partido certo, e completar as trocas antigas com o histórico de filiações que a Câmara publica.

## Rodar no seu computador

Não precisa de conta na AWS nem no Snowflake, só de Python 3.12.

```bash
cd ingestao
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python camara.py --destino duckdb
cd ../dbt
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt dbt-duckdb==1.12.0
.venv/bin/dbt build --profiles-dir . --target duckdb
```

| Pasta | Conteúdo |
| --- | --- |
| `ingestao/` | Código do dlt e testes |
| `dbt/` | Modelos, snapshot, testes e contratos |
| `orquestracao/` | Definição do fluxo no Step Functions |
| `.github/workflows/` | Testes e deploy |

Fonte: [Dados Abertos da Câmara dos Deputados](https://dadosabertos.camara.leg.br).
