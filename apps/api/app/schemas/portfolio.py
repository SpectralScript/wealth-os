from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class PortfolioRead(BaseModel):
    id: str
    user_id: str
    name: str
    description: str | None
    base_currency: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PositionRead(BaseModel):
    id: str
    portfolio_id: str
    account_id: str
    market: str
    symbol: str
    quantity: Decimal
    available_quantity: Decimal
    average_cost: Decimal
    last_price: Decimal
    market_value: Decimal
    industry: str | None
    updated_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortfolioSummaryRead(BaseModel):
    portfolio_id: str
    cash_balance: Decimal
    available_cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    position_count: int
    market_exposure: dict[str, Decimal]
    industry_exposure: dict[str, Decimal]
