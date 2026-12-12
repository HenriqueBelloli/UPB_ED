"""
erase_customer.py

PA3, Tarefa 3: apaga um cliente (direito ao apagamento) em todas as
camadas: tabelas raw, marts, JSON de data/raw/ e exports de data/curated/.

Estratégia: apagar a pessoa sem apagar as vendas. Os dados pessoais saem;
os pedidos ficam ligados a um token aleatório novo e a uma linha ANON da
dim_customer. Não fica guardada nenhuma ligação entre o token e o id antigo.

Passos:
  1. acha a pessoa: todos os customer_id dela, os pedidos e as linhas na
     dim_customer (tabelas temporárias erase_ids, erase_orders, erase_old);
  2. conta as linhas dela em cada camada ("antes");
  3. com --dry-run, para aqui: só mostra o que seria apagado;
  4. cria o token novo e executa o sql/erase_customer.sql (raw e marts,
     numa transação);
  5. reescreve os JSON e os exports (Parquet e, se existir, o CSV);
  6. conta de novo ("depois") e mostra os totais, que não podem mudar.

Uso (a partir da raiz do repositório, com source pa2_env.sh):
    python src/erase_customer.py <customer_id> --dry-run
    python src/erase_customer.py <customer_id>
"""

import hashlib
import hmac
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import duckdb

REPO = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("NORTHMART_DB", str(REPO / "data" / "northmart_pa2.duckdb"))
RAW_DIR = REPO / "data" / "raw"
PARQUET = REPO / "data" / "curated" / "fact_sales.parquet"
PARTICIONADO = REPO / "data" / "curated" / "fact_sales_partitioned"
# O CSV da fato (export da PA1, base do benchmark; não versionado)
CSV = REPO / "data" / "curated" / "fact_sales.csv"

# Leitura do Parquet: o arquivo único e as partições (year_month vem do
# nome da pasta, por isso hive_partitioning)
LER_PARQUET = f"read_parquet('{PARQUET}')"
LER_PARTICIONADO = f"read_parquet('{PARTICIONADO}/*/*.parquet', hive_partitioning = true)"


def contar_json(ids):
    """Quantos itens dos JSON de data/raw/ são da pessoa."""
    total = 0
    for arquivo in RAW_DIR.glob("*/page_*.json"):
        itens = json.loads(arquivo.read_text(encoding="utf-8"))["items"]
        total += sum(1 for item in itens if (item.get("customer_id") or "").strip() in ids)
    return total


def reescrever_json(ids, token):
    """Troca o customer_id da pessoa pelo token nos JSON de data/raw/."""
    for arquivo in RAW_DIR.glob("*/page_*.json"):
        resposta = json.loads(arquivo.read_text(encoding="utf-8"))
        mudou = False
        for item in resposta["items"]:
            if (item.get("customer_id") or "").strip() in ids:
                item["customer_id"] = token
                mudou = True
        if mudou:
            arquivo.write_text(json.dumps(resposta, ensure_ascii=False), encoding="utf-8")


def contagens(con, ids):
    """Linhas ligadas à pessoa em cada camada."""
    consultas = {
        "raw_customers": "SELECT count(*) FROM raw_customers WHERE customer_id IN (SELECT customer_id FROM erase_ids)",
        "raw_orders": "SELECT count(*) FROM raw_orders WHERE customer_id IN (SELECT customer_id FROM erase_ids)",
        "raw_api_orders": "SELECT count(*) FROM raw_api_orders WHERE trim(customer_id) IN (SELECT customer_id FROM erase_ids)",
        "raw_reviews": "SELECT count(*) FROM raw_reviews WHERE order_id IN (SELECT order_id FROM erase_orders)",
        "dim_customer": "SELECT count(*) FROM dim_customer WHERE customer_hash IN (SELECT customer_hash FROM erase_old)",
        "fact_sales": "SELECT count(*) FROM fact_sales WHERE customer_key IN (SELECT customer_key FROM erase_old)",
        "curated_parquet": f"SELECT count(*) FROM {LER_PARQUET} WHERE customer_key IN (SELECT customer_key FROM erase_old)",
        "curated_parquet_partitioned": f"SELECT count(*) FROM {LER_PARTICIONADO} WHERE customer_key IN (SELECT customer_key FROM erase_old)",
    }
    if CSV.exists():
        consultas["curated_csv"] = f"SELECT count(*) FROM read_csv('{CSV}') WHERE customer_key IN (SELECT customer_key FROM erase_old)"
    resultado = {nome: con.execute(sql).fetchone()[0] for nome, sql in consultas.items()}
    resultado["raw_json_items"] = contar_json(ids)
    return resultado


def totais(con):
    """Totais que NÃO podem mudar: a exclusão apaga a pessoa, não as vendas."""
    fato = con.execute("SELECT count(*), round(sum(total_value), 2) FROM fact_sales").fetchone()
    parquet = con.execute(f"SELECT count(*), round(sum(total_value), 2) FROM {LER_PARQUET}").fetchone()
    particionado = con.execute(f"SELECT count(*), round(sum(total_value), 2) FROM {LER_PARTICIONADO}").fetchone()
    return {
        "fact_sales_linhas": fato[0],
        "fact_sales_receita": fato[1],
        "dim_customer_linhas": con.execute("SELECT count(*) FROM dim_customer").fetchone()[0],
        "parquet_linhas": parquet[0],
        "parquet_receita": parquet[1],
        "parquet_particionado_linhas": particionado[0],
        "parquet_particionado_receita": particionado[1],
    }


