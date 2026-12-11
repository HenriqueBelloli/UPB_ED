"""
spark_example.py

PA3, Tarefa 4: exemplo mínimo do Apache Spark (PySpark, modo local) com
dados da NorthMart.

Lê o export da fato da PA1 (data/curated/fact_sales.parquet) e calcula a
receita e os itens por mês, a mesma pergunta da query 1 do benchmark da
PA1. Mostra também como o Spark divide o arquivo em partições e o plano
físico da consulta.

Pré-requisitos: Java 17 ou 21 e o pyspark (está no requirements.txt).
Uso (a partir da raiz do repositório):
    python exploration/spark_example.py
"""

import time

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

FATO = "data/curated/fact_sales.parquet"

# 1. Sessão Spark local: um único processo (a JVM), usando todos os núcleos
#    da máquina como se fossem os "executores" de um cluster.
inicio = time.perf_counter()
spark = (
    SparkSession.builder
    .master("local[*]")
    .appName("northmart-exemplo")
    .config("spark.ui.enabled", "false")   # sem a interface web
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")    # só mostra erros, não o log todo
print(f"Spark {spark.version}: sessão criada em {time.perf_counter() - inicio:.1f} s "
      f"({spark.sparkContext.defaultParallelism} núcleos)")

# 2. Ler o Parquet. Nada é lido ainda: o Spark é "preguiçoso" e só
#    executa quando uma ação (count, show, collect) pede o resultado.
fato = spark.read.parquet(FATO)
fato.printSchema()
print(f"linhas: {fato.count()}  |  partições de leitura: {fato.rdd.getNumPartitions()}")

# 3. Receita e itens por mês, sem os pedidos cancelados ou indisponíveis
receita = (
    fato
    .where(~F.col("order_status").isin("canceled", "unavailable"))
    .groupBy("year_month")
    .agg(
        F.round(F.sum("price"), 2).alias("receita"),
        F.count("*").alias("itens"),
    )
    .orderBy("year_month")
)
receita.show(30, truncate=False)

# 4. O plano físico: leitura do Parquet, agregação parcial em cada
#    partição, troca de dados entre partições (Exchange) e agregação final
print("Plano físico da consulta:")
receita.explain()

spark.stop()
