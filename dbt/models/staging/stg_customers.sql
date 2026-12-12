{{ config(materialized='table') }}

-- Clientes protegidos (PA3, Tarefa 2), a partir da raw_customers:
--   * customer_id e customer_unique_id viram hash com chave (keyed_hash,
--     registado por dbt/plugins/northmart_udfs.py);
--   * a localização fica só no estado: a cidade e o CEP não entram;
--   * customer_key: a mesma numeração da dim_customer da PA1 (ordem do
--     customer_id). A dim_customer usa-a na primeira carga.

SELECT
    CAST(row_number() OVER (ORDER BY trim(customer_id)) AS INTEGER) AS customer_key,
    keyed_hash(trim(customer_id))                                   AS customer_hash,
    keyed_hash(trim(customer_unique_id))                            AS customer_unique_hash,
    upper(nullif(trim(customer_state), ''))                         AS customer_state
FROM {{ source('northmart', 'raw_customers') }}
