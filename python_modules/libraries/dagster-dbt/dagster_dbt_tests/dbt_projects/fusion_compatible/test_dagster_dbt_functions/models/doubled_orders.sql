select
    order_id,
    {{ function('double_it') }}(order_id) as doubled_order_id
from {{ ref('orders') }}
