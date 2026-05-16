from datetime import UTC, datetime
from decimal import Decimal

from app.models import Order
from app.orders.broker import BrokerFill


class SimulatedBrokerAdapter:
    broker_type = "simulated"

    def simulate_fill(self, order: Order) -> BrokerFill:
        if order.limit_price is None:
            raise ValueError("模拟成交需要订单价格。")
        amount = order.quantity * order.limit_price
        return BrokerFill(
            broker_type=self.broker_type,
            execution_id=f"sim-fill-{order.id}",
            quantity=order.quantity,
            price=order.limit_price,
            amount=amount,
            fee=Decimal("0.0000"),
            currency=order.account.currency,
            traded_at=datetime.now(UTC),
        )
