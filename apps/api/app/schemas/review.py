from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DailyReviewCreate(BaseModel):
    portfolio_id: str
    review_date: date
    market_summary: str | None = None
    discipline_score: int | None = Field(default=None, ge=1, le=5)
    mood_score: int | None = Field(default=None, ge=1, le=5)
    key_decisions: list[str] | None = None
    action_items: list[str] | None = None


class DailyReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    review_date: date
    market_summary: str | None
    discipline_score: int | None
    mood_score: int | None
    key_decisions: list[str]
    action_items: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TradeReviewCreate(BaseModel):
    trade_id: str
    review_date: date
    thesis: str | None = None
    execution_notes: str | None = None
    outcome: str
    lessons: list[str] | None = None


class TradeReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    trade_id: str
    review_date: date
    thesis: str | None
    execution_notes: str | None
    outcome: str
    lessons: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MistakeReviewCreate(BaseModel):
    portfolio_id: str
    trade_review_id: str | None = None
    mistake_type: str
    severity: str
    description: str
    root_cause: str | None = None
    prevention: str | None = None
    occurred_on: date


class MistakeReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    trade_review_id: str | None
    mistake_type: str
    severity: str
    description: str
    root_cause: str | None
    prevention: str | None
    occurred_on: date
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewOverviewRead(BaseModel):
    portfolio_id: str
    start: date
    end: date
    daily_review_count: int
    trade_count: int
    trade_review_count: int
    mistake_count: int
    open_action_item_count: int
    latest_performance_date: date | None
    latest_return_rate: Decimal
    total_return_rate: Decimal
    total_realized_pnl: Decimal
    total_unrealized_pnl: Decimal
    total_fee: Decimal
    net_pnl: Decimal


class MonthlyReviewGenerate(BaseModel):
    portfolio_id: str
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class MonthlyReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    year: int
    month: int
    summary: str | None
    performance_summary: dict[str, object]
    attribution_summary: dict[str, object]
    mistake_summary: dict[str, object]
    action_items: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PerformanceDailyRead(BaseModel):
    id: str
    portfolio_id: str
    performance_date: date
    attribution_type: str
    beginning_equity: Decimal
    ending_equity: Decimal
    cash_flow: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    fee: Decimal
    return_rate: Decimal
    attribution: dict[str, object]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
