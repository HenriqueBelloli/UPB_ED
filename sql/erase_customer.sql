-- =====================================================================
-- erase_customer.sql — PA3, Tarefa 3: apagar um cliente (direito ao
-- apagamento, RGPD art. 17.º) na raw e nos marts do banco da PA2.
--
-- Estratégia: apagar a pessoa sem apagar as vendas.
--   * os dados pessoais do cliente saem (linha em raw_customers, reviews
--     com texto livre, linha na dim_customer);
--   * os pedidos e as vendas ficam, mas ligados a um token aleatório novo
--     e a uma linha ANON da dim_customer, sem nenhuma ligação ao id antigo;
--   * assim a receita e as contagens de vendas não mudam.
--
-- Este arquivo é executado por src/erase_customer.py, que antes:
--   1. acha todos os customer_id da mesma pessoa (customer_unique_id);
--   2. cria as tabelas temporárias que este SQL usa:
--        erase_ids(customer_id)               ids da pessoa
--        erase_orders(order_id)               pedidos dela
--        erase_old(customer_hash, customer_key) linhas dela na dim_customer
--        erase_new(token, token_hash, customer_key, orders_affected)
--                                              o token novo e a chave ANON
--   3. mostra as contagens "antes".
-- Depois, o script reescreve os arquivos (JSON de data/raw/ e Parquet de
-- data/curated/) e mostra as contagens "depois".
-- Tudo abaixo roda numa transação: ou muda tudo, ou nada.
-- =====================================================================

BEGIN TRANSACTION;

-- 1. Reviews dos pedidos dela: têm texto livre, que pode ter o nome
DELETE FROM raw_reviews
WHERE order_id IN (SELECT order_id FROM erase_orders);

-- 2. O cadastro do cliente: CEP, cidade, estado e ids
DELETE FROM raw_customers
WHERE customer_id IN (SELECT customer_id FROM erase_ids);

-- 3. Os pedidos ficam, mas com o token no lugar do customer_id
UPDATE raw_orders
SET customer_id = (SELECT token FROM erase_new)
WHERE customer_id IN (SELECT customer_id FROM erase_ids);

-- (na raw_api_orders o id pode vir com espaços, por isso o trim)
UPDATE raw_api_orders
SET customer_id = (SELECT token FROM erase_new)
WHERE trim(customer_id) IN (SELECT customer_id FROM erase_ids);

-- 4. Linha ANON na dimensão: chave nova, hash do token, sem atributos.
--    O staging calcula o mesmo hash para o token, então as próximas
--    execuções do pipeline continuam a encontrar esta linha.
INSERT INTO dim_customer (customer_key, customer_hash, customer_unique_hash, customer_state)
SELECT customer_key, token_hash, token_hash, 'ANON'
FROM erase_new;

-- 5. As vendas passam para a linha ANON (mesmas linhas, mesma receita)
UPDATE fact_sales
SET customer_key = (SELECT customer_key FROM erase_new)
WHERE customer_key IN (SELECT customer_key FROM erase_old);

-- 6. Sai a linha antiga da dimensão
DELETE FROM dim_customer
WHERE customer_hash IN (SELECT customer_hash FROM erase_old);

-- 7. Registro para o DPO: quando e quanto foi apagado, sem guardar o id
--    antigo nem a ligação entre o id e o token
CREATE TABLE IF NOT EXISTS erasure_register (
    erasure_id               VARCHAR,
    erased_at                TIMESTAMP,
    replacement_hash         VARCHAR,
    replacement_customer_key INTEGER,
    orders_affected          INTEGER
);

INSERT INTO erasure_register
SELECT uuid()::VARCHAR, current_timestamp, token_hash, customer_key, orders_affected
FROM erase_new;

COMMIT;
