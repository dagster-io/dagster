select order_id, amount
from {{ source('shop', 'raw_orders') }}
