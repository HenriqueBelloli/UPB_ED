# Proteção de dados da NorthMart

## Âmbito e decisões

Este documento cobre o inventário da Parte A da PA3, a retenção proposta e as decisões de minimização. A camada analítica deve conservar apenas os dados necessários para analisar vendas, qualidade e operação.

As categorias usadas são:

- **Identificador:** identifica diretamente ou permite ligar um registo a uma pessoa.
- **Quase-identificador:** isoladamente pode não identificar uma pessoa, mas pode fazê-lo quando combinado com outros campos.
- **Não pessoal:** não identifica uma pessoa no contexto da análise.

## Retenção

| Dado | Prazo proposto | Justificação |
|---|---:|---|
| Vendas e dados ligados às vendas | 5 anos depois da compra | Permite analisar tendências e sazonalidade durante vários anos, sem conservar indefinidamente dados pessoais na camada analítica. |
| Respostas brutas da API em `data/raw/` | 30 dias depois da carga verificada | A raw é necessária para reprocessamento e auditoria recente, mas não deve ser arquivo permanente. |
| Contactos dos sellers | Durante o contrato e mais 5 anos | Podem ser necessários para a relação operacional e para obrigações posteriores, mas não entram nos marts. |

Os prazos são uma política proposta para a camada analítica. Um pedido de apagamento prevalece sobre estes prazos e deve ser aplicado imediatamente.

### Base legal dos prazos (Portugal)

Em Portugal aplicam-se o RGPD (Regulamento (UE) 2016/679) e a Lei n.º 58/2019, que o executa na ordem jurídica nacional; a autoridade de controlo é a CNPD.

- **Limitação da conservação** (RGPD, art. 5.º, n.º 1, al. e)): os dados pessoais só podem ser conservados enquanto forem necessários para a finalidade. Sem prazo fixado por lei, o prazo é o necessário para a finalidade (Lei 58/2019, art. 21.º).
- **A obrigação de 10 anos não é da camada analítica.** O dever de conservar a contabilidade e os documentos fiscais durante 10 anos (CIRC, art. 123.º) recai sobre o sistema de faturação, que é o registo legal das vendas. A camada analítica é uma cópia para análise e não substitui esse registo.
- **Porquê 5 anos para as vendas.** A finalidade da camada analítica é comparar vendas, tendências e sazonalidade entre anos. Cinco anos cobrem vários ciclos anuais completos; dados mais antigos já não mudam decisões e só aumentam o risco em caso de fuga. Os dados são conservados pseudonimizados, o que o RGPD indica como garantia adequada para tratamento estatístico (art. 89.º, n.º 1).
- **Porquê 30 dias para a raw.** As respostas da API só servem para reprocessar dias recentes (por exemplo, depois de um incidente como o de 2018-05-09). Depois de a carga estar verificada, guardar o `customer_id` em claro deixa de ter finalidade.
- **Aplicação ("rotação").** Ao fim do prazo, os dados de cada cliente são tratados com o mesmo procedimento do apagamento (`src/erase_customer.py`): a pessoa sai e as vendas ficam anónimas.

Nota: como os dados da Olist são de 2016 a 2018, com a data de hoje todas as vendas já passaram dos 5 anos; numa operação real, seriam anonimizadas.

## Raw orders

| Campo | Classe | Tratamento | Finalidade | Retenção |
|---|---|---|---|---:|
| `order_id` | Identificador indireto | Mantido como chave técnica | Identificar a encomenda e garantir a unicidade dos itens | 5 anos |
| `customer_id` | Identificador | Pseudonimizado nos marts | Ligar a encomenda ao cliente | 30 dias em raw; 5 anos protegido |
| `order_status` | Não pessoal | Mantido | Analisar o estado operacional | 5 anos |
| `order_purchase_timestamp` | Quase-identificador | Generalizado para o dia nos marts (`date_key`) | Analisar vendas por período | 30 dias em raw; 5 anos como dia |
| `order_approved_at` | Quase-identificador | Fica só na raw (não entra nos marts) | — | 30 dias em raw |
| `order_delivered_carrier_date` | Quase-identificador | Fica só na raw | — | 30 dias em raw |
| `order_delivered_customer_date` | Quase-identificador | Fica só na raw | — | 30 dias em raw |
| `order_estimated_delivery_date` | Não pessoal | Fica só na raw | — | 30 dias em raw |

