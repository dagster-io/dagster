select doubled_orders.*
from {{ ref('doubled_orders') }} as doubled_orders
join {{ ref('orders') }} as orders on doubled_orders.order_id = orders.order_id
where doubled_orders.doubled_order_id != {{ function('double_it') }}(orders.order_id)
