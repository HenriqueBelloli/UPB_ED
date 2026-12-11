-- =====================================================================
-- show_protected_dim.sql — PA3, Tarefa 2: mostrar a dimensão protegida
--
-- Uso (a partir da raiz do repositório, com source pa2_env.sh):
--   python src/run_sql.py sql/show_protected_dim.sql
-- =====================================================================

-- 1. Colunas: só a chave, os dois hashes e o estado (sem id, cidade nem CEP)
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_name = 'dim_customer'
ORDER BY ordinal_position;

-- 2. Algumas linhas: o hash não diz quem é o cliente
SELECT customer_key, customer_hash, customer_state
FROM dim_customer
ORDER BY customer_key
LIMIT 5;

-- 3. Localização generalizada: quantos clientes há no estado com menos clientes
SELECT count(*)             AS estados,
       min(clientes)        AS menor_estado,
       max(clientes)        AS maior_estado
FROM (
    SELECT customer_state, count(*) AS clientes
    FROM dim_customer
    WHERE customer_state <> 'ANON'
    GROUP BY customer_state
);

-- 4. A fato continua ligada à dimensão: nenhuma venda sem cliente
SELECT count(*)                      AS vendas,
       count(*) - count(d.customer_key) AS vendas_sem_cliente
FROM fact_sales AS f
LEFT JOIN dim_customer AS d ON d.customer_key = f.customer_key;
