# Diário da exploração — Apache Spark (PySpark, modo local)

Ferramenta escolhida: **Apache Spark 4.3.0**, pela API Python (PySpark), a correr em modo local (`local[*]`) no WSL Ubuntu, na mesma máquina e com os mesmos ficheiros Parquet das PAs anteriores.

Máquina: 20 núcleos, 7 GB de RAM disponíveis no WSL.

## 1. Instalação

| Passo | O que aconteceu | Solução |
|---|---|---|
| `pip install pyspark` no venv do projeto | Instalou o `pyspark 4.3.0` e o `py4j` (a ponte Python ↔ Java) em 12 s | — |
| Primeiro `import` e sessão | **Falhou: `java: command not found`.** O Spark é escrito em Scala e corre numa JVM; o pacote Python só controla essa JVM | Instalar um Java. O Spark 4 exige Java 17 ou 21 |
| `sudo apt install openjdk-21-jre-headless` | Precisa da senha de administrador, por isso não dá para automatizar dentro de um script | Instalado à mão num terminal. Basta o JRE *headless* (sem interface gráfica) |
| Primeira execução | Funcionou, mas com muito ruído no terminal: avisos do log4j, `NativeCodeLoader` (biblioteca nativa do Hadoop ausente) e barras de progresso `[Stage 330:> ...]` | `spark.sparkContext.setLogLevel("ERROR")` e `spark.ui.enabled=false`. O aviso do Hadoop é inofensivo no modo local |
| Aviso do pandas | `PySpark does not yet fully support pandas >= 3.0.0` | Não usamos a conversão para pandas (`toPandas`), por isso não afeta. Fica anotado: o projeto usa pandas 3.1 por causa do Airflow |

**Custo de instalação:** um pacote Python, mais um runtime Java de cerca de 200 MB que o resto do projeto não usa.

## 2. Exemplo mínimo (`spark_example.py`)

Lê o `data/curated/fact_sales.parquet` (112 650 linhas) e calcula a receita e os itens por mês ([saída](../evidence/spark_example_output.txt)).

O que aprendemos:
- **Criar a sessão leva cerca de 4–5 s**, porque arranca uma JVM. O DuckDB abre em milissegundos.
- **O Spark é preguiçoso.** `spark.read.parquet(...)` e as transformações (`where`, `groupBy`) não leem nada; só as ações (`count`, `show`, `collect`) executam o plano.
- **Partições:** o ficheiro de 112 650 linhas foi lido em 2 partições. Cada partição é uma tarefa, que corre num núcleo.
- **O plano físico** mostra as fases que o Spark usaria num cluster: leitura só das 3 colunas usadas, filtro empurrado para o leitor do Parquet (`PushedFilters`), agregação parcial em cada partição, **troca de dados entre partições** (`Exchange hashpartitioning(..., 200)`), agregação final e ordenação, com outra troca.
- O resultado bateu com a query 1 do benchmark da PA1.

## 3. Experimento (`spark_vs_duckdb.py`)

**Pergunta:** a mesma agregação é mais rápida no Spark ou no DuckDB com o volume da NorthMart, e a partir de que volume isso mudaria?

**Método:**
- as 3 queries do benchmark da PA1, com o mesmo texto SQL nos dois motores;
- os mesmos ficheiros Parquet: a fato real (1x) e cópias dela com 10x e 50x as linhas (até 5,6 milhões);
- três motores: DuckDB, Spark com o padrão de 200 partições de *shuffle* e Spark com 8;
- 5 execuções por combinação: a 1.ª conta como "a frio", a mediana das outras 4 como "a quente";
- o tempo de criar a sessão Spark medido à parte;
- as respostas comparadas: iguais nos 3 motores em todos os 9 casos.

Resultados completos em [`evidence/spark_vs_duckdb.txt`](../evidence/spark_vs_duckdb.txt) e [`.csv`](../evidence/spark_vs_duckdb.csv).

### Surpresas e problemas

1. **Mudar as partições de 200 para 8 quase não mudou nada.** Esperávamos que as 200 tarefas vazias pesassem. O plano mostra `AQEShuffleRead coalesced`: a execução adaptativa (AQE, ligada por padrão desde o Spark 3.2) já junta as partições pequenas depois de medir os dados. A diferença só apareceu na primeira query a frio (2,16 s contra 0,33 s), que é sobretudo o aquecimento da JVM.
2. **A q1 piorou muito com 50x** (2,4 s, 42 vezes o DuckDB), enquanto a q2 e a q3 ficaram entre 4 e 6 vezes. Investigámos o plano (`spark_q1_reescrita.py`):
   - a q1 é um `dim_date LEFT JOIN fato`. Num *left join*, o Spark só pode montar a tabela de hash com o lado direito, ou seja, com a **fato inteira** (5,6 milhões de linhas), que é recolhida e transmitida (*broadcast*) para todas as tarefas;
   - o DuckDB inverte os lados e monta a tabela de hash com as 791 datas;
   - **reescrita:** agregar a fato por dia antes da junção. O tempo caiu de 2,37 s para 0,43 s, com a mesma resposta ([saída](../evidence/spark_q1_reescrita.txt)).
   - Lição: no Spark, a forma como se escreve a query importa mais do que no DuckDB, porque o otimizador não faz tudo sozinho e uma escolha errada move dados entre máquinas.
3. **O DuckDB quase não sente o volume:** de 1x para 50x, a q1 passou de 0,020 s para 0,057 s. Os 18 MB do Parquet de 50x cabem com folga na memória de um processo.

## 4. O que ficou por fazer

- Não testámos um cluster de verdade (várias máquinas). No modo local, o Spark só tem o custo da distribuição, sem o benefício.
- Não chegámos ao volume em que uma máquina deixa de chegar. O DuckDB também processa dados maiores do que a memória, gravando em disco, por isso o limite real é o disco e o tempo de uma só máquina, não os 7 GB de RAM.
