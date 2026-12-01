# Data lake na AWS com dados de inflação (IPCA/IBGE)

[![Data lake](https://github.com/anneetwo/data-lake-aws-ipca/actions/workflows/data-lake.yml/badge.svg)](https://github.com/anneetwo/data-lake-aws-ipca/actions/workflows/data-lake.yml)
![AWS](https://img.shields.io/badge/AWS-S3%20·%20Lambda%20·%20IAM-FF9900?logo=amazonwebservices&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-IaC-7B42BC?logo=terraform&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-consultas%20no%20S3-FFF000?logo=duckdb&logoColor=black)

Data lake em duas camadas (**raw** e **curated**) na AWS: os dados de inflação do IBGE chegam no **S3**, uma **Lambda** é disparada automaticamente para limpar e particionar os dados, e as análises são feitas com SQL direto sobre o S3. Toda a infraestrutura é criada com **Terraform**.

> ℹ️ **Ambiente:** o projeto roda numa AWS simulada com [LocalStack](https://www.localstack.cloud/), dentro do GitHub Actions, sem custo e sem conta na AWS. O código e o Terraform são os mesmos que seriam usados na AWS real: basta trocar `tflocal` por `terraform` e remover a variável `AWS_ENDPOINT_URL`.

**Pergunta de negócio:** quais grupos de despesa mais pesaram na inflação dos últimos 12 meses?

![IPCA acumulado em 12 meses por grupo](docs/ipca_12m_por_grupo.png)

## 📊 Principais achados

Dados de nov/2023 a out/2026 (IPCA, variação mensal por grupo).

- **Inflação de 4,63% nos últimos 12 meses** (nov/2025 a out/2026), puxada por **Educação (5,97%)**, **Despesas pessoais (5,81%)** e **Alimentação e bebidas (5,71%)**.
- **Artigos de residência (2,89%)**, **Vestuário (3,21%)** e **Transportes (3,22%)** subiram bem abaixo da média.
- **Fevereiro é o mês de choque da Educação:** as quatro maiores altas mensais de um grupo em toda a série acontecem em fevereiro (três de Educação e uma de Habitação), com Educação chegando a 5,21% em fev/2026, efeito dos reajustes de mensalidade no início do ano letivo.
- IPCA fechado de **2024: 4,83%**, o mesmo valor oficial divulgado pelo IBGE, o que confirma que o pipeline calcula o acumulado corretamente. Em 2025 o índice fechou em 4,26%.

## 🏗️ Arquitetura

```mermaid
flowchart LR
    A[API SIDRA<br/>IBGE] -->|ingestao.py| B[(S3 raw<br/>JSON bruto)]
    B -->|evento ObjectCreated| C[Lambda<br/>transformar.py]
    C -->|CSV particionado<br/>ano=AAAA| D[(S3 curated)]
    D -->|SQL com DuckDB| E[Resultados<br/>e gráficos]
    T[Terraform] -.cria.-> B & C & D
```

| Componente | Papel |
|---|---|
| **S3 raw** | Guarda a resposta da API sem alterações, organizada por data de ingestão (`dt=AAAA-MM-DD`) |
| **Lambda** | Disparada a cada arquivo novo na raw: filtra o índice geral e os 9 grupos, tipa os valores e grava um CSV por ano |
| **S3 curated** | Dados limpos, particionados no padrão Hive (`ano=2026/`), prontos para consulta |
| **IAM** | A Lambda só pode ler a raw e escrever na curated (menor privilégio) |
| **DuckDB** | Faz o papel do Athena: SQL direto sobre os arquivos do S3, lendo as partições |
| **Terraform** | Cria buckets, bloqueio de acesso público, papel IAM, Lambda e o gatilho S3 → Lambda |

## 🔧 Decisões técnicas

- **Arquitetura orientada a eventos:** ninguém chama a Lambda manualmente. O upload na raw dispara a transformação, como num data lake real.
- **Raw imutável:** o dado bruto nunca é alterado. Se a regra de limpeza mudar, dá para reprocessar o histórico.
- **Particionamento por ano:** consultas que filtram o período leem só as partições necessárias.
- **Leitura da API pelo cabeçalho:** a SIDRA identifica as colunas por posição (`D3C`, `D4N`...). A Lambda localiza o mês e o grupo pelo nome no cabeçalho, para não quebrar se a ordem mudar.
- **Inflação acumulada com juros compostos:** o acumulado é `∏(1 + variação) − 1`, calculado em SQL com `exp(sum(ln(...)))`, e não a soma das variações mensais.
- **Testes sem nuvem:** a Lambda é testada com o S3 simulado do `moto`. O teste de ponta a ponta sobe o LocalStack, aplica o Terraform e roda o fluxo completo a cada push e todo mês.

## ▶️ Como executar

### No GitHub (automático)

O workflow `Data lake (LocalStack)` roda a cada push, todo dia 12 e sob demanda (aba *Actions → Run workflow*), e publica os resultados em `resultados/` e `docs/`.

### Localmente (precisa de Docker e Terraform)

```bash
pip install -r requirements.txt terraform-local awscli-local
docker run -d -p 4566:4566 -v /var/run/docker.sock:/var/run/docker.sock localstack/localstack:4.4

export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
export AWS_ENDPOINT_URL=http://localhost:4566

cd infra && tflocal init && tflocal apply -auto-approve && cd ..
python -m src.ingestao                 # IBGE -> S3 raw (dispara a Lambda)
python scripts/aguardar_curated.py     # espera a curated ficar pronta
python -m src.consultas                # SQL sobre o S3
pytest -q
```

## 📁 Estrutura

```
├── infra/                 # Terraform: S3, IAM, Lambda e gatilho
├── lambda_fn/
│   └── transformar.py     # Lambda raw -> curated
├── src/
│   ├── ingestao.py        # API SIDRA -> S3 raw
│   └── consultas.py       # SQL com DuckDB sobre a curated
├── scripts/               # utilitários do workflow
├── tests/                 # testes da Lambda com moto
├── resultados/            # tabelas geradas (CSV)
└── .github/workflows/     # pipeline de ponta a ponta com LocalStack
```

## 📚 Fonte

IBGE, [Sistema SIDRA](https://sidra.ibge.gov.br/tabela/7060), tabela 7060: IPCA, variação mensal por grupo.

---

Feito por **Nubia Anne** · [Portfólio](https://anneetwo.github.io/anneetwo/) · [LinkedIn](https://www.linkedin.com/in/nubiaanne2022/)
