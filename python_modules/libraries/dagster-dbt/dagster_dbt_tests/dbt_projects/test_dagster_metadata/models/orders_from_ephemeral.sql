select
    order_id,
    amount_2x

from {{ ref('ephemeral_orders') }}
