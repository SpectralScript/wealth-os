from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.broker import BrokerSafetySwitch
    from app.models.market import Instrument
    from app.models.order import Order, OrderPlan, Trade
    from app.models.review import (
        DailyReview,
        DrawdownReview,
        MistakeReview,
        MonthlyReview,
        PerformanceDaily,
        TradeReview,
        WeeklyReview,
    )
    from app.models.strategy import Strategy, StrategyRun, StrategyVersion


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class Portfolio(Base):
    __tablename__ = "portfolios"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_portfolios_user_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    base_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="portfolios")
    accounts: Mapped[list[Account]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    positions: Mapped[list[Position]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    position_lots: Mapped[list[PositionLot]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    order_plans: Mapped[list[OrderPlan]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    orders: Mapped[list[Order]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    trades: Mapped[list[Trade]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    risk_rules: Mapped[list[RiskRule]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    risk_check_results: Mapped[list[RiskCheckResult]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    daily_reviews: Mapped[list[DailyReview]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    drawdown_reviews: Mapped[list[DrawdownReview]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    trade_reviews: Mapped[list[TradeReview]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    mistake_reviews: Mapped[list[MistakeReview]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    performance_daily: Mapped[list[PerformanceDaily]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    monthly_reviews: Mapped[list[MonthlyReview]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    weekly_reviews: Mapped[list[WeeklyReview]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )
    broker_safety_switches: Mapped[list[BrokerSafetySwitch]] = relationship(
        back_populates="portfolio",
        cascade="all, delete-orphan",
    )


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("portfolio_id", "name", name="uq_accounts_portfolio_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    available_cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio] = relationship(back_populates="accounts")
    positions: Mapped[list[Position]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )
    position_lots: Mapped[list[PositionLot]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )
    orders: Mapped[list[Order]] = relationship(back_populates="account")
    trades: Mapped[list[Trade]] = relationship(back_populates="account")
    cash_movements: Mapped[list[CashMovement]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        UniqueConstraint("account_id", "instrument_id", name="uq_positions_account_instrument"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    available_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    average_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    last_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    market_value: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    portfolio: Mapped[Portfolio] = relationship(back_populates="positions")
    account: Mapped[Account] = relationship(back_populates="positions")
    instrument: Mapped[Instrument | None] = relationship()


class PositionLot(Base):
    __tablename__ = "position_lots"
    __table_args__ = (
        CheckConstraint(
            "original_quantity > 0",
            name="ck_position_lots_original_quantity",
        ),
        CheckConstraint(
            "remaining_quantity >= 0 AND remaining_quantity <= original_quantity",
            name="ck_position_lots_remaining_quantity",
        ),
        CheckConstraint(
            "original_cost_basis >= 0 AND remaining_cost_basis >= 0",
            name="ck_position_lots_cost_basis",
        ),
        Index(
            "ix_position_lots_account_instrument_status",
            "account_id",
            "instrument_id",
            "status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    opened_by_trade_id: Mapped[str | None] = mapped_column(
        ForeignKey("trades.id", ondelete="SET NULL"),
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(80), index=True)
    strategy_id: Mapped[str | None] = mapped_column(
        ForeignKey("strategies.id", ondelete="RESTRICT"),
        index=True,
    )
    strategy_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("strategy_versions.id", ondelete="RESTRICT"),
        index=True,
    )
    strategy_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("strategy_runs.id", ondelete="RESTRICT"),
        index=True,
    )
    strategy_code: Mapped[str | None] = mapped_column(String(80))
    strategy_version: Mapped[str | None] = mapped_column(String(40))
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    original_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    remaining_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    original_cost_basis: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    remaining_cost_basis: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    provenance: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio] = relationship(back_populates="position_lots")
    account: Mapped[Account] = relationship(back_populates="position_lots")
    instrument: Mapped[Instrument] = relationship()
    opened_by_trade: Mapped[Trade | None] = relationship(
        foreign_keys=[opened_by_trade_id],
    )
    strategy: Mapped[Strategy | None] = relationship()
    strategy_version_ref: Mapped[StrategyVersion | None] = relationship()
    strategy_run: Mapped[StrategyRun | None] = relationship()
    trade_allocations: Mapped[list[TradeLotAllocation]] = relationship(
        back_populates="position_lot",
        cascade="all, delete-orphan",
    )


class TradeLotAllocation(Base):
    __tablename__ = "trade_lot_allocations"
    __table_args__ = (
        UniqueConstraint(
            "trade_id",
            "position_lot_id",
            "allocation_type",
            name="uq_trade_lot_allocation",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_trade_lot_allocations_quantity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    trade_id: Mapped[str] = mapped_column(
        ForeignKey("trades.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    position_lot_id: Mapped[str] = mapped_column(
        ForeignKey("position_lots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    allocation_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    cost_basis: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    proceeds: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    provenance: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    trade: Mapped[Trade] = relationship(back_populates="lot_allocations")
    position_lot: Mapped[PositionLot] = relationship(back_populates="trade_allocations")


class CashMovement(Base):
    __tablename__ = "cash_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    movement_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(80))
    reference_id: Mapped[str | None] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    account: Mapped[Account] = relationship(back_populates="cash_movements")


class RiskRule(Base):
    __tablename__ = "risk_rules"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "rule_code",
            "effective_from",
            name="uq_risk_rules_portfolio_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    rule_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    severity: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    parameters: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio] = relationship(back_populates="risk_rules")
    check_results: Mapped[list[RiskCheckResult]] = relationship(back_populates="risk_rule")


class RiskCheckResult(Base):
    __tablename__ = "risk_check_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    risk_rule_id: Mapped[str | None] = mapped_column(ForeignKey("risk_rules.id"), index=True)
    check_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    subject_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    subject_id: Mapped[str | None] = mapped_column(String(80), index=True)
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    portfolio: Mapped[Portfolio] = relationship(back_populates="risk_check_results")
    risk_rule: Mapped[RiskRule | None] = relationship(back_populates="check_results")
