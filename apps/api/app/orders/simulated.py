from decimal import Decimal

from app.core.time import now_china
from app.models import Order
from app.orders.broker import BrokerFill


class SimulatedBrokerAdapter:
    broker_type = "simulated"

    def simulate_fill(self, order: Order, quantity: Decimal) -> BrokerFill:
        if order.limit_price is None:
            raise ValueError("模拟成交需要订单价格。")
        execution_price = order.order_plan.estimated_execution_price
        if execution_price <= 0:
            execution_price = order.limit_price
        amount = quantity * execution_price
        return BrokerFill(
            broker_type=self.broker_type,
            execution_id=f"sim-fill-{order.id}-{order.filled_quantity + quantity}",
            quantity=quantity,
            price=execution_price,
            amount=amount,
            fee=order.order_plan.estimated_fee,
            currency=order.account.currency,
            traded_at=now_china(),
        )