## Raw order items

| Campo | Classe | Tratamento | Finalidade | Retenção |
|---|---|---|---|---:|
| `order_id` | Identificador indireto | Mantido como chave técnica | Ligar o item à encomenda | 5 anos |
| `order_item_id` | Não pessoal | Mantido | Identificar o item dentro da encomenda | 5 anos |
| `product_id` | Não pessoal | Mantido (via `dim_product`) | Analisar vendas por produto e categoria | 5 anos |
| `seller_id` | Identificador indireto do seller | Mantido (via `dim_seller`) | Analisar vendas por seller | 5 anos |
| `shipping_limit_date` | Não pessoal | Fica só na raw | — | 30 dias em raw |
| `price` | Não pessoal | Mantido | Calcular receita | 5 anos |
| `freight_value` | Não pessoal | Mantido | Calcular o valor do frete | 5 anos |

## Raw API orders

| Campo | Classe | Tratamento | Finalidade | Retenção |
|---|---|---|---|---:|
| `order_id` | Identificador indireto | Mantido como chave técnica | Identificar a encomenda | 30 dias em raw; 5 anos no mart |
| `order_item_id` | Não pessoal | Mantido | Identificar o item dentro da encomenda | 5 anos |
| `customer_id` | Identificador | Pseudonimizado nos modelos dbt | Ligar o item ao cliente | 30 dias em raw; 5 anos protegido |
| `product_id` | Não pessoal | Mantido | Ligar o item ao produto | 5 anos |
| `seller_id` | Identificador indireto do seller | Mantido como chave técnica | Ligar o item ao seller | 5 anos |
| `order_status` | Não pessoal | Mantido | Analisar o estado da encomenda | 5 anos |
| `order_purchase_timestamp` | Quase-identificador | Generalizado para o dia nos marts (`date_key`) | Analisar vendas por período | 30 dias em raw; 5 anos como dia |
| `price` | Não pessoal | Mantido | Calcular receita | 5 anos |
| `freight_value` | Não pessoal | Mantido | Calcular o valor do frete | 5 anos |
| `_run_date` | Não pessoal | Mantido temporariamente | Identificar o lote processado | 30 dias em raw |
| `_source_file` | Não pessoal | Mantido temporariamente | Auditoria da origem | 30 dias em raw |
| `_loaded_at` | Não pessoal | Mantido temporariamente | Auditoria da carga | 30 dias em raw |

## Raw customers

| Campo | Classe | Tratamento | Finalidade | Retenção |
|---|---|---|---|---:|
| `customer_id` | Identificador | Pseudonimizado nos marts | Ligar o cliente à encomenda | 30 dias em raw; 5 anos protegido |
| `customer_unique_id` | Identificador | Pseudonimizado nos marts | Contar pessoas e compras recorrentes | 30 dias em raw; 5 anos protegido |
| `customer_zip_code_prefix` | Quase-identificador | Removido dos marts | Localização detalhada | 30 dias em raw |
| `customer_city` | Quase-identificador | Removida dos marts | Localização detalhada | 30 dias em raw |
| `customer_state` | Quase-identificador | Generalizado e mantido | Análise geográfica por estado | 5 anos |

Os estados têm pelo menos 46 clientes, por isso o estado generalizado oferece maior proteção do que cidade ou código postal. As cidades e os códigos postais não entram na dimensão protegida.

## Raw seller profiles

