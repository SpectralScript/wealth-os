from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.market import Instrument
    from app.models.portfolio import (
        Account,
        Portfolio,
        RiskCheckResult,
        TradeLotAllocation,
    )
    from app.models.review import TradeReview


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class OrderPlan(Base):
    __tablename__ = "order_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    planned_account_id: Mapped[str | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(80), index=True)
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
    )
    dataset_snapshot_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_snapshots.id", ondelete="RESTRICT"),
        index=True,
    )
    dataset_release_id: Mapped[str | None] = mapped_column(
        ForeignKey("dataset_releases.id", ondelete="RESTRICT"),
    )
    dataset_read_mode: Mapped[str] = mapped_column(
        String(40),
        default="legacy_hot_projection",
        nullable=False,
    )
    dataset_query_summary: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    market_state_dataset_refs: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    order_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    limit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    estimated_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    cost_model_version: Mapped[str] = mapped_column(
        String(80),
        default="transaction-cost-v1",
        nullable=False,
    )
    cost_profile: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    ownership_allocation: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    estimated_execution_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_gross_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_commission: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_tax: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_fee: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_fee_breakdown: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    estimated_slippage: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    estimated_net_cash_effect: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    risk_status: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    risk_result_id: Mapped[str | None] = mapped_column(ForeignKey("risk_check_results.id"))
    warn_reason: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="order_plans")
    portfolio: Mapped[Portfolio] = relationship(back_populates="order_plans")
    risk_result: Mapped[RiskCheckResult | None] = relationship()
    instrument: Mapped[Instrument | None] = relationship()
    orders: Mapped[list[Order]] = relationship(
        back_populates="order_plan",
        cascade="all, delete-orphan",
    )


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("user_id", "client_order_id", name="uq_orders_user_client_order"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_orders_user_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id"),
        index=True,
        nullable=False,
    )
    order_plan_id: Mapped[str] = mapped_column(
        ForeignKey("order_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(
        String(40),
        default="sandbox",
        index=True,
        nullable=False,
    )
    client_order_id: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    broker_order_id: Mapped[str | None] = mapped_column(String(160), index=True)
    broker_status: Mapped[str | None] = mapped_column(String(40), index=True)
    broker_last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    order_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    filled_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    remaining_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    average_fill_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        default=Decimal("0"),
        nullable=False,
    )
    limit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    reserved_cash: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    reserved_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    reservation_status: Mapped[str] = mapped_column(
        String(40),
        default="none",
        index=True,
        nullable=False,
    )
    reserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reservation_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_request_reason: Mapped[str | None] = mapped_column(Text)
    broker_cancel_request_id: Mapped[str | None] = mapped_column(String(160))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    submission_market_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    submission_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="orders")
    portfolio: Mapped[Portfolio] = relationship(back_populates="orders")
    account: Mapped[Account] = relationship(back_populates="orders")
    order_plan: Mapped[OrderPlan] = relationship(back_populates="orders")
    instrument: Mapped[Instrument | None] = relationship()
    trades: Mapped[list[Trade]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
    )


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("broker_type", "execution_id", name="uq_trades_broker_execution"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id"),
        index=True,
        nullable=False,
    )
    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    execution_id: Mapped[str] = mapped_column(String(120), nullable=False)
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    reference_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        default=Decimal("0"),
        nullable=False,
    )
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    commission: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    tax: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    fee: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    slippage: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    net_cash_effect: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    cost_model_version: Mapped[str] = mapped_column(
        String(80),
        default="transaction-cost-v1",
        nullable=False,
    )
    fee_breakdown: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    traded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship(back_populates="trades")
    portfolio: Mapped[Portfolio] = relationship(back_populates="trades")
    account: Mapped[Account] = relationship(back_populates="trades")
    order: Mapped[Order] = relationship(back_populates="trades")
    instrument: Mapped[Instrument | None] = relationship()
    trade_review: Mapped[TradeReview | None] = relationship(
        back_populates="trade",
        cascade="all, delete-orphan",
    )
    lot_allocations: Mapped[list[TradeLotAllocation]] = relationship(
        back_populates="trade",
        cascade="all, delete-orphan",
    )

    @property
    def order_plan_id(self) -> str:
        return self.order.order_plan_id

    @property
    def source_type(self) -> str:
        return self.order.order_plan.source_type

    @property
    def source_id(self) -> str | None:
        return self.order.order_plan.source_id
