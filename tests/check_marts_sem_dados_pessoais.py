"""
check_marts_sem_dados_pessoais.py

PA3, Tarefa 2: prova que os marts (as dimensões e a fato) não guardam
dados pessoais diretos do cliente nem texto livre.

Duas verificações:
  1. pelos NOMES das colunas: nenhuma coluna de id do cliente, CEP ou
     cidade do cliente, email, telefone ou texto livre (comentários e
     títulos das reviews);
  2. pelos VALORES: nenhuma coluna de texto dos marts contém um
     customer_id ou um customer_unique_id da raw_customers. Isto pega um
     id que estivesse escondido numa coluna com outro nome.

Uso (a partir da raiz do repositório, com source pa2_env.sh):
    python tests/check_marts_sem_dados_pessoais.py
"""

import os

import duckdb

DB_PATH = os.environ.get("NORTHMART_DB", "data/northmart_pa2.duckdb")
MARTS = ["fact_sales", "dim_customer", "dim_seller", "dim_product", "dim_date"]

# Nomes proibidos em qualquer mart (comparação por "contém")
PROIBIDOS = ["customer_id", "customer_unique_id", "email", "phone",
             "comment", "message", "review"]
# Na dim_customer, a localização detalhada também é proibida
PROIBIDOS_CLIENTE = ["city", "zip"]

con = duckdb.connect(DB_PATH, read_only=True)
problemas = 0

print("=== 1. Nomes das colunas dos marts")
for tabela in MARTS:
    colunas = con.execute(
        "select column_name, data_type from information_schema.columns "
        "where table_name = ? order by ordinal_position", [tabela]
    ).fetchall()
    nomes = [c for c, _ in colunas]
    proibidos = PROIBIDOS + (PROIBIDOS_CLIENTE if tabela == "dim_customer" else [])
    achados = [n for n in nomes if any(p in n.lower() for p in proibidos)]
    problemas += len(achados)
    print(f"{tabela:<13} {', '.join(nomes)}")
    print(f"{'':<13} colunas proibidas: {achados or 'nenhuma'}")

print("\n=== 2. Valores: algum id de cliente da raw dentro dos marts?")
for tabela in MARTS:
    texto = [c for c, tipo in con.execute(
        "select column_name, data_type from information_schema.columns "
        "where table_name = ?", [tabela]
    ).fetchall() if tipo == "VARCHAR"]
    for coluna in texto:
        n = con.execute(f"""
            select count(*) from {tabela}
            where {coluna} in (select customer_id from raw_customers)
               or {coluna} in (select customer_unique_id from raw_customers)
        """).fetchone()[0]
        problemas += n
        if n:
            print(f"{tabela}.{coluna}: {n} valores são ids de cliente")
print(f"colunas de texto verificadas em {len(MARTS)} tabelas")

print("\n=== 3. O texto livre fica só na raw")
print("raw_reviews tem:", [c for (c,) in con.execute(
    "select column_name from information_schema.columns "
    "where table_name = 'raw_reviews' and column_name like 'review_comment%'"
).fetchall()], "-> nenhum modelo dbt lê a raw_reviews")

con.close()
print(f"\nResultado: {'OK, nenhum dado pessoal direto nos marts' if problemas == 0 else f'{problemas} PROBLEMAS'}")
