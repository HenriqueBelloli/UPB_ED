{{ config(
    materialized='incremental',
    incremental_strategy='append',
    on_schema_change='fail'
) }}

-- Dimensão de cliente protegida: só a chave, os hashes e o estado.
--
-- As chaves nunca mudam depois de criadas:
--   * primeira carga (ou --full-refresh): todos os clientes, com a mesma
--     numeração da PA1 (feita no stg_customers), para a fact_sales que já
--     existe continuar ligada;
--   * execuções seguintes: entram só os clientes novos, com chaves depois
--     da maior que já existe. As linhas antigas não são reescritas.
-- Se a dimensão fosse recalculada inteira, apagar um cliente da raw mudaria
-- a numeração de todos os seguintes, e a fato passaria a apontar para o
-- cliente errado.

{% if is_incremental() %}

SELECT
    (SELECT coalesce(max(customer_key), 0) FROM {{ this }})
        + CAST(row_number() OVER (ORDER BY s.customer_key) AS INTEGER) AS customer_key,
    s.customer_hash,
    s.customer_unique_hash,
    s.customer_state
FROM {{ ref('stg_customers') }} AS s
WHERE s.customer_hash NOT IN (SELECT customer_hash FROM {{ this }})

{% else %}

SELECT
    customer_key,
    customer_hash,
    customer_unique_hash,
    customer_state
FROM {{ ref('stg_customers') }}

{% endif %}
