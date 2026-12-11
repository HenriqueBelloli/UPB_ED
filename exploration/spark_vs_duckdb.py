"""
spark_vs_duckdb.py

PA3, Tarefa 5: experimento.

Pergunta: a mesma agregação é mais rápida no Spark ou no DuckDB com o
volume da NorthMart, e por quê? A partir de que volume isso mudaria?

Método:
  * as 3 queries do benchmark da PA1 (sql/benchmark_queries.sql), com o
    MESMO texto SQL nos dois motores;
  * os mesmos arquivos Parquet nos dois motores;
  * 3 volumes: a fato real (112 650 linhas) e cópias dela 10x e 50x;
  * 3 motores: DuckDB, Spark com a configuração padrão e Spark com
    spark.sql.shuffle.partitions = 8 (o padrão é 200 partições);
  * 5 execuções de cada query: a 1.ª é "a frio", as outras 4 "a quente"
    (mediana); o tempo de criar a sessão Spark é medido à parte;
  * as respostas dos motores são comparadas, para garantir que medimos a
    mesma coisa.

Saídas: evidence/spark_vs_duckdb.csv (todas as medições) e o resumo no
terminal (gravado em evidence/spark_vs_duckdb.txt).

Uso (a partir da raiz do repositório, com source pa2_env.sh):
    python exploration/spark_vs_duckdb.py | tee evidence/spark_vs_duckdb.txt
"""

import csv
import os
import statistics
import time
from pathlib import Path

import duckdb
from pyspark.sql import SparkSession

DB_PATH = os.environ.get("NORTHMART_DB", "data/northmart_pa2.duckdb")
STAGING = Path("data/staging")          # arquivos intermediários (não versionados)
FATO_REAL = "data/curated/fact_sales.parquet"
REPETICOES = 5
RESULTADOS = "evidence/spark_vs_duckdb.csv"

# As 3 queries da PA1, com o mesmo texto para os dois motores
QUERIES = {
    "q1_receita_por_mes": """
        SELECT d.year_month, round(coalesce(sum(f.price), 0), 2) AS receita
        FROM dim_date AS d
        LEFT JOIN fato AS f
               ON f.date_key = d.date_key
              AND f.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY d.year_month
        ORDER BY d.year_month""",
    "q2_um_mes": """
        SELECT round(sum(price), 2) AS receita, count(*) AS itens
        FROM fato
        WHERE year_month = '2017-11'
          AND order_status NOT IN ('canceled', 'unavailable')""",
    "q3_top5_categorias": """
        SELECT p.category_name_english AS categoria, round(sum(f.price), 2) AS receita
        FROM fato AS f
        JOIN dim_product AS p ON p.product_key = f.product_key
        WHERE f.order_status NOT IN ('canceled', 'unavailable')
        GROUP BY p.category_name_english
        ORDER BY receita DESC
        LIMIT 5""",
}


# ---------------------------------------------------------------------
# 1. Preparar os arquivos: dimensões em Parquet e a fato multiplicada
# ---------------------------------------------------------------------
def preparar():
    STAGING.mkdir(exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)
    for dim in ("dim_date", "dim_product"):
        con.execute(f"COPY {dim} TO '{STAGING / dim}.parquet' (FORMAT parquet)")
    con.close()

    volumes = {"1x": FATO_REAL}
    con = duckdb.connect()
    for vezes in (10, 50):
        destino = STAGING / f"fact_sales_{vezes}x.parquet"
        if not destino.exists():
            # Cada cópia é a fato inteira de novo (range gera 0..vezes-1)
            con.execute(f"""
                COPY (SELECT f.* FROM read_parquet('{FATO_REAL}') AS f, range({vezes}))
                TO '{destino}' (FORMAT parquet)""")
        volumes[f"{vezes}x"] = str(destino)
    con.close()
    return volumes


def medir(executar, sql):
    """Roda a query REPETICOES vezes; devolve os tempos e a resposta."""
    tempos, resposta = [], None
    for _ in range(REPETICOES):
        inicio = time.perf_counter()
        resposta = executar(sql)
        tempos.append(time.perf_counter() - inicio)
    return tempos, resposta


