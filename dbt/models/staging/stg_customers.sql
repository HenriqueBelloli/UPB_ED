{{ config(materialized='table') }}

with source_customers as (
    select
        trim(customer_id) as customer_id,
        trim(customer_unique_id) as customer_unique_id,
        upper(nullif(trim(customer_state), '')) as customer_state
    from {{ source('northmart', 'raw_customers') }}
),
numbered as (
    select
        row_number() over (order by customer_id) as customer_key,
        keyed_hash(customer_id) as customer_hash,
        keyed_hash(customer_unique_id) as customer_unique_hash,
        customer_state
    from source_customers
)
select
    cast(customer_key as integer) as customer_key,
    customer_hash,
    customer_unique_hash,
    customer_state
from numbered