| Campo | Classe | Tratamento | Finalidade | Retenção |
|---|---|---|---|---:|
| `seller_id` | Identificador indireto | Mantido como chave técnica | Ligar o seller aos itens vendidos | 5 anos |
| `updated_at` | Quase-identificador | Usado para escolher a versão mais recente | Deduplicar perfis | 30 dias em raw |
| `profile.tier` | Não pessoal | Mantido | Analisar o segmento do seller | 5 anos |
| `profile.joined_on` | Quase-identificador | Mantido para validação de negócio | Confirmar que não há vendas antes da entrada | 5 anos |
| `contact.email` | Identificador direto | Fora dos marts | Contacto operacional | Durante o contrato + 5 anos |
| `contact.phone` | Identificador direto | Fora dos marts | Contacto operacional | Durante o contrato + 5 anos |
| `shipping.carriers` | Não pessoal | Fica só na raw (não entra na `dim_seller`) | — | 30 dias em raw |
| `shipping.handling_days` | Não pessoal | Mantido | Analisar o tempo de preparação | 5 anos |

## Dados que ficam fora dos marts

- `customer_id` e `customer_unique_id` em claro;
- cidade e código postal do cliente;
- email e telefone dos sellers;
- comentários e títulos livres das reviews;
- qualquer campo pessoal que não seja necessário para uma métrica ou regra de negócio.

## Estratégias de proteção

- O cliente é pseudonimizado com hash com chave, calculado no dbt através de uma função Python que lê `NORTHMART_HASH_KEY` do ambiente.
- A chave fica fora do repositório, do zip e da base de dados.
- A localização é generalizada para `state`, e a data da compra para o dia.
- A exclusão usa um novo identificador aleatório para manter as vendas sem manter a ligação à pessoa apagada.

O hash com chave é pseudonimização, não anonimização completa: quem possuir a chave consegue voltar a calcular o mesmo pseudónimo. Por isso, o resultado continua a ser tratado como dado pessoal.

## Papéis e políticas de segurança

### Quem vê o quê

| Papel | Acesso | Onde |
|---|---|---|
| Analista | Vendas com data, produto, seller (estado e tier) e estado do cliente. Sem `order_id`, sem chave nem hash do cliente | `v_sales_analyst` |
| Seller | Só as próprias vendas (pedidos, produtos, valores), sem dados do cliente | `v_sales_seller` |
| DPO (encarregado da proteção de dados) | Registo de apagamentos: quando e quantos pedidos, sem o id de ninguém | `v_dpo_erasures` |
| Engenheiro de dados | Raw e marts, para manter o pipeline; é o único com a chave do hash | tabelas |

As views estão em [`sql/security_policies.sql`](../sql/security_policies.sql) e a verificação em [`tests/check_roles.py`](../tests/check_roles.py) ([saída](../evidence/roles_check.txt)).

O DuckDB não tem utilizadores nem `GRANT`, por ser um banco embutido num ficheiro. Por isso, a regra é aplicada pela aplicação de cada papel, que só consulta a sua view. Num banco servidor (Postgres, Snowflake), as mesmas regras seriam `GRANT` por papel e *row-level security*.

### Políticas