def normalizar(linhas):
    """Respostas comparáveis entre motores (tuplas com floats arredondados)."""
    return [tuple(round(v, 2) if isinstance(v, float) else v for v in linha) for linha in linhas]


volumes = preparar()
medicoes = []   # (volume, linhas, motor, query, execução, segundos)

# ---------------------------------------------------------------------
# 2. Sessão Spark (o tempo de criar a sessão é medido à parte)
# ---------------------------------------------------------------------
inicio = time.perf_counter()
spark = (
    SparkSession.builder
    .master("local[*]")
    .appName("northmart-experimento")
    .config("spark.ui.enabled", "false")
    .config("spark.driver.memory", "2g")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")
arranque_spark = time.perf_counter() - inicio

for volume, caminho in volumes.items():
    # DuckDB: views sobre os mesmos arquivos
    con = duckdb.connect()
    con.execute(f"CREATE VIEW fato AS SELECT * FROM read_parquet('{caminho}')")
    con.execute(f"CREATE VIEW dim_date AS SELECT * FROM read_parquet('{STAGING}/dim_date.parquet')")
    con.execute(f"CREATE VIEW dim_product AS SELECT * FROM read_parquet('{STAGING}/dim_product.parquet')")
    linhas = con.execute("SELECT count(*) FROM fato").fetchone()[0]

    # Spark: as mesmas tabelas, como views temporárias
    spark.read.parquet(caminho).createOrReplaceTempView("fato")
    spark.read.parquet(f"{STAGING}/dim_date.parquet").createOrReplaceTempView("dim_date")
    spark.read.parquet(f"{STAGING}/dim_product.parquet").createOrReplaceTempView("dim_product")

    motores = {
        "duckdb": lambda sql: con.execute(sql).fetchall(),
        "spark_padrao": lambda sql: [tuple(r) for r in spark.sql(sql).collect()],
        "spark_8_particoes": lambda sql: [tuple(r) for r in spark.sql(sql).collect()],
    }

    for nome_query, sql in QUERIES.items():
        respostas = {}
        for motor, executar in motores.items():
            # Partições de shuffle: 200 é o padrão do Spark; 8 é o ajuste
            spark.conf.set("spark.sql.shuffle.partitions", "8" if motor == "spark_8_particoes" else "200")
            tempos, resposta = medir(executar, sql)
            respostas[motor] = normalizar(resposta)
            for i, segundos in enumerate(tempos, start=1):
                medicoes.append((volume, linhas, motor, nome_query, i, round(segundos, 4)))
        iguais = respostas["duckdb"] == respostas["spark_padrao"] == respostas["spark_8_particoes"]
        print(f"[{volume}] {nome_query}: respostas iguais nos 3 motores: {iguais}")
    con.close()

spark.stop()

# ---------------------------------------------------------------------
# 3. Gravar todas as medições e mostrar o resumo
# ---------------------------------------------------------------------
with open(RESULTADOS, "w", newline="", encoding="utf-8") as f:
    escritor = csv.writer(f)
    escritor.writerow(["volume", "linhas", "motor", "query", "execucao", "segundos"])
    escritor.writerows(medicoes)

print(f"\nSessão Spark: {arranque_spark:.2f} s para criar (JVM + contexto), uma vez por processo")
print(f"\n{'volume':<7}{'linhas':>10}  {'query':<20}{'motor':<19}{'a frio (s)':>11}{'a quente (s)':>14}{'vs DuckDB':>11}")
for volume in volumes:
    for nome_query in QUERIES:
        base = None
        for motor in ("duckdb", "spark_padrao", "spark_8_particoes"):
            tempos = [m[5] for m in medicoes if m[0] == volume and m[3] == nome_query and m[2] == motor]
            linhas = next(m[1] for m in medicoes if m[0] == volume)
            quente = statistics.median(tempos[1:])
            base = base or quente
            print(f"{volume:<7}{linhas:>10}  {nome_query:<20}{motor:<19}{tempos[0]:>11.3f}{quente:>14.3f}{quente / base:>10.1f}x")
print(f"\nGravado em {RESULTADOS}")
