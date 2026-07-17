from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PortfolioSetupCreate(BaseModel):
    name: str = Field(default="我的投资组合", min_length=1, max_length=120)
    description: str | None = Field(default="用于研究、模拟交易和复盘的默认组合。", max_length=1000)
    account_name: str = Field(default="模拟现金账户", min_length=1, max_length=120)
    base_currency: str = Field(default="CNY", pattern="^[A-Z]{3,8}$")
    initial_cash: Decimal = Field(default=Decimal("100000"), ge=0, le=Decimal("1000000000000"))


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


class PortfolioAccountRead(BaseModel):
    id: str
    portfolio_id: str
    name: str
    account_type: str
    currency: str
    cash_balance: Decimal
    available_cash: Decimal
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortfolioSetupRead(BaseModel):
    portfolio: PortfolioRead
    account: PortfolioAccountRead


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
