from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.portfolio import Account, Portfolio, RiskCheckResult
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
    source_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(80), index=True)
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    order_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    limit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    estimated_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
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
    client_order_id: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    order_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    limit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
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
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    traded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship(back_populates="trades")
    portfolio: Mapped[Portfolio] = relationship(back_populates="trades")
    account: Mapped[Account] = relationship(back_populates="trades")
    order: Mapped[Order] = relationship(back_populates="trades")
    trade_review: Mapped[TradeReview | None] = relationship(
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
