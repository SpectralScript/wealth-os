from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RiskCheckCreate(BaseModel):
    portfolio_id: str
    check_type: str = Field(description="风控检查类型，例如 cash_check。")
    market: str
    symbol: str
    side: str
    quantity: int = Field(gt=0)
    price: Decimal
    trade_date: date


class RiskCheckResultRead(BaseModel):
    id: str
    portfolio_id: str
    risk_rule_id: str | None
    check_type: str
    status: str
    severity: str
    subject_type: str
    subject_id: str | None
    evidence: dict[str, Any]
    message: str
    checked_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
