from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from app.models import Order


@dataclass(frozen=True)
class BrokerFill:
    broker_type: str
    execution_id: str
    quantity: Decimal
    price: Decimal
    amount: Decimal
    fee: Decimal
    currency: str
    traded_at: datetime


@dataclass(frozen=True)
class BrokerOrderRequest:
    user_id: str
    portfolio_id: str
    account_id: str
    order_id: str
    broker_type: str
    environment: str
    client_order_id: str
    instrument_id: str
    market: str
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    limit_price: Decimal | None
    currency: str


@dataclass(frozen=True)
class BrokerOrderResult:
    broker_type: str
    environment: str
    client_order_id: str
    broker_order_id: str
    status: str
    raw_response: dict[str, object]
    submitted_at: datetime


@dataclass(frozen=True)
class BrokerCancelRequest:
    user_id: str
    account_id: str
    order_id: str
    broker_type: str
    environment: str
    client_order_id: str
    broker_order_id: str
    reason: str


@dataclass(frozen=True)
class BrokerCancelResult:
    broker_type: str
    environment: str
    broker_order_id: str
    cancel_request_id: str
    status: str
    raw_response: dict[str, object]
    requested_at: datetime


@dataclass(frozen=True)
class BrokerAccountSnapshot:
    account_id: str
    cash_balance: Decimal
    available_cash: Decimal
    currency: str
    raw_response: dict[str, object]
    synced_at: datetime


class BrokerAdapterError(RuntimeError):
    """Raised when a broker adapter rejects or cannot process a request."""


class BrokerAdapter(Protocol):
    broker_type: str
    environment: str

    def submit_order(self, request: BrokerOrderRequest) -> BrokerOrderResult:
        """Submit an order request to a broker-like adapter."""

    def cancel_order(self, request: BrokerCancelRequest) -> BrokerCancelResult:
        """Request cancellation without assuming that the broker has canceled it."""

    def get_account_snapshot(self, account_id: str) -> BrokerAccountSnapshot:
        """Return a point-in-time account snapshot from the adapter."""


class SimulatedFillAdapter(Protocol):
    broker_type: str

    def simulate_fill(self, order: Order, quantity: Decimal) -> BrokerFill:
        """Return a deterministic fill for an already submitted simulated order."""
