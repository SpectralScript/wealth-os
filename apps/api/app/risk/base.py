from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class RiskRuleSnapshot:
    rule_code: str
    severity: str
    parameters: dict[str, object]


@dataclass(frozen=True)
class TradeIntent:
    market: str
    symbol: str
    side: str
    quantity: int
    price: Decimal
    trade_date: date


@dataclass(frozen=True)
class PositionSnapshot:
    market: str
    symbol: str
    quantity: Decimal
    available_quantity: Decimal
    market_value: Decimal
    industry: str | None = None


@dataclass(frozen=True)
class RiskCheck:
    check_type: str
    status: str
    severity: str
    subject_type: str
    subject_id: str | None
    evidence: dict[str, object]
    message: str
