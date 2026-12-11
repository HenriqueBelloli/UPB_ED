"""
spark_q1_reescrita.py

PA3, Tarefa 5 (complemento): por que a q1 é lenta no Spark com 50x?

No LEFT JOIN da q1, o lado preservado é a dim_date (791 linhas). O Spark só
consegue montar a tabela de hash com o lado DIREITO de um left join, ou
seja, com a fato inteira (5,6 milhões de linhas), que é coletada e
transmitida (broadcast) a todas as tarefas. O DuckDB troca os lados e
monta a tabela de hash com as 791 datas.

A reescrita agrega a fato por date_key ANTES da junção: o Spark passa a
juntar 791 datas com no máximo 791 totais por dia. A resposta é a mesma.

Uso (depois de rodar exploration/spark_vs_duckdb.py, que cria os arquivos
em data/staging/):
    python exploration/spark_q1_reescrita.py
"""

import statistics
import time

from pyspark.sql import SparkSession

ORIGINAL = """
    SELECT d.year_month, round(coalesce(sum(f.price), 0), 2) AS receita
    FROM dim_date AS d
    LEFT JOIN fato AS f
           ON f.date_key = d.date_key
          AND f.order_status NOT IN ('canceled', 'unavailable')
    GROUP BY d.year_month
    ORDER BY d.year_month"""

REESCRITA = """
    WITH por_dia AS (                      -- agrega a fato primeiro
        SELECT date_key, sum(price) AS receita
        FROM fato
        WHERE order_status NOT IN ('canceled', 'unavailable')
        GROUP BY date_key
    )
    SELECT d.year_month, round(coalesce(sum(p.receita), 0), 2) AS receita
    FROM dim_date AS d
    LEFT JOIN por_dia AS p ON p.date_key = d.date_key
    GROUP BY d.year_month
    ORDER BY d.year_month"""

spark = (SparkSession.builder.master("local[*]")
         .config("spark.ui.enabled", "false")
         .config("spark.driver.memory", "2g")
         .getOrCreate())
spark.sparkContext.setLogLevel("ERROR")
spark.read.parquet("data/staging/fact_sales_50x.parquet").createOrReplaceTempView("fato")
spark.read.parquet("data/staging/dim_date.parquet").createOrReplaceTempView("dim_date")

respostas = {}
for nome, sql in (("original", ORIGINAL), ("reescrita", REESCRITA)):
    tempos = []
    for _ in range(5):
        inicio = time.perf_counter()
        respostas[nome] = [(r[0], round(r[1], 2)) for r in spark.sql(sql).collect()]
        tempos.append(time.perf_counter() - inicio)
    print(f"q1 {nome:<10} (50x, 5 632 500 linhas): a frio {tempos[0]:.3f} s, "
          f"a quente {statistics.median(tempos[1:]):.3f} s (mediana de 4)")

print("respostas iguais:", respostas["original"] == respostas["reescrita"])
spark.stop()
