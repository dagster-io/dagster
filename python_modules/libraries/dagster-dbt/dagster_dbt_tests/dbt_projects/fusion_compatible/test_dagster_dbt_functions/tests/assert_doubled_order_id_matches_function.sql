select *
from {{ ref('doubled_orders') }}
where doubled_order_id != {{ function('double_it') }}(order_id)
