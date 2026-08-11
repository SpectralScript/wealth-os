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


class SimulatedFillAdapter(Protocol):
    broker_type: str

    def simulate_fill(self, order: Order, quantity: Decimal) -> BrokerFill:
        """Return a deterministic fill for an already submitted simulated order."""
