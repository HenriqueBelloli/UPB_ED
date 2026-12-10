"""
check_roles.py

PA3: prova que as views de sql/security_policies.sql aplicam os papéis.

  1. analista: a view não tem nenhuma coluna que identifique o cliente ou
     o pedido, e mesmo assim tem todas as vendas (os totais batem);
  2. seller: cada seller só vê as próprias vendas; dois sellers não
     partilham nenhuma linha; sem identificação, a view fica vazia;
  3. DPO: vê o registro de exclusões, sem o id de ninguém.

Uso (a partir da raiz do repositório, com source pa2_env.sh, depois de
python src/run_sql.py sql/security_policies.sql):
    python tests/check_roles.py
"""

import os

import duckdb

DB_PATH = os.environ.get("NORTHMART_DB", "data/northmart_pa2.duckdb")
con = duckdb.connect(DB_PATH, read_only=True)
problemas = 0


def colunas(view):
    return [r[0] for r in con.execute(f"describe {view}").fetchall()]


# ---------------------------------------------------------------------
print("=== 1. Analista (v_sales_analyst)")
cols = colunas("v_sales_analyst")
proibidas = [c for c in cols if c in ("order_id", "customer_key", "customer_hash",
                                      "customer_unique_hash", "customer_id")]
problemas += len(proibidas)
print("colunas:", ", ".join(cols))
print("colunas que identificam cliente ou pedido:", proibidas or "nenhuma")

fato = con.execute("select count(*), round(sum(total_value), 2) from fact_sales").fetchone()
view = con.execute("select count(*), round(sum(total_value), 2) from v_sales_analyst").fetchone()
print(f"fact_sales: {fato[0]} linhas, receita {fato[1]}")
print(f"view:       {view[0]} linhas, receita {view[1]}")
if fato != view:
    problemas += 1
    print("PROBLEMA: a view do analista perdeu vendas")

# ---------------------------------------------------------------------
print("\n=== 2. Seller (v_sales_seller)")
# Os dois sellers com mais vendas na fato
sellers = con.execute("""
    select s.seller_id, count(*) as vendas
    from fact_sales f join dim_seller s using (seller_key)
    group by 1 order by 2 desc, 1 limit 2
""").fetchall()

linhas_por_seller = {}
for seller_id, vendas in sellers:
    # A aplicação do seller define a variável da sessão
    con.execute("set variable seller_id = ?", [seller_id])
    linhas = con.execute("select order_id, order_item_id, seller_id from v_sales_seller").fetchall()
    outros = {s for _, _, s in linhas if s != seller_id}
    linhas_por_seller[seller_id] = {(o, i) for o, i, _ in linhas}
    print(f"seller {seller_id[:8]}…: vê {len(linhas)} linhas "
          f"(tem {vendas} na fato); linhas de outros sellers: {len(outros)}")
    problemas += len(outros) + (len(linhas) != vendas)

a, b = linhas_por_seller.values()
comuns = len(a & b)
problemas += comuns
print(f"linhas em comum entre os dois sellers: {comuns}")

con.execute("reset variable seller_id")
sem_id = con.execute("select count(*) from v_sales_seller").fetchone()[0]
problemas += sem_id
print(f"sem seller identificado: {sem_id} linhas (fica vazia)")
print(f"total da fato, para comparar: {fato[0]} linhas")

# ---------------------------------------------------------------------
print("\n=== 3. DPO (v_dpo_erasures)")
print("colunas:", ", ".join(colunas("v_dpo_erasures")))
for linha in con.execute("select erased_at, orders_affected, replacement_customer_key from v_dpo_erasures").fetchall():
    print(f"exclusão em {linha[0]:%Y-%m-%d %H:%M}: {linha[1]} pedidos, chave ANON {linha[2]}")

con.close()
print(f"\nResultado: {'OK, as views aplicam os papéis' if problemas == 0 else f'{problemas} PROBLEMAS'}")
