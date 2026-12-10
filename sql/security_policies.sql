-- =====================================================================
-- security_policies.sql — PA3: papéis e políticas de acesso
--
-- Cada papel vê só o que precisa para o seu trabalho (mínimo privilégio).
--
--   Papel                O que vê                                Como
--   analista             vendas sem nenhum dado de cliente       v_sales_analyst
--   seller               só as SUAS vendas                       v_sales_seller
--   DPO                  o registro de exclusões                 v_dpo_erasures
--   engenheiro de dados  raw e marts (manutenção do pipeline)    tabelas
--
-- O DuckDB não tem usuários nem GRANT: é um banco embutido, num arquivo.
-- Por isso as políticas são aplicadas com views, e cada aplicação de um
-- papel só consulta a sua view. Num banco servidor (Postgres, Snowflake)
-- as mesmas regras seriam GRANT por papel + row-level security.
--
-- Uso (a partir da raiz do repositório, com source pa2_env.sh):
--   python src/run_sql.py sql/security_policies.sql
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. ANALISTA: vendas para relatórios, sem identificar ninguém
--
-- Fica de fora tudo o que leva a uma pessoa:
--   * customer_key, customer_hash: identificam o cliente (pseudónimo);
--   * order_id: liga a venda ao pedido na raw, e o pedido ao cliente.
-- Do cliente, só o estado (generalizado, com pelo menos 46 clientes).
-- ---------------------------------------------------------------------

CREATE OR REPLACE VIEW v_sales_analyst AS
SELECT
    d.full_date,
    d.year_month,
    p.category_name_english AS product_category,
    s.state                 AS seller_state,
    s.tier                  AS seller_tier,
    c.customer_state,
    f.order_status,
    f.price,
    f.freight_value,
    f.total_value
FROM fact_sales AS f
JOIN dim_date     AS d ON d.date_key = f.date_key
JOIN dim_product  AS p ON p.product_key = f.product_key
JOIN dim_seller   AS s ON s.seller_key = f.seller_key
JOIN dim_customer AS c ON c.customer_key = f.customer_key;


-- ---------------------------------------------------------------------
-- 2. SELLER: só as próprias vendas (segurança por linha)
--
-- A aplicação do seller identifica-o e define a variável da sessão:
--     SET VARIABLE seller_id = '<id do seller>';
-- A view filtra por essa variável. Sem a variável, getvariable() devolve
-- NULL, a comparação nunca é verdadeira e a view fica vazia: na dúvida,
-- não mostra nada (fail closed).
-- O seller vê os seus pedidos (precisa deles para a operação), mas não vê
-- quem é o cliente, nem as vendas, preços ou volumes dos concorrentes.
-- ---------------------------------------------------------------------

CREATE OR REPLACE VIEW v_sales_seller AS
SELECT
    s.seller_id,
    f.order_id,
    f.order_item_id,
    d.full_date,
    p.product_id,
    p.category_name_english AS product_category,
    f.order_status,
    f.price,
    f.freight_value,
    f.total_value
FROM fact_sales AS f
JOIN dim_seller  AS s ON s.seller_key = f.seller_key
JOIN dim_date    AS d ON d.date_key = f.date_key
JOIN dim_product AS p ON p.product_key = f.product_key
WHERE s.seller_id = getvariable('seller_id');


-- ---------------------------------------------------------------------
-- 3. DPO: prova das exclusões, sem dados de ninguém
--
-- O registro só guarda quando, quantos pedidos e a chave ANON criada;
-- não guarda o id antigo (seria uma forma de voltar à pessoa).
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS erasure_register (
    erasure_id               VARCHAR,
    erased_at                TIMESTAMP,
    replacement_hash         VARCHAR,
    replacement_customer_key INTEGER,
    orders_affected          INTEGER
);

CREATE OR REPLACE VIEW v_dpo_erasures AS
SELECT
    erasure_id,
    erased_at,
    orders_affected,
    replacement_customer_key
FROM erasure_register;


-- Views criadas
SELECT view_name
FROM duckdb_views()
WHERE view_name IN ('v_sales_analyst', 'v_sales_seller', 'v_dpo_erasures')
ORDER BY view_name;