| # | Política | Justificação |
|---|---|---|
| 1 | **Mínimo privilégio:** cada papel acede só à sua view; acesso às tabelas raw só para engenharia de dados | Proteção de dados desde a conceção e por defeito (RGPD, art. 25.º). Quem não precisa de um dado não o deve ver, e menos acessos significam menos risco numa fuga |
| 2 | **Seller vê só as suas vendas:** filtro por linha com a variável da sessão (`SET VARIABLE seller_id`). Sem seller identificado, a view fica vazia | Os sellers são concorrentes entre si: preços, volumes e clientes de um são segredo comercial para os outros. Falhar fechado (sem identificação, nada) é mais seguro do que falhar aberto |
| 3 | **Analistas sem identificadores:** nem o `customer_key`, nem o hash, nem o `order_id` | Minimização (RGPD, art. 5.º, n.º 1, al. c)): os relatórios de vendas não precisam de saber quem comprou. O `order_id` sai porque liga a venda ao pedido na raw, e o pedido ao cliente |
| 4 | **Chave do hash fora do repositório**, em `~/.northmart/hash_key` com permissão só do dono (600), lida por variável de ambiente; sem ela o pipeline não corre. Se a chave vazar, gera-se uma nova e os hashes são recalculados | Com a chave, o pseudónimo volta à pessoa. Separar a chave dos dados é a condição da pseudonimização (RGPD, art. 4.º, n.º 5) |
| 5 | **Retenção:** vendas 5 anos, raw 30 dias, contactos dos sellers contrato + 5 anos; no fim do prazo, aplica-se o procedimento de apagamento | Limitação da conservação (RGPD, art. 5.º, n.º 1, al. e); Lei 58/2019, art. 21.º); ver a secção "Base legal dos prazos" |
| 6 | **Apagamento:** pedido respondido no prazo de um mês, executado com `src/erase_customer.py` em todas as camadas e registado em `erasure_register` | Direito ao apagamento (RGPD, art. 17.º) e prazo de resposta (art. 12.º, n.º 3). O registo permite ao DPO provar que o pedido foi cumprido sem guardar quem era a pessoa |
| 7 | **Texto livre e contactos fora dos marts:** comentários das reviews e email/telefone dos sellers ficam só na raw; `tests/check_marts_sem_dados_pessoais.py` confere | O texto livre pode conter nomes, moradas ou telefones que nenhum teste prevê; não é preciso para nenhuma métrica |
| 8 | **Cópias controladas:** o banco da PA1 e os exports antigos são apagados quando deixam de ser precisos; os ficheiros de dados e a chave nunca entram no git | Cada cópia é mais um sítio onde um apagamento tem de chegar e onde uma fuga pode acontecer |

## Implementação A2 em dbt

O perfil DuckDB carrega `dbt/plugins/northmart_udfs.py` como plugin local. O plugin
regista a função SQL `keyed_hash`, que calcula HMAC-SHA256 com a chave existente em
`NORTHMART_HASH_KEY`. Se a variável não existir ou estiver vazia, o dbt falha
antes de executar os modelos.

O fluxo protegido é:

1. `stg_customers` lê `raw_customers`, calcula `customer_hash` e
   `customer_unique_hash`, mantém apenas o estado e atribui a chave técnica
   `customer_key` de forma determinística.
2. `dim_customer` publica apenas `customer_key`, os dois hashes e
   `customer_state`; não publica `customer_id`, `customer_unique_id`, cidade ou
   código postal. É incremental e as chaves nunca mudam: a primeira carga
   (ou `--full-refresh`) usa a mesma numeração da PA1; depois, só entram
   clientes novos, com chaves a seguir à maior existente. Se a dimensão fosse
   recalculada inteira, apagar um cliente da raw mudaria a numeração de todos
   os seguintes e a `fact_sales` apontaria para o cliente errado.
3. `stg_api_orders` transforma `customer_id` em `customer_hash` e não expõe o
   identificador original à camada analítica.
4. `fact_sales` liga ao cliente através de `customer_hash` e usa `customer_key`
   como chave substituta.

Assim, a chave não é guardada no repositório, no DuckDB ou nos marts. O resultado
é pseudonimizado: a mesma entrada produz o mesmo hash para permitir joins, mas
alguém que obtenha a chave ainda pode recalculá-lo. A generalização da localização
para o estado reduz a precisão sem impedir análises geográficas agregadas.

## Implementação A3 — direito ao apagamento

O script `src/erase_customer.py` recebe um `customer_id`, localiza o respetivo
`customer_unique_id` e inclui todos os `customer_id` associados à mesma pessoa.
Antes de alterar dados, calcula contagens em `raw_customers`, `raw_orders`,
`raw_api_orders`, `raw_reviews`, `dim_customer`, `fact_sales`, nos JSON da raw e
nos dois formatos Parquet.

