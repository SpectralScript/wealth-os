from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.broker import BrokerSafetySwitch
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
    orders: Mapped[list[Order]] = relationship(back_populates="account")
    trades: Mapped[list[Trade]] = relationship(back_populates="account")
    cash_movements: Mapped[list[CashMovement]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        UniqueConstraint("account_id", "market", "symbol", name="uq_positions_account_identity"),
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


class CashMovement(Base):
    __tablename__ = "cash_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    movement_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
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
