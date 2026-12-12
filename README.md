# NorthMart — Data Engineering 2026/27

Plataforma de dados da NorthMart construída em três etapas (PA1, PA2, PA3) para a unidade curricular de Data Engineering do IPB.

## Grupo

| Nome | Número |
|---|---:|
| Henrique Belloli Dos Santos | 69607 |
| Maria Eduarda Soares Romana Silva | 69584 |

## Setup

O `requirements.txt` serve para as três PAs (a PA3 acrescenta o `pyspark`). Ele pede **Python 3.12** e inclui o Airflow, que não roda nativamente no Windows, por isso o ambiente é montado no Ubuntu do WSL (ou noutro Linux/macOS). O passo a passo está em [PA2 → Preparar o ambiente](#preparar-o-ambiente-ubuntu-no-wsl). Ele cria o venv em `~/venvs/northmart`.

Para rodar os scripts da PA1, basta ativar o venv, a partir da raiz do repositório:

```bash
source ~/venvs/northmart/bin/activate
```

Não use o `pa2_env.sh` para a PA1: ele aponta o `NORTHMART_DB` para o banco da PA2, e os scripts da PA1 gravariam nele em vez de em `data/northmart.duckdb`.

### Dados de origem

Os arquivos de origem não são versionados. Antes de rodar qualquer script, coloque em `data/source/`:

1. Os 9 CSVs do [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (Kaggle), com os nomes originais.
2. O arquivo `northmart_seller_profiles.json` (página da disciplina no virtual.ipb.pt).

Contagem esperada de linhas:

| Arquivo | Linhas |
|---|---:|
| olist_customers_dataset.csv | 99 441 |
| olist_geolocation_dataset.csv | 1 000 163 |
| olist_order_items_dataset.csv | 112 650 |
| olist_order_payments_dataset.csv | 103 886 |
| olist_order_reviews_dataset.csv | 99 224 |
| olist_orders_dataset.csv | 99 441 |
| olist_products_dataset.csv | 32 951 |
| olist_sellers_dataset.csv | 3 095 |
| product_category_name_translation.csv | 71 |
| northmart_seller_profiles.json | 3 095 registros |

## Estrutura do repositório

```
├── README.md
├── requirements.txt
├── mock_api.py     # API simulada da PA2 (uvicorn mock_api:app --port 8000)
├── pa2_env.sh      # ativa o venv e define as variáveis da PA2
├── architecture/   # diagramas (PA1, PA2) e data_protection.md (PA3)
├── data/
│   ├── source/     # CSVs da Olist, JSON de sellers e parquet da API (não versionado)
│   ├── raw/        # respostas da API por data (PA2, não versionado)
│   ├── staging/    # arquivos intermediários (Parquet do experimento da PA3, não versionado)
│   └── curated/    # exports em Parquet e saídas finais
├── sql/            # SQL da PA1 e PA2; erase_customer.sql e security_policies.sql (PA3)
├── src/            # código Python: extração e carga da API (PA2), erase_customer.py (PA3)
├── dbt/            # PA2: projeto dbt (staging, marts e testes)
├── airflow/
│   └── dags/       # PA2: DAG northmart_daily
├── tests/          # verificações fora do dbt (idempotência, papéis, marts sem dados pessoais)
├── exploration/    # PA3 Parte B: scripts do Spark e diário (log.md)
└── evidence/       # benchmark, saídas do dbt test, print da grid, contagens
```

---

## PA1 — Dos arquivos brutos ao star schema

### Como reproduzir

Todos os comandos são executados a partir da raiz do repositório, com o ambiente virtual ativo. O banco DuckDB é criado em `data/northmart.duckdb` (não versionado).

**1. Carregar a camada raw**

```bash
python src/run_sql.py sql/load_raw.sql
```

Cria uma tabela `raw_*` para cada arquivo de `data/source/`, sem nenhuma transformação, e no final mostra a contagem de linhas de cada tabela (deve bater com a tabela da seção "Dados de origem").

| Tabela | Origem |
|---|---|
| raw_orders | olist_orders_dataset.csv |
| raw_order_items | olist_order_items_dataset.csv |
| raw_customers | olist_customers_dataset.csv |
| raw_products | olist_products_dataset.csv |
| raw_sellers | olist_sellers_dataset.csv |
| raw_payments | olist_order_payments_dataset.csv |
| raw_reviews | olist_order_reviews_dataset.csv |
| raw_geolocation | olist_geolocation_dataset.csv |
| raw_category_translation | product_category_name_translation.csv |
| raw_seller_profiles | northmart_seller_profiles.json (campos aninhados mantidos como STRUCT) |

**2. Profiling da camada raw**

```bash
python src/run_sql.py sql/profiling.sql > evidence/profiling_output.txt
```

Roda todas as verificações de qualidade sobre as tabelas raw e guarda a saída (queries e resultados) em `evidence/profiling_output.txt`. Os achados estão na seção "Tarefa 1".

**3. Construir o star schema**

```bash
python src/run_sql.py sql/load_raw.sql sql/build_model.sql > evidence/build_model_output.txt
```

Recarrega a camada raw a partir dos arquivos de origem e, em seguida, constrói o modelo: achata e deduplica os perfis do JSON (`stg_seller_profiles`), cria `dim_date`, `dim_customer`, `dim_product`, `dim_seller` e `fact_sales`, e termina com 15 checagens referenciais e de qualidade. A saída fica em `evidence/build_model_output.txt`. Todas as checagens devem mostrar `OK`.

**4. Exportar a fato para CSV e Parquet**

```bash
python src/run_sql.py sql/export_parquet.sql
```

Gera em `data/curated/` a mesma fato em três formatos: `fact_sales.csv`, `fact_sales.parquet` e `fact_sales_partitioned/` (uma pasta por `year_month`). No final, confere que os três têm 112 650 linhas e a mesma soma de `price`. O CSV não é versionado (é só a base de comparação e é recriado por este passo).

**5. Rodar o benchmark**

```bash
python src/benchmark.py > evidence/benchmark_output.txt
```

Mede o tamanho de cada formato e o tempo das três queries de `sql/benchmark_queries.sql` em cada um, confere se as respostas são iguais nos três formatos e grava os números em `evidence/benchmark_results.csv`.

Para medir de novo sem apagar a primeira rodada, passe outro arquivo de resultados:

```bash
python src/benchmark.py evidence/benchmark_results_rodada2.csv > evidence/benchmark_output_rodada2.txt
```

**6. Analisar os arquivos Parquet**

```bash
python src/run_sql.py sql/parquet_analysis.sql > evidence/parquet_analysis_output.txt
```

Lê só os metadados dos arquivos de `data/curated/` e o plano de execução da query 2: quanto cada coluna ocupa, quantos row groups o arquivo único tem, quantas linhas e quantos KB tem cada partição e quantos arquivos o filtro por mês lê. Esses números sustentam a análise da Tarefa 4.

### Tarefa 1 — Achados do profiling

Script: [`sql/profiling.sql`](sql/profiling.sql) · Saída completa: [`evidence/profiling_output.txt`](evidence/profiling_output.txt)

O profiling mediu, em todas as 10 tabelas raw: quantidade de linhas, unicidade das chaves, duplicados, porcentagem de nulos, registros órfãos entre tabelas e regras de negócio (ordem das datas, valores impossíveis, textos sem padrão).

#### Resumo por tabela: linhas, chaves, duplicados e nulos

| Tabela | Linhas | Chave | Valores distintos da chave | Duplicados na chave | Colunas com nulos (% de nulos) |
|---|---:|---|---:|---:|---|
| raw_orders | 99 441 | `order_id` | 99 441 | 0 | `order_approved_at` 0,16%, `order_delivered_carrier_date` 1,79%, `order_delivered_customer_date` 2,98% |
| raw_order_items | 112 650 | `order_id + order_item_id` | 112 650 | 0 | nenhuma |
| raw_customers | 99 441 | `customer_id` | 99 441 | 0 | nenhuma |
| raw_customers | 99 441 | `customer_unique_id` (pessoa) | 96 096 | 3 345 (mesma pessoa em pedidos diferentes) | — |
| raw_products | 32 951 | `product_id` | 32 951 | 0 | `product_category_name`, `product_name_lenght`, `product_description_lenght`, `product_photos_qty` 1,85%; peso e dimensões 0,01% |
| raw_sellers | 3 095 | `seller_id` | 3 095 | 0 | nenhuma |
| raw_payments | 103 886 | `order_id + payment_sequential` | 103 886 | 0 | nenhuma |
| raw_reviews | 99 224 | `review_id` | 98 410 | 814 | `review_comment_title` 88,34%, `review_comment_message` 58,70% |
| raw_geolocation | 1 000 163 | `geolocation_zip_code_prefix` | 19 015 | 981 148 (não é chave; 261 831 linhas são cópias exatas) | nenhuma |
| raw_category_translation | 71 | `product_category_name` | 71 | 0 | nenhuma |
| raw_seller_profiles (JSON) | 3 095 | `seller_id` | 3 070 | 25 | `shipping`, `shipping.carriers`, `shipping.handling_days` 0,97% (30 perfis) |

#### Principais achados

| # | Fonte | Achado | Impacto e tratamento no modelo |
|---|---|---|---|
| 1 | JSON | **25 `seller_id` repetidos**: 3 095 registros para 3 070 sellers. Cada um tem duas versões; a mais antiga é sempre de 2017-06-15 09:00, e em 7 casos o `tier` muda entre as versões (ex.: bronze → silver). | Juntar direto com a fato duplicaria as vendas desses sellers. Fica só a versão com o `updated_at` mais recente. |
| 2 | JSON | **`tier` escrito de 9 formas**: além de `bronze`, `silver` e `gold`, aparecem `Bronze ` (com espaço, 21), `BRONZE` (19), `SILVER` (7), `Silver ` (6), `Gold ` (5) e `GOLD` (2). **30 perfis não têm o bloco `shipping`**, logo não têm `handling_days`. | Agrupar por tier daria 9 grupos em vez de 3. O tier passa por `lower(trim(...))`. O `handling_days` ausente fica nulo (desconhecido), não 0. |
| 3 | JSON | **Cobertura incompleta nos dois sentidos**: 15 perfis não pertencem a nenhum seller da Olist e são dados de teste (e-mail `new_N@example.com`, mesmo telefone `+55 11 90000-0000`, mesmo `updated_at`). E 40 sellers da Olist não têm perfil; eles vendem 769 itens, R$ 78 585,05. | Os 15 perfis de teste são descartados (a `dim_seller` parte de `raw_sellers`). Os 40 sellers sem perfil continuam no modelo com tier `unknown`, para não perder as vendas deles. |
| 4 | JSON | **141 perfis com `joined_on` depois do `updated_at`**: o perfil teria sido atualizado antes de o seller existir. Já o `joined_on` é coerente com as vendas: nenhum seller vendeu antes da data de entrada. | O `joined_on` é usado como data de entrada. O `updated_at` serve só para escolher a versão mais recente do perfil. |
| 5 | customers | **`customer_id` não identifica a pessoa**: são 99 441 `customer_id` para 96 096 pessoas (`customer_unique_id`). O `customer_id` muda a cada pedido, e 3 345 registros são da mesma pessoa voltando a comprar. | Contar clientes por `customer_id` infla o número em 3,5%. A `dim_customer` guarda o `customer_unique_id` como atributo e a contagem de clientes usa ele. |
| 6 | products | **610 produtos sem categoria** (1,85%), que também não têm nome, descrição nem fotos. Eles somam 1 603 itens vendidos e R$ 179 535,28. Além disso, 2 categorias não têm tradução (`pc_gamer` e `portateis_cozinha_e_preparadores_de_alimentos`), com 24 itens. | Um JOIN simples descartaria R$ 185 mil de vendas no top 5 de categorias. Produto sem categoria recebe "sem_categoria" e categoria sem tradução usa o nome em português. |
| 7 | orders | **775 pedidos sem nenhum item** (603 `unavailable`, 164 `canceled`, entre outros). O mês 2016-11 não tem nenhum pedido, e as pontas do período estão quase vazias: 2016-09 (4), 2016-12 (1), 2018-09 (16) e 2018-10 (4). | Pedidos sem itens não entram numa fato com grão de item. A `dim_date` é um calendário contínuo, para o mês vazio aparecer como zero e não sumir. O benchmark usa um mês completo (2017-11). |
| 8 | payments | **Pagamento não bate com os itens em 380 pedidos**: em 232 deles se pagou mais de R$ 1 acima do preço + frete (juros do parcelamento). Há também 1 pedido sem pagamento e 3 pagamentos `not_defined` com valor 0. | Pagamento é registrado por pedido, não por item. Por isso fica fora da fato, e a receita é medida pelo `price` dos itens. |
| 9 | geolocation | **26% das linhas são duplicadas exatas** (261 831 de 1 000 163), com até 1 146 linhas para o mesmo CEP. Há 42 coordenadas fora do Brasil, 8 CEPs em dois estados e a mesma cidade com e sem acento (`são paulo` 24 918 vezes, `sao paulo` 135 800). | A tabela não é usada no star schema: cidade e estado já vêm de customers e sellers. |

#### Catálogo completo de inconsistências

Todos os números abaixo vêm de `evidence/profiling_output.txt`.

| Fonte | Verificação | Resultado | Tratamento |
|---|---|---|---|
| orders | `order_id` único | 0 duplicados | — |
| orders | Pedidos sem cliente | 0 | — |
| orders | Nulos em `order_approved_at` / `order_delivered_carrier_date` / `order_delivered_customer_date` | 0,16% / 1,79% / 2,98% | Datas não viram medida no PA1; a fato usa só a data da compra (0% nulo). |
| orders | Entregue à transportadora antes da compra | 166 | Valores mantidos como vieram; não usados no modelo. |
| orders | Entregue à transportadora antes da aprovação | 1 359 | Idem. |
| orders | Entregue ao cliente antes da transportadora | 23 | Idem. |
| orders | Status `delivered` sem data de entrega / sem aprovação | 8 / 14 | Idem. |
| orders | Status `canceled` com data de entrega | 6 | Idem. |
| orders | Itens de pedidos `canceled` e `unavailable` | 542 itens (R$ 95 235,27) e 7 itens (R$ 2 007,69) | Ficam na fato com o `order_status`; as queries de receita excluem esses dois status. |
| orders | Dias sem nenhum pedido entre a primeira e a última compra | 140 | `dim_date` contínua. |
| order_items | Chave `order_id + order_item_id` | 0 duplicados | — |
| order_items | Itens órfãos (sem pedido, produto ou seller) | 0 | Checagem repetida no build do modelo. |
| order_items | Preço ≤ 0 / frete negativo | 0 / 0 | — |
| order_items | Frete zero / frete maior que o preço | 383 / 4 124 | Valores plausíveis (frete grátis, produtos baratos); mantidos. |
| order_items | Mesmo produto em várias linhas do mesmo pedido | 7 088 combinações | Não existe coluna de quantidade: cada linha é uma unidade, e "itens vendidos" = número de linhas. |
| order_items | Pedidos com mais de um seller | 1 278 | O seller pertence ao item, não ao pedido; reforça o grão de item. |
| order_items | Prazo de envio > 60 dias após a compra | 12 (até 2020-04-09) | `shipping_limit_date` não entra no modelo. |
| customers | Pessoas com mais de um CEP | 250 | O endereço fica ligado ao `customer_id` (endereço daquele pedido). |
| customers | CEPs com mais de um nome de cidade | 39 (ex.: `embu` / `embu das artes`, `paraty` / `parati`) | Análises geográficas por estado (27 UFs válidas, 0 nulos). |
| customers | CEP fora da geolocalização | 278 | Geolocalização não usada. |
| products | Sem peso ou dimensões / peso zero | 2 / 4 | Atributos não usados nas análises do PA1. |
| products | Colunas com erro de grafia (`product_name_lenght`, `product_description_lenght`) | 2 colunas | Renomeadas para `length` no modelo. |
| products | Categorias quase repetidas (`casa_conforto` e `casa_conforto_2`, `eletrodomesticos` e `eletrodomesticos_2`) | 2 pares | Mantidas como vieram (não há como saber se são a mesma). |
| sellers | Cidade fora do padrão (barra, hífen, vírgula, espaço duplo, acento, número, e-mail) | 27 sellers, ex.: `sao paulo - sp`, `sp / sp`, `sbc/sp`, `04482255`, `vendas@creditparts.com.br` | Análises geográficas por estado (0 nulos). |
| sellers | "sao paulo" escrito de formas diferentes | 7 variações além da correta (`sao paulop`, `sao  paulo`, `são paulo`...) | Idem. |
| sellers | CEP fora da geolocalização | 7 | Geolocalização não usada. |
| reviews | `review_id` usado em mais de um pedido | 789 ids (814 linhas extras) | Avaliações ficam fora da fato. |
| reviews | Pedidos com mais de uma avaliação / sem avaliação | 547 / 768 | Idem. |
| reviews | Avaliação criada antes da compra | 64 | Idem. |
| reviews | Título / comentário nulos | 88,34% / 58,70% | Texto livre não é carregado no modelo. |
| payments | Valor zero / 0 parcelas | 9 / 2 | Pagamentos fora da fato. |
| JSON | E-mail e telefone dos sellers | dados pessoais em 100% dos perfis | Não entram no modelo (não são necessários para análise de vendas). |

#### Prevenção: verificações automáticas no build

Para que esses problemas não voltem sem ninguém perceber, o `build_model.sql` termina com verificações que precisam dar o resultado esperado:

- A fato tem 112 650 linhas e a mesma soma de `price` da `raw_order_items` (nenhum item perdido ou duplicado nos JOINs).
- Nenhuma linha da fato sem dimensão correspondente (0 órfãos em cada chave).
- A `dim_seller` tem exatamente uma linha por `seller_id` (3 095).
- O `tier` só tem os valores `bronze`, `silver`, `gold` ou `unknown`.
- O `handling_days` é nulo ou maior que zero.
- As surrogate keys de cada dimensão são únicas.

No PA2, essas mesmas regras viram testes do dbt.

### Tarefa 2 — Star schema

Diagrama completo, dicionário de colunas e todas as decisões: [`architecture/star_schema.md`](architecture/star_schema.md)

```mermaid
erDiagram
    dim_date     ||--o{ fact_sales : "date_key"
    dim_customer ||--o{ fact_sales : "customer_key"
    dim_product  ||--o{ fact_sales : "product_key"
    dim_seller   ||--o{ fact_sales : "seller_key"

    fact_sales {
        varchar order_id PK
        bigint order_item_id PK
        integer date_key FK
        integer customer_key FK
        integer product_key FK
        integer seller_key FK
        varchar order_status
        double price
        double freight_value
        double total_value
    }
    dim_date {
        integer date_key PK
        date full_date
        varchar year_month
    }
    dim_customer {
        integer customer_key PK
        varchar customer_id
        varchar customer_unique_id
        varchar state
    }
    dim_product {
        integer product_key PK
        varchar product_id
        varchar category_name
        varchar category_name_english
    }
    dim_seller {
        integer seller_key PK
        varchar seller_id
        varchar state
        varchar tier
        date joined_on
        bigint handling_days
    }
```

**Grão:** uma linha por item de pedido (`order_id + order_item_id`), ou seja, uma unidade de um produto vendida por um seller num pedido. São 112 650 linhas. Esse grão é necessário porque preço, frete, produto e seller pertencem ao item: 1 278 pedidos têm itens de mais de um seller, e a fonte não tem coluna de quantidade (3 unidades do mesmo produto viram 3 linhas).

**Medidas:** `price` (preço do item), `freight_value` (frete do item) e `total_value` (`price + freight_value`), todas aditivas. A quantidade de itens vendidos é `count(*)`. A **receita** é `sum(price)` excluindo os pedidos `canceled` e `unavailable`, que continuam na fato com o `order_status` mas não geraram venda.

**Dimensões:** `dim_date` (calendário contínuo de 791 dias, 2016-09-01 a 2018-10-31), `dim_customer` (99 441 linhas), `dim_product` (32 951) e `dim_seller` (3 095, com `tier`, `joined_on` e `handling_days` vindos do JSON).

**Decisão de modelagem não óbvia — a `dim_customer` tem uma linha por `customer_id`, não por pessoa.** Na Olist, o `customer_id` é criado a cada pedido: são 99 441 ids para 96 096 pessoas (`customer_unique_id`). Escolhemos o `customer_id` como grão da dimensão porque o pedido já traz esse id (o JOIN com a fato é direto) e porque cada linha guarda o endereço daquela compra: 250 pessoas mudaram de CEP entre pedidos, e com uma linha por pessoa seria preciso escolher um endereço e reescrever o histórico. O `customer_unique_id` fica como atributo da dimensão, e é ele que conta clientes: `count(DISTINCT customer_unique_id)`. Contar por `customer_key` infla o número de clientes em 3,5%.

### Tarefa 3 — Implementação do modelo

Script: [`sql/build_model.sql`](sql/build_model.sql) · Saída: [`evidence/build_model_output.txt`](evidence/build_model_output.txt)

O modelo é construído só com SQL, a partir das tabelas raw, nesta ordem:

1. **`stg_seller_profiles`**: achata os campos aninhados do JSON (`profile.tier`, `profile.joined_on`, `shipping.handling_days`), normaliza o tier com `lower(trim(...))` e mantém só a versão mais recente de cada seller (`row_number()` por `seller_id`, ordenado por `updated_at` decrescente). Resultado: 3 070 perfis, um por seller.
2. **Dimensões**: cada uma ganha uma surrogate key inteira, gerada com `row_number()` na ordem da chave natural, para que a mesma linha receba a mesma chave a cada execução. A `dim_seller` parte dos 3 095 sellers da Olist e recebe `tier`, `joined_on` e `handling_days` do perfil, com `tier = 'unknown'` para os 40 sellers sem perfil.
3. **`fact_sales`**: uma linha por item de `raw_order_items`, com a data e o status vindos de `raw_orders` e as surrogate keys das dimensões. Todos os JOINs são `LEFT JOIN`, para que um item sem correspondência não desapareça em silêncio: ele fica com a chave nula, e as checagens acusam.
4. **Checagens**: 15 verificações que comparam o valor encontrado com o esperado.

| Verificação | Encontrado | Esperado | Resultado |
|---|---:|---:|---|
| Fato: linhas iguais às de `raw_order_items` | 112 650 | 112 650 | OK |
| Fato: `order_id + order_item_id` sem duplicados | 0 | 0 | OK |
| Fato: soma de `price` (em centavos) igual à da raw | 1 359 164 370 | 1 359 164 370 | OK |
| Órfãos: fato sem `dim_date` / `dim_customer` / `dim_product` / `dim_seller` | 0 / 0 / 0 / 0 | 0 | OK |
| `dim_date`: `date_key` sem duplicados | 0 | 0 | OK |
| `dim_customer`, `dim_product`, `dim_seller`: uma linha por chave natural da raw | 99 441 / 32 951 / 3 095 | 99 441 / 32 951 / 3 095 | OK |
| `dim_seller`: nenhum `seller_id` repetido | 0 | 0 | OK |
| `stg_seller_profiles`: um perfil por seller | 0 | 0 | OK |
| `dim_seller`: tier fora de `bronze`/`silver`/`gold`/`unknown` | 0 | 0 | OK |
| `dim_seller`: `handling_days` ≤ 0 | 0 | 0 | OK |

As checagens também foram testadas no sentido contrário: numa cópia do banco, apagamos um seller, duplicamos um item da fato e gravamos um tier `'Gold '`. Seis checagens passaram a mostrar `FALHA` (linhas, duplicados, soma, órfãos de seller, linhas da `dim_seller` e tier fora do padrão).

Sellers por tier depois do tratamento: `bronze` 1 828, `silver` 919, `gold` 308 e `unknown` 40.

### Tarefa 4 — Benchmark

Scripts: [`sql/export_parquet.sql`](sql/export_parquet.sql), [`sql/benchmark_queries.sql`](sql/benchmark_queries.sql), [`src/benchmark.py`](src/benchmark.py), [`sql/parquet_analysis.sql`](sql/parquet_analysis.sql) · Saída: [`evidence/benchmark_output.txt`](evidence/benchmark_output.txt) e [`evidence/benchmark_results.csv`](evidence/benchmark_results.csv) (rodada 1), [`evidence/benchmark_output_rodada2.txt`](evidence/benchmark_output_rodada2.txt) e [`evidence/benchmark_results_rodada2.csv`](evidence/benchmark_results_rodada2.csv) (rodada 2), [`evidence/parquet_analysis_output.txt`](evidence/parquet_analysis_output.txt)

#### Método

- **Mesmos dados nos três formatos.** A `fact_sales` (112 650 linhas) foi exportada, com a coluna `year_month`, para CSV, Parquet num arquivo só e Parquet particionado por `year_month`. O DuckDB comprime o Parquet com snappy, que é o padrão.
- **Coluna de partição: `year_month`, o mês da compra.** As análises de vendas são quase sempre por período, e a query 2 filtra um único mês. São 24 partições: os meses 2016-11 e 2018-10 não têm itens vendidos.
- **Mesmas queries nos três formatos.** As queries leem a fato por uma view `fato`, que o `benchmark.py` recria apontando para cada formato. O texto das queries não muda; as dimensões vêm do banco DuckDB. Em todas, a receita exclui os pedidos `canceled` e `unavailable`.
- **Repetições.** Para cada formato e cada query, há 1 execução de aquecimento (descartada) e 10 execuções medidas. O valor reportado é a **mediana**, que não é puxada por uma execução fora da curva. Mínimo e máximo estão no CSV de resultados.
- **Medição repetida.** O script inteiro foi rodado duas vezes, e as duas rodadas estão guardadas em `evidence/`. No CSV e no Parquet simples, as medianas variaram no máximo 15% entre as rodadas. O particionado variou mais, de 20% a 106%: a Q2 deu 4,9 ms na primeira rodada e 10,1 ms na segunda. Mesmo assim, a ordem dos formatos foi a mesma nas três queries e nas duas rodadas: Parquet, depois particionado, depois CSV. A tabela abaixo mostra a rodada 1.
- **Respostas conferidas.** As três queries deram exatamente o mesmo resultado nos três formatos.
- **Ambiente.** Windows 11, processador Intel com 20 núcleos lógicos, Python 3.14.7, DuckDB 2.0.0.
- **Limitação.** Os arquivos já estavam no cache do sistema operacional depois do aquecimento, então o teste mede principalmente o processamento, não a leitura do disco.

#### Resultados

| Formato | Tamanho (MB) | Q1: receita por mês (ms) | Q2: receita e itens de 2017-11 (ms) | Q3: top 5 categorias (ms) |
|---|---:|---:|---:|---:|
| CSV | 10,30 | 74,2 | 66,9 | 79,6 |
| Parquet | 5,47 | 6,9 | 2,4 | 13,6 |
| Parquet particionado | 5,54 | 18,1 | 4,9 | 17,7 |

Respostas das queries: em 2017-11 a receita foi de R$ 1 003 862,14, com 8 626 itens. As cinco categorias com maior receita foram `health_beauty` (R$ 1 255 695,13), `watches_gifts`, `bed_bath_table`, `sports_leisure` e `computers_accessories`. A receita por mês de todo o período está em `evidence/benchmark_output.txt`, incluindo 2016-11 com receita 0.

#### Análise

1. **O Parquet ocupa 53% do CSV.** O formato guarda os dados por coluna e comprimidos. O ganho não é maior por causa do `order_id`: ele sozinho ocupa 3,30 dos 5,47 MB (60%) do arquivo, porque é um código aleatório de 32 caracteres que quase não comprime (tamanho por coluna em `evidence/parquet_analysis_output.txt`).
2. **O Parquet é de 6 a 28 vezes mais rápido que o CSV.** A cada query, o CSV precisa ser lido inteiro como texto e convertido para números e datas. O Parquet já guarda os tipos e permite ler só as colunas que a query usa: a Q2, por exemplo, lê apenas `price`, `order_status` e `year_month`. O maior ganho é na Q2 (66,9 ms → 2,4 ms), que usa menos colunas.
3. **A partição não compensou neste volume de dados.** O Parquet particionado foi mais lento que o simples nas três queries, inclusive na Q2, que filtra pela coluna de partição. A partição funciona: o plano de execução (`EXPLAIN`, em `evidence/parquet_analysis_output.txt`) mostra `Scanning Files: 1/24`, ou seja, só a pasta de 2017-11 é lida. Mas listar as 24 pastas (e, na Q1 e na Q3, abrir os 24 arquivos) custa mais do que ler um único arquivo de 5,5 MB, que tem um só bloco (row group) de 112 650 linhas. As partições são pequenas demais (no máximo 8 665 linhas; 3 delas têm menos de 2 KB). Particionar compensa quando cada partição tem muito dado (centenas de MB ou mais) e o filtro evita ler a maior parte dele.
4. **O particionado é um pouco maior que o Parquet simples** (5,54 contra 5,47 MB), porque cada um dos 24 arquivos tem o seu próprio cabeçalho e metadados.

### Tarefa 5 — Data warehouse, data lake ou lakehouse?

Para a NorthMart, escolheríamos um Lakehouse. Como num Data Lake, os arquivos CSV e JSON são preservados sem alterações na camada raw; como num Data Warehouse, os dados tratados ficam organizados num modelo dimensional, com verificações de qualidade, e guardados em Parquet, um formato aberto.

Nossas medições justificam a escolha. O Parquet ocupou 5,47 MB, contra 10,30 MB do CSV. A consulta de receita mensal, feita pelo DuckDB diretamente sobre o arquivo, demorou 6,9 ms em Parquet, contra 74,2 ms em CSV: desempenho de Data Warehouse sem copiar os dados para um sistema separado. Um Data Lake sozinho não resolveria o problema dos analistas, que juntam os arquivos de formas diferentes.

O particionamento ficaria para mais tarde: com este volume, o Parquet particionado foi mais lento (18,1 ms), porque abrir 24 arquivos pequenos custa mais do que ler um só.

---

## PA2 — Pipeline ELT orquestrado e testado

Um pipeline diário extrai os pedidos de uma API REST, grava as respostas numa camada raw, transforma com dbt e roda no Airflow. Os testes do dbt ficam entre o staging e os marts: se falharem, a `fact_sales` não é alterada.

```
API (mock_api.py) → extract → data/raw/<data>/ → load → raw_api_orders → dbt staging → dbt test → dbt marts (fact_sales)
```

Diagrama completo, papel de cada tarefa e decisões: [`architecture/pipeline.md`](architecture/pipeline.md).

Esta seção descreve o pipeline como foi entregue na PA2. Na PA3, o cliente passou a ser identificado por um hash: o `stg_api_orders` guarda o `customer_hash` em vez do `customer_id`, a `dim_customer` passou a ser um modelo dbt e os testes passaram de 19 para 30 (ver [PA3, Tarefa 2](#tarefa-2--proteção-no-pipeline)).

### Preparar o ambiente (Ubuntu no WSL)

O Airflow não roda nativamente no Windows, por isso a PA2 roda no Ubuntu do WSL. O repositório continua em `C:` e é acessado por `/mnt/c/...`. Os passos abaixo são feitos uma única vez.

**1. Python 3.12 e pacotes.** O `requirements.txt` exige Python 3.12; o Ubuntu 26.04 só traz o 3.14, então o 3.12 vem pelo `uv`:

```bash
sudo apt update && sudo apt install -y pipx
pipx install uv && pipx ensurepath        # depois, fechar e abrir o terminal
uv python install 3.12
uv venv --python 3.12 ~/venvs/northmart
source ~/venvs/northmart/bin/activate
cd /mnt/c/Desenvolvimento/ED/PA            # ajuste para a pasta do seu repositório
uv pip install -r requirements.txt
```

**2. Arquivos de origem** (não versionados), em `data/source/`:
- os 9 CSV da Olist e o `northmart_seller_profiles.json`, os mesmos da PA1;
- o `northmart_api_feed.parquet`, do virtual.ipb.pt, que é lido pela API.

**3. Banco da PA2.** O enunciado pede um banco novo, construído com o build da PA1 e com a fato esvaziada:

```bash
source pa2_env.sh
python src/run_sql.py sql/load_raw.sql sql/build_model.sql sql/pa2_reset_fact.sql
```

Isso cria o `data/northmart_pa2.duckdb` com as 4 dimensões cheias e a `fact_sales` vazia.

### Uso do dia a dia

Em cada terminal novo do Ubuntu, a partir da raiz do repositório:

```bash
source pa2_env.sh
```

O `pa2_env.sh` ativa o Python 3.12 e define as variáveis:

| Variável | Para quê |
|---|---|
| `NORTHMART_DB` | Caminho do banco da PA2, usado pelos scripts e pelo dbt |
| `AIRFLOW_HOME` | Pasta interna do Airflow, em `~/airflow` |
| `AIRFLOW__CORE__DAGS_FOLDER` | Pasta das DAGs, `airflow/dags/` do repositório |

**Ligar a API**, num terminal só para ela:

```bash
uvicorn mock_api:app --port 8000
```

**Extrair e carregar um dia** (é o que as tarefas `extract` e `load` da DAG fazem):

```bash
python src/extract_orders.py 2018-05-03     # API → data/raw/2018-05-03/page_*.json
python src/load_raw_api.py 2018-05-03       # data/raw/2018-05-03/ → raw_api_orders
```

**Os 14 dias de uma vez:**

```bash
for d in $(seq -w 1 14); do
    python src/extract_orders.py 2018-05-$d && python src/load_raw_api.py 2018-05-$d
done
```

Os dois scripts podem ser repetidos à vontade: a mesma data é substituída, nunca duplicada. Os 14 dias somam 4 471 itens.

### Rodar o pipeline no Airflow

Com a API ligada, num terminal só para o Airflow:

```bash
airflow standalone
```

A interface abre em `http://localhost:8080`. O usuário é `admin`, e a senha é gerada na primeira execução e gravada em `~/airflow/simple_auth_manager_passwords.json.generated`.

Noutro terminal (com `source pa2_env.sh`):

```bash
# Os 14 dias (backfill). A DAG precisa estar despausada para os runs andarem.
airflow backfill create --dag-id northmart_daily --from-date 2018-05-01 --to-date 2018-05-14
airflow dags unpause northmart_daily

# Rodar de novo um dia já processado (prova de idempotência)
python tests/check_idempotency.py antes
airflow tasks clear northmart_daily -s 2018-05-03 -e 2018-05-03 -y
python tests/check_idempotency.py depois

# Duração de cada tarefa (Tarefa 6)
python src/task_durations.py
```

Para recomeçar do zero, basta rodar de novo o passo 3 de "Preparar o ambiente" e apagar o histórico da DAG com `airflow dags delete northmart_daily -y`.

### Tarefa 1 — Extração

Script: [`src/extract_orders.py`](src/extract_orders.py) e carga em [`src/load_raw_api.py`](src/load_raw_api.py).

- **Paginação:** pede a página 1, lê o `total_pages` e pede as demais. Confere se cada resposta veio com a data e a página pedidas.
- **Retry:** 503, outros 5xx, timeout e falha de conexão são temporários, então tenta de novo até 5 vezes, esperando 1, 2, 3 e 4 s. Um 4xx (ex.: data inválida) é erro do pedido e falha na hora.
- **Camada raw sem alterações:** cada resposta é gravada byte a byte em `data/raw/<data>/page_NNN.json`. A gravação passa por uma pasta temporária, então uma falha no meio não deixa a data pela metade.
- **Carga:** `raw_api_orders` recebe uma linha por item, com **todas as colunas como texto**, mais `_run_date`, `_source_file` e `_loaded_at`. A data é apagada e inserida de novo numa transação. Um valor malformado não derruba a carga; quem o acusa são os testes do dbt.

### Contrato entre a carga e o dbt

| Item | Valor |
|---|---|
| Tabela de entrada do dbt | `raw_api_orders`: `order_id`, `order_item_id`, `customer_id`, `product_id`, `seller_id`, `order_status`, `order_purchase_timestamp`, `price`, `freight_value` (todas VARCHAR), `_run_date` (DATE), `_source_file`, `_loaded_at` |
| Dimensões | `dim_date`, `dim_product`, `dim_seller`, como o `build_model.sql` da PA1 as construiu (e a `dim_customer`, que na PA3 passou para o dbt) |
| Dia a processar | variável dbt `run_date`, ex.: `--vars '{run_date: 2018-05-03}'` |
| Banco | `profiles.yml` com `path: "{{ env_var('NORTHMART_DB') }}"` |
| Comandos chamados pela DAG | `dbt run --select staging`, `dbt test --select staging`, `dbt run --select marts` |

### Tarefa 2 — Transformação com dbt

Projeto: [`dbt/`](dbt/) (adaptador dbt-duckdb, banco pelo `NORTHMART_DB`).

- **Fontes** ([`models/sources.yml`](dbt/models/sources.yml)): a `raw_api_orders` e as 4 dimensões da PA1. As dimensões não são recriadas: a API não traz clientes, produtos nem sellers novos.
- **Staging** ([`stg_api_orders`](dbt/models/staging/stg_api_orders.sql), uma view):
  - processa só o lote do dia (`_run_date = run_date`), para que um dia ruim não contamine os testes dos outros;
  - converte os tipos com `try_cast`: um valor inválido vira nulo e o teste acusa, em vez de quebrar;
  - tira espaços dos ids, normaliza o `order_status` e cria a chave `order_item_key = order_id-order_item_id`;
  - **não apaga nem deduplica linhas**, senão o defeito some antes de chegar aos testes.
- **Mart** ([`fact_sales`](dbt/models/marts/fact_sales.sql)):
  - incremental com `delete+insert` e chave única `order_id + order_item_id`. Rodar o mesmo dia de novo apaga e reinsere o lote, sem duplicar;
  - mesmas colunas da fato da PA1, com as surrogate keys buscadas nas dimensões por LEFT JOIN e a `date_key` derivada da data da compra.

Depois do backfill, a `fact_sales` tem 4 059 linhas de 13 dias. Elas são **idênticas** às mesmas linhas da fato da PA1, sem nenhuma chave nula.

### Tarefa 3 — Testes de qualidade

São 19 testes sobre o `stg_api_orders`, em [`models/staging/schema.yml`](dbt/models/staging/schema.yml) e [`tests/`](dbt/tests/):

| Exigido | Testes |
|---|---|
| Unicidade | `unique` em `order_item_key` |
| Not null | `not_null` nos ids, na data da compra, no status, no `price` e no `freight_value` |
| Integridade referencial | `relationships` de `customer_id`, `product_id` e `seller_id` com as dimensões da PA1 |
| Faixa aceita | teste genérico próprio [`accepted_range`](dbt/tests/generic/accepted_range.sql): `price > 0` e `freight_value >= 0` |
| Domínio | `accepted_values` no `order_status` |
| Contrato da API | [`assert_order_date_matches_run_date`](dbt/tests/assert_order_date_matches_run_date.sql): a data da compra é o dia pedido à API |
| **Regra de negócio própria** | [`assert_seller_not_before_joined_on`](dbt/tests/assert_seller_not_before_joined_on.sql): **um seller não pode vender antes da data em que entrou na NorthMart** (`joined_on`, que veio do JSON de perfis na PA1). A regra não é sobre o formato dos dados: um item pode ter todos os campos válidos e ainda assim ser impossível para o negócio |

Saídas: [`evidence/dbt_test_clean.txt`](evidence/dbt_test_clean.txt) (dia limpo, 19 PASS) e [`evidence/dbt_test_corrupted.txt`](evidence/dbt_test_corrupted.txt) (dia corrompido, 3 FAIL).

### Tarefa 4 — Orquestração

DAG: [`airflow/dags/northmart_daily.py`](airflow/dags/northmart_daily.py).

```
extract → load → dbt_staging → dbt_test → dbt_marts
```

- **`extract` e `load`** são tarefas Python que chamam `src/extract_orders.py` e `src/load_raw_api.py` com a data da execução (`{{ ds }}`).
- **As três tarefas do dbt** recebem a mesma data como `run_date`.
- **O `dbt_test` é o portão:** se algum teste falha, a tarefa falha, o `dbt_marts` fica `upstream_failed` e a `fact_sales` não é alterada. Ele não tem nova tentativa, porque os mesmos dados dariam o mesmo resultado.
- **Agendamento:** diário (`@daily`), de 2018-05-01 a 2018-05-14.
- **Um dia de cada vez** (`max_active_runs=1` e `max_active_tasks=1`), porque o DuckDB aceita um escritor por vez.
- **Backfill:** os 14 dias rodaram com `airflow backfill create`. **13 dias terminaram com sucesso e 2018-05-09 falhou no `dbt_test`** ([print da grid](evidence/airflow_grid_backfill.png)).
- **Idempotência:** o dia 2018-05-03 foi rodado de novo pelo Airflow. A fato tinha 4 059 linhas antes e continuou com 4 059 depois, com zero itens duplicados e as mesmas contagens por dia ([`evidence/idempotency.txt`](evidence/idempotency.txt)). Isso vale para as três camadas: o `extract` troca a pasta da data, o `load` apaga e reinsere a data e o `dbt_marts` faz `delete+insert` pela chave do item.

![Grid do Airflow depois do backfill](evidence/airflow_grid_backfill.png)

### Tarefa 5 — Incidente

**O dia corrompido é 2018-05-09.** No backfill, as tarefas `extract`, `load` e `dbt_staging` terminaram com sucesso. O `dbt_test` falhou com 3 testes, e o `dbt_marts` não rodou (`upstream_failed`). A `fact_sales` terminou com 0 linhas desse dia: os marts não foram atualizados.

| Teste que falhou | Linhas | Defeito |
|---|---:|---|
| `accepted_range` do `price` | 15 | preços negativos (ex.: -199,0 e -89,9) |
| `not_null` do `customer_id` | 10 | itens sem cliente |
| `unique` do `order_item_key` | 20 | itens repetidos no mesmo lote (40 linhas para 20 chaves) |

Saídas: [`evidence/airflow_dbt_test_2018-05-09.log`](evidence/airflow_dbt_test_2018-05-09.log) (log da tarefa no Airflow) e [`evidence/dbt_test_corrupted.txt`](evidence/dbt_test_corrupted.txt).

**Os testes pegaram todos os defeitos.** Comparamos item a item os 412 itens do dia 09 com as mesmas linhas da fato da PA1. Só há esses três problemas: os 15 preços e os 10 clientes são as únicas diferenças, e os 20 itens repetidos explicam o resto. Os outros 13 dias não têm nenhuma diferença.

**Como tratar o lote:**
1. Manter o lote em quarentena: os arquivos em `data/raw/2018-05-09/` e as linhas na `raw_api_orders` ficam guardados como prova, e a fato segue com os 13 dias bons.
2. Avisar o responsável pela API, com a saída do `dbt test`: 15 preços negativos, 10 itens sem cliente e 20 itens duplicados.
3. Não carregar só as linhas boas: o dia ficaria incompleto e a receita errada, sem ninguém perceber.
4. Quando a fonte corrigir os dados, rodar só esse dia de novo (`airflow tasks clear ... -s 2018-05-09 -e 2018-05-09`). O pipeline é idempotente, então nada duplica.
5. Se aparecer um tipo de defeito que nenhum teste pegou, criar o teste antes de rodar de novo.

### Tarefa 6 — Tarefa mais lenta

Fonte: [`evidence/task_durations.csv`](evidence/task_durations.csv).

A tarefa mais lenta é o `dbt_staging` (4,06 s em média). Com cerca de 300 itens por dia, quase todo esse tempo é a inicialização do dbt: ler o projeto, compilar os modelos e abrir o banco. As três tarefas do dbt repetem esse custo. A otimização seria trocá-las por um único `dbt build --select stg_api_orders+`. Ele constrói o staging, roda os testes e só constrói a `fact_sales` se os testes passarem. O portão continua a existir, e o dbt inicializa uma vez em vez de três. Medimos 4,3 s por dia, contra 10,7 s das três tarefas.

---

## PA3 — Proteção de dados e exploração de ferramenta

### Parte A — Proteção de dados

Documento completo (inventário, retenção, estratégias e limitações): [`architecture/data_protection.md`](architecture/data_protection.md).

#### Preparar (uma vez)

**1. Chave do hash, fora do repositório.** Ela nunca vai para o git, para o zip nem para o banco:

```bash
mkdir -p ~/.northmart && chmod 700 ~/.northmart
openssl rand -hex 32 > ~/.northmart/hash_key      # gera uma chave aleatória de 64 caracteres
chmod 600 ~/.northmart/hash_key
```

O `pa2_env.sh` lê esse arquivo e exporta `NORTHMART_HASH_KEY`. Sem a chave, o ambiente acusa erro e o dbt não roda.

**2. Trocar a `dim_customer` da PA1 pela protegida.** Só a dimensão, a partir de `dbt/`:

```bash
dbt run --select stg_customers dim_customer --full-refresh --vars '{run_date: 2018-05-03}' --profiles-dir .
```

A numeração das chaves é a mesma da PA1, então a `fact_sales` continua ligada. **Nunca usar `--full-refresh` na `fact_sales`:** ele recria a fato só com o dia pedido.

#### Tarefa 1 — Inventário de dados pessoais

Cada campo de `raw_orders`, `raw_order_items`, `raw_api_orders`, `raw_customers` e `raw_seller_profiles` está classificado como identificador, quase-identificador ou não pessoal. O inventário também registra o tratamento de cada um, a finalidade e o prazo de retenção: [`architecture/data_protection.md`](architecture/data_protection.md).

Os prazos seguem o RGPD e a Lei n.º 58/2019, com a justificativa no documento:

| Dado | Prazo |
|---|---|
| Vendas na camada analítica | 5 anos |
| Respostas brutas da API | 30 dias |
| Contatos dos sellers | Duração do contrato + 5 anos |

#### Tarefa 2 — Proteção no pipeline

- **Identificador do cliente:** um hash com chave, HMAC-SHA256.
  - A função `keyed_hash` é registrada no DuckDB pelo plugin [`dbt/plugins/northmart_udfs.py`](dbt/plugins/northmart_udfs.py), e a chave é lida de `NORTHMART_HASH_KEY`.
  - A chave nunca aparece no SQL, nos modelos nem no banco.
  - O [`stg_customers`](dbt/models/staging/stg_customers.sql) e o [`stg_api_orders`](dbt/models/staging/stg_api_orders.sql) trocam o `customer_id` pelo `customer_hash`.
  - A [`fact_sales`](dbt/models/marts/fact_sales.sql) liga ao cliente pelo hash.
- **Localização do cliente:** generalizada para o estado. A cidade e o CEP saem da dimensão.
  - Todo estado tem pelo menos 46 clientes.
  - 2 499 cidades têm menos de 5 clientes, e nelas a cidade quase identifica a pessoa.
- **Dimensão protegida:** a [`dim_customer`](dbt/models/marts/dim_customer.sql) tem só `customer_key`, `customer_hash`, `customer_unique_hash` e `customer_state`.
  - Ela é incremental e as chaves nunca mudam: só entram clientes novos. Se a dimensão fosse recalculada inteira, apagar um cliente mudaria a numeração dos seguintes.
- **Texto livre:** os comentários e títulos das reviews ficam só na `raw_reviews`; nenhum modelo dbt os lê.
  - O [`tests/check_marts_sem_dados_pessoais.py`](tests/check_marts_sem_dados_pessoais.py) confere pelos nomes das colunas e pelos valores que nenhum mart tem id de cliente, CEP, cidade, email, telefone ou texto livre: [`evidence/marts_sem_dados_pessoais.txt`](evidence/marts_sem_dados_pessoais.txt).
- **Verificação:** [`evidence/pa3_a2_protection.txt`](evidence/pa3_a2_protection.txt).
  - O hash da dimensão confere com o HMAC do `customer_id` em 4 059 de 4 059 vendas.
  - Os 30 testes passam no dia 03, e o dia 09 continua barrado pelos mesmos 3 testes da PA2.
  - Para ver a dimensão protegida (colunas, exemplos, clientes por estado e vendas ligadas): `python src/run_sql.py sql/show_protected_dim.sql`.

**Por que o resultado é pseudonimizado, e não anonimizado.** Pseudonimizar é substituir o identificador por outro valor, de modo que os dados só voltam à pessoa com uma informação adicional guardada à parte (RGPD, art. 4.º, n.º 5). É o nosso caso:
1. **Com a chave, a ligação volta.** Quem tem a chave e um `customer_id` calcula o mesmo hash e acha as compras da pessoa. Por isso a chave fica fora do repositório.
2. **O hash é estável.** O mesmo cliente tem sempre o mesmo hash, e é isso que permite junções e contagens de clientes recorrentes. Mas também permite juntar todas as compras de uma pessoa.
3. **Os quase-identificadores continuam lá.** O estado, junto com o dia da compra e o produto, ainda pode isolar uma pessoa.

Os dados continuam sendo pessoais pelo RGPD (considerando 26) e precisam das mesmas proteções. Anonimizados seriam dados sem nenhuma forma razoável de voltar à pessoa, nem com a chave.

#### Tarefa 3 — Exclusão (direito ao apagamento)

```bash
python src/erase_customer.py <customer_id> --dry-run     # só mostra o que seria apagado
python src/erase_customer.py <customer_id>               # apaga
```

**Estratégia: apagar a pessoa, não as vendas.**
- Os dados pessoais saem de todas as camadas.
- Os pedidos ficam ligados a um **id aleatório novo**, sem nenhuma tabela que o ligue ao antigo, e a uma linha `ANON` da dimensão.
- Assim, a receita e as contagens de vendas não mudam.
- A comparação com apagar as vendas e com o *crypto-shredding* está no [documento](architecture/data_protection.md).

**Passos:**
1. A partir do id recebido, acha **todos** os `customer_id` da mesma pessoa pelo `customer_unique_id`. Na Olist, cada pedido tem um `customer_id` próprio.
2. Executa o [`sql/erase_customer.sql`](sql/erase_customer.sql) numa transação:
   - apaga a pessoa da `raw_customers` e as reviews dela, que têm texto livre;
   - troca o id pelo token na `raw_orders` e na `raw_api_orders`;
   - cria a linha `ANON` na `dim_customer`, passa as vendas para ela e apaga as linhas antigas;
   - registra a exclusão em `erasure_register`, sem guardar o id.
3. Reescreve os JSON de `data/raw/` e os exports de `data/curated/`: os Parquet (o arquivo único e as partições) e o CSV da fato, se existir.

**Execução:** o cliente `852e5ea6e9d74416ddf88bdbdb3189b9` é uma pessoa com 7 `customer_id` ([`evidence/erasure_before_after.txt`](evidence/erasure_before_after.txt)).

| Camada | Antes | Depois |
|---|---:|---:|
| `raw_customers` | 7 | 0 |
| `raw_orders` | 7 | 0 |
| `raw_api_orders` | 4 | 0 |
| `raw_reviews` | 7 | 0 |
| JSON em `data/raw/` (itens) | 4 | 0 |
| `dim_customer` | 7 | 0 |
| `fact_sales` | 4 | 0 |
| `fact_sales.parquet` | 12 | 0 |
| Parquet particionado | 12 | 0 |

**Totais que não mudaram:**
- a `fact_sales` tem 4 059 linhas antes e depois, com a receita de 596 325,78;
- os Parquet têm 112 650 linhas antes e depois;
- a `dim_customer` passou de 99 441 para 99 435 linhas: saíram 7 e entrou a `ANON`.

Depois da exclusão, o pipeline rodou de novo para o dia 03, que tinha itens dela ([`evidence/erasure_pipeline_rerun.txt`](evidence/erasure_pipeline_rerun.txt)):
- os 30 testes passaram;
- as 4 vendas continuam na linha `ANON`;
- o id apagado não voltou.

Na gravação do vídeo, foi apagado um segundo cliente (`790b7e044becdf5408d21b59cdc85b10`, 4 `customer_id`), com o mesmo resultado. Por isso o `erasure_register` tem duas exclusões.

**Limitações** (detalhes no documento):
- os CSV de `data/source/` são a cópia da origem, que o enunciado proíbe editar;
- recarregar a raw a partir deles traria o cliente de volta;
- o banco da PA1 é outra cópia e deve ser apagado;
- as versões antigas dos Parquet continuam no histórico do git;
- a evidência cita o `customer_id` apagado, para a exclusão poder ser conferida.

#### Papéis e políticas de segurança

Cada papel vê só o que precisa. As views estão em [`sql/security_policies.sql`](sql/security_policies.sql):

```bash
python src/run_sql.py sql/security_policies.sql     # cria as views
python tests/check_roles.py                         # verifica os papéis
```

| Papel | Vê | View |
|---|---|---|
| Analista | Vendas sem nada que identifique o cliente ou o pedido (sem chave, hash nem `order_id`) | `v_sales_analyst` |
| Seller | **Só as suas vendas**: filtro por linha com `SET VARIABLE seller_id`; sem identificação, nada | `v_sales_seller` |
| DPO | O registro de exclusões, sem o id de ninguém | `v_dpo_erasures` |
| Engenheiro de dados | Raw e marts; é o único com a chave | tabelas |

Verificação ([`evidence/roles_check.txt`](evidence/roles_check.txt)):
- **Analista:** a view tem as 4 059 vendas e a mesma receita da fato, sem nenhuma coluna de identificação.
- **Sellers:** os dois sellers com mais vendas veem 184 e 122 linhas, exatamente as suas, e nenhuma linha em comum.
- **Sem seller identificado:** a view fica vazia.

O DuckDB não tem usuários nem `GRANT`, então a regra é aplicada pelas views. Num banco servidor, seriam `GRANT` por papel e *row-level security*.

As 8 políticas e a justificativa de cada uma estão em [`architecture/data_protection.md`](architecture/data_protection.md#políticas):
1. mínimo privilégio;
2. o seller vê só as suas vendas;
3. analistas sem identificadores;
4. a chave fora do repositório;
5. retenção;
6. prazo de exclusão;
7. texto livre fora dos marts;
8. controle das cópias.

### Parte B — Exploração de ferramenta

**Ferramenta: Apache Spark 4.3.0** (PySpark, modo local `local[*]`). O diário completo, com o que falhou e como resolvemos, está em [`exploration/log.md`](exploration/log.md).

#### Preparar (uma vez)

O Spark corre numa JVM, então precisa de um Java além do pacote Python:

```bash
sudo apt install openjdk-21-jre-headless     # o Spark 4 aceita Java 17 ou 21
pip install -r requirements.txt              # inclui pyspark==4.3.0
```

#### Tarefa 4 — Exemplo mínimo

```bash
python exploration/spark_example.py
```

[`exploration/spark_example.py`](exploration/spark_example.py) lê o `data/curated/fact_sales.parquet` da PA1 e calcula a receita e os itens por mês. Também mostra o esquema, as partições de leitura e o plano físico ([saída](evidence/spark_example_output.txt)).

O resultado bate com a query 1 do benchmark da PA1. O que o exemplo mostra:
- **Arranque:** a sessão leva cerca de 4–5 s para começar, porque arranca uma JVM.
- **Execução preguiçosa:** as transformações só montam o plano; a leitura acontece na ação (`show`).
- **Plano físico:** agregação parcial em cada partição, troca de dados entre partições (`Exchange`) e agregação final. São as mesmas fases que o Spark usa num cluster.

#### Tarefa 5 — Experimento: Spark ou DuckDB com o volume da NorthMart?

```bash
python exploration/spark_vs_duckdb.py        # cerca de 1 min; grava evidence/spark_vs_duckdb.csv
python exploration/spark_q1_reescrita.py     # a q1 reescrita para o Spark
```

**Pergunta:** a mesma agregação é mais rápida no Spark ou no DuckDB com o nosso volume, e o que muda quando o volume cresce?

**Método:**
- as 3 queries do benchmark da PA1, com o mesmo SQL nos dois motores;
- os mesmos ficheiros Parquet: a fato real (112 650 linhas) e cópias com 10x e 50x as linhas (5,6 milhões);
- Spark com o padrão de 200 partições de *shuffle* e com 8;
- 5 execuções de cada combinação, com a mediana das 4 últimas ("a quente");
- as respostas são iguais nos 3 motores em todos os casos.

**Resultados**, em segundos a quente ([`evidence/spark_vs_duckdb.txt`](evidence/spark_vs_duckdb.txt), [`.csv`](evidence/spark_vs_duckdb.csv)):

| Query | Volume | DuckDB | Spark (200) | Spark (8) | Spark ÷ DuckDB |
|---|---|---:|---:|---:|---:|
| q1 receita por mês | 1x | 0,020 | 0,451 | 0,367 | 18–22x |
| | 10x | 0,040 | 0,562 | 0,531 | 13–14x |
| | 50x | 0,057 | 2,375 | 2,533 | 42–44x |
| q2 um mês | 1x | 0,015 | 0,119 | 0,107 | 7–8x |
| | 10x | 0,016 | 0,087 | 0,088 | 5x |
| | 50x | 0,033 | 0,128 | 0,121 | 4x |
| q3 top 5 categorias | 1x | 0,031 | 0,269 | 0,204 | 7–9x |
| | 10x | 0,038 | 0,246 | 0,197 | 5–7x |
| | 50x | 0,056 | 0,330 | 0,315 | 6x |

Além disso, criar a sessão Spark custa 3,8 s, uma vez por processo.

**Resposta: o DuckDB é 4 a 44 vezes mais rápido em todos os casos.** Por quê:
1. **O Spark paga o custo de um sistema distribuído sem ter o benefício.** Cada query é dividida em tarefas, os dados trocam de partição (`Exchange`) e tudo é coordenado por uma JVM. Com 112 mil linhas, essa coordenação custa mais do que o cálculo. O DuckDB faz tudo num processo, sem trocar dados.
2. **O volume quase não pesa ainda.** De 1x para 50x, o DuckDB passou de 0,02 s para 0,06 s. Na q2 e na q3, a diferença entre os motores **diminuiu** com o volume (de 8x para 4x): o custo fixo do Spark dilui-se. É essa a tendência que, com muito mais dados, inverteria o resultado.
3. **Diminuir as partições de 200 para 8 quase não ajudou**, porque a execução adaptativa (AQE) do Spark já junta as partições pequenas sozinha.
4. **A q1 com 50x foi o pior caso (42x)**, por causa do plano.
   - Num `dim_date LEFT JOIN fato`, o Spark monta a tabela de hash com a fato inteira e envia-a a todas as tarefas; o DuckDB usa as 791 datas.
   - Agregar a fato por dia antes da junção baixou o tempo de 2,37 s para 0,43 s, com a mesma resposta ([saída](evidence/spark_q1_reescrita.txt)).
   - No Spark, a forma de escrever a query pesa mais.

#### Tarefa 6 — Avaliação: a NorthMart deve adotar o Spark?

O Spark serve para processar dados que não cabem, ou não são processados a tempo, numa só máquina. Ele divide o trabalho em tarefas que correm em paralelo num cluster, recupera-se da falha de uma máquina e lê diretamente de um data lake (Parquet, Delta, Iceberg). Também junta *batch*, *streaming* e machine learning numa só API.

Não se deve usar quando os dados cabem numa máquina, que é o caso da NorthMart. A nossa fato tem 112 mil linhas e 5,7 MB em Parquet. Mesmo com 50 vezes mais (5,6 milhões de linhas), o DuckDB respondeu em menos de 0,06 s, enquanto o Spark levou entre 0,1 e 2,5 s, mais 4 s de arranque.

O custo em complexidade é alto:
- uma JVM e um Java para instalar e manter, além do Python;
- configurações de memória e de partições;
- planos que é preciso ler para descobrir problemas como o *broadcast* da fato na q1;
- em produção, um cluster (Databricks, EMR ou Kubernetes) para pagar e operar.

Nada disso tem retorno no volume atual.

**Recomendação: não adotar agora.** O DuckDB com dbt e Airflow cobre a NorthMart com folga e é mais simples de explicar e manter.

Faz sentido reavaliar se:
- a fato passar das centenas de milhões de linhas;
- o pipeline diário deixar de caber na janela da noite numa máquina;
- surgir uma necessidade de *streaming* ou de processar o data lake inteiro.

Como os dados já estão em Parquet, a migração seria gradual: as mesmas queries SQL correram no Spark sem alterações.