Durante uma transação DuckDB:

- elimina o cliente de `raw_customers`;
- elimina as reviews dos pedidos relacionados;
- substitui o `customer_id` em `raw_orders` e `raw_api_orders` por um token aleatório (`erased_<uuid>`);
- remove a linha antiga de `dim_customer`;
- cria uma linha `ANON` com novo hash e nova surrogate key;
- aponta as vendas existentes para essa nova surrogate key, preservando linhas e receita;
- regista a execução sem guardar uma tabela de correspondência.

Depois da transação, o script troca o `customer_id` pelo mesmo token nos JSON da API e
reescreve os Parquet, trocando a surrogate key antiga pela chave anónima.
O modo `--dry-run` mostra o impacto sem modificar dados. A evidência da execução
deve ser guardada com:

```bash
python src/erase_customer.py CUSTOMER_ID > evidence/erasure_before_after.txt
```

Correr no Ubuntu (WSL), com `source pa2_env.sh`. No PowerShell, o `>` grava em
UTF-16 e o ficheiro deixa de ser legível no GitHub.

As operações relacionais estão em `sql/erase_customer.sql`; o script prepara os
parâmetros em tabelas temporárias, executa esse SQL numa transação e depois
reescreve os ficheiros.

### Porquê esta estratégia

| Opção | O que acontece | Decisão |
|---|---|---|
| Apagar o cliente e as vendas dele | A pessoa sai, mas a receita, as quantidades e os totais históricos mudam; os relatórios já publicados deixam de bater | Rejeitada |
| Apagar só os dados pessoais e trocar o id por um **novo id aleatório** (token), sem guardar a ligação | A pessoa sai de todas as camadas; as vendas ficam ligadas a um cliente `ANON`, por isso receita e contagens não mudam | **Escolhida** |
| Cifrar os dados de cada cliente com uma chave própria e, no apagamento, destruir a chave (*crypto-shredding*) | Também torna os dados ilegíveis, mas exige gerir uma chave por cliente e cifrar cada campo | Não compensa na escala da NorthMart |

O token é gerado ao acaso (UUID) e não existe nenhuma tabela que o ligue ao id
antigo. Sem essa ligação, as vendas que ficam já não se referem a uma pessoa
identificável; deixam de ser dados pessoais e podem continuar na análise.

### Limitações

- **`data/source/`**: os CSV da Olist são a cópia do sistema de origem e o
  enunciado proíbe editá-los. Neste cenário, o apagamento na origem é feito pelo
  sistema operacional da NorthMart.
- **Recarga a partir da origem**: se a raw for recarregada de `data/source/`, o
  cliente volta a aparecer, porque o registo de apagamentos guarda só o hash do
  token, não o da pessoa. Para o impedir, seria preciso guardar o hash com chave
  da pessoa numa lista de supressão e filtrá-lo no staging.
- **Outras cópias**: o banco da PA1 (`data/northmart.duckdb`) é outra cópia com o
  cliente em claro e sem a proteção da PA3. Como pode ser reconstruído a partir
  da origem, a política é apagá-lo depois da PA1, em vez de manter duas cópias.
- **Histórico do git**: as versões antigas dos Parquet continuam no histórico do
  repositório. Removê-las exige reescrever o histórico.
- **Cópias de trabalho**: o CSV da fato (`data/curated/fact_sales.csv`, base do
  benchmark da PA1) é reescrito pelo script; os Parquet multiplicados do
  experimento da Parte B (`data/staging/`) são apagados e gerados de novo a partir
  do Parquet já corrigido.
- **Evidência da entrega**: o README e `evidence/erasure_before_after.txt` citam o
  `customer_id` apagado, para que a exclusão possa ser conferida. Numa operação
  real, o relatório guardaria só o `erasure_id` do registo.
