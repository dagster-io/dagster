{{ config(materialized='ephemeral') }}

select
    order_id,
    amount * 2 as amount_2x

from {{ ref('ephemeral_base_orders') }}
