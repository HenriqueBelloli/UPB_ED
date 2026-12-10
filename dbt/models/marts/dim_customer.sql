{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='customer_hash',
    on_schema_change='fail'
) }}

select
    customer_key,
    customer_hash,
    customer_unique_hash,
    customer_state
from {{ ref('stg_customers') }}