def reescrever_exports(con):
    """Grava os exports de data/curated/ de novo com a chave ANON no lugar das chaves da pessoa.

    O REPLACE troca só a coluna customer_key e mantém a ordem das colunas.
    O DuckDB não grava por cima do arquivo que está lendo, então grava ao
    lado (.tmp) e depois troca.
    """
    nova_chave = """
        CASE WHEN customer_key IN (SELECT customer_key FROM erase_old)
             THEN (SELECT customer_key FROM erase_new)
             ELSE customer_key END AS customer_key"""

    temporario = PARQUET.with_name("fact_sales.parquet.tmp")
    con.execute(f"COPY (SELECT * REPLACE ({nova_chave}) FROM {LER_PARQUET}) "
                f"TO '{temporario}' (FORMAT parquet)")
    temporario.replace(PARQUET)

    # As partições: mesmo PARTITION_BY do export da PA1
    temporario = PARTICIONADO.with_name("fact_sales_partitioned.tmp")
    con.execute(f"COPY (SELECT * REPLACE ({nova_chave}) FROM {LER_PARTICIONADO}) "
                f"TO '{temporario}' (FORMAT parquet, PARTITION_BY (year_month))")
    shutil.rmtree(PARTICIONADO)
    temporario.replace(PARTICIONADO)

    # O CSV é a mesma fato em texto: gravado de novo a partir do Parquet já corrigido
    if CSV.exists():
        con.execute(f"COPY (SELECT * FROM {LER_PARQUET}) TO '{CSV}' (FORMAT csv, HEADER)")


# ---------------------------------------------------------------------
# Programa
# ---------------------------------------------------------------------
if len(sys.argv) < 2:
    sys.exit("Uso: python src/erase_customer.py <customer_id> [--dry-run]")
customer_id = sys.argv[1]
dry_run = "--dry-run" in sys.argv

chave = os.environ.get("NORTHMART_HASH_KEY", "").strip().encode("utf-8")
if not chave:
    sys.exit("ERRO: falta a chave NORTHMART_HASH_KEY (rode: source pa2_env.sh)")

con = duckdb.connect(DB_PATH)

# A mesma função de hash do dbt (dbt/plugins/northmart_udfs.py), para o
# SQL achar a pessoa na dim_customer pelo hash do customer_id
def keyed_hash(texto):
    return hmac.new(chave, texto.encode("utf-8"), hashlib.sha256).hexdigest()


con.create_function("keyed_hash", keyed_hash, [duckdb.sqltypes.VARCHAR], duckdb.sqltypes.VARCHAR)

# 1. A pessoa. Na Olist cada pedido tem um customer_id próprio: a pessoa é
#    o customer_unique_id, e apagamos TODOS os customer_id dela.
con.execute("""
    CREATE TEMP TABLE erase_ids AS
    SELECT customer_id FROM raw_customers
    WHERE customer_unique_id = (SELECT customer_unique_id FROM raw_customers WHERE customer_id = ?)
""", [customer_id])
ids = {i for (i,) in con.execute("SELECT customer_id FROM erase_ids").fetchall()}
if not ids:
    con.close()
    sys.exit(f"ERRO: customer_id não encontrado (ou já apagado): {customer_id}")

con.execute("""
    CREATE TEMP TABLE erase_orders AS
    SELECT order_id FROM raw_orders WHERE customer_id IN (SELECT customer_id FROM erase_ids)
""")
con.execute("""
    CREATE TEMP TABLE erase_old AS
    SELECT customer_hash, customer_key FROM dim_customer
    WHERE customer_hash IN (SELECT keyed_hash(customer_id) FROM erase_ids)
""")

# 2. Contagens antes
antes = contagens(con, ids)

# 3. --dry-run: só mostra
if dry_run:
    print(json.dumps({"dry_run": True, "before": antes, "customer_ids_count": len(ids)}, indent=2))
    con.close()
    sys.exit(0)

# 4. Token aleatório novo e chave nova para a linha ANON
token = f"erased_{uuid.uuid4().hex}"
con.execute("""
    CREATE TEMP TABLE erase_new AS
    SELECT ?                                             AS token,
           keyed_hash(?)                                 AS token_hash,
           (SELECT max(customer_key) + 1 FROM dim_customer) AS customer_key,
           (SELECT count(*) FROM erase_orders)::INTEGER  AS orders_affected
""", [token, token])
totais_antes = totais(con)
nova_chave, pedidos = con.execute("SELECT customer_key, orders_affected FROM erase_new").fetchone()

# Raw e marts, numa transação: ou muda tudo, ou nada
try:
    con.execute((REPO / "sql" / "erase_customer.sql").read_text(encoding="utf-8"))
except Exception:
    con.execute("ROLLBACK")
    raise

# 5. Os arquivos
reescrever_json(ids, token)
reescrever_exports(con)

# 6. Contagens depois e totais
resultado = {
    "dry_run": False,
    "customer_ids_count": len(ids),
    "orders_affected": pedidos,
    "replacement_customer_key": nova_chave,
    "before": antes,
    "after": contagens(con, ids),
    "totals_before": totais_antes,
    "totals_after": totais(con),
}
con.close()
print(json.dumps(resultado, indent=2, default=str))
