from decimal import Decimal

from app.core.time import now_china
from app.orders.broker import (
    BrokerAccountSnapshot,
    BrokerCancelRequest,
    BrokerCancelResult,
    BrokerOrderRequest,
    BrokerOrderResult,
)


class PaperBrokerAdapter:
    broker_type = "paper"

    def __init__(
        self,
        *,
        environment: str = "sandbox",
        cash_balance: Decimal = Decimal("0.00"),
        currency: str = "CNY",
    ) -> None:
        self.environment = environment
        self._cash_balance = cash_balance
        self._currency = currency
        self._submitted_orders: dict[str, BrokerOrderResult] = {}

    @property
    def submitted_count(self) -> int:
        return len(self._submitted_orders)

    def submit_order(self, request: BrokerOrderRequest) -> BrokerOrderResult:
        existing = self._submitted_orders.get(request.client_order_id)
        if existing is not None:
            return existing

        result = BrokerOrderResult(
            broker_type=self.broker_type,
            environment=self.environment,
            client_order_id=request.client_order_id,
            broker_order_id=f"{self.broker_type}-{request.client_order_id}",
            status="accepted",
            raw_response={
                "simulated": True,
                "filled_quantity": "0",
                "market": request.market,
                "symbol": request.symbol,
            },
            submitted_at=now_china(),
        )
        self._submitted_orders[request.client_order_id] = result
        return result

    def get_account_snapshot(self, account_id: str) -> BrokerAccountSnapshot:
        synced_at = now_china()
        return BrokerAccountSnapshot(
            account_id=account_id,
            cash_balance=self._cash_balance,
            available_cash=self._cash_balance,
            currency=self._currency,
            raw_response={
                "simulated": True,
                "synced_at": synced_at.isoformat(),
            },
            synced_at=synced_at,
        )

    def cancel_order(self, request: BrokerCancelRequest) -> BrokerCancelResult:
        requested_at = now_china()
        return BrokerCancelResult(
            broker_type=self.broker_type,
            environment=self.environment,
            broker_order_id=request.broker_order_id,
            cancel_request_id=f"cancel-{request.broker_order_id}",
            status="accepted",
            raw_response={
                "simulated": True,
                "broker_order_id": request.broker_order_id,
                "reason": request.reason,
            },
            requested_at=requested_at,
        )
