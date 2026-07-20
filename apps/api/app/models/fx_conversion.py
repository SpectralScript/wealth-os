from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


class FxConversionPlan(Base):
    """显式换汇意图及其不可变定价证据。"""

    __tablename__ = "fx_conversion_plans"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_fx_conversion_plans_user_idempotency",
        ),
        CheckConstraint(
            "source_currency <> destination_currency",
            name="ck_fx_conversion_plans_distinct_currency",
        ),
        CheckConstraint(
            "sell_amount > 0",
            name="ck_fx_conversion_plans_positive_sell_amount",
        ),
        CheckConstraint(
            "reference_rate > 0 AND estimated_execution_rate > 0",
            name="ck_fx_conversion_plans_positive_rates",
        ),
        CheckConstraint(
            "spread_bps >= 0 AND fee_amount >= 0",
            name="ck_fx_conversion_plans_nonnegative_costs",
        ),
        Index(
            "ix_fx_conversion_plans_portfolio_status_created",
            "portfolio_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    destination_account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    source_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    destination_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    sell_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    reference_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    spread_bps: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    estimated_execution_rate: Mapped[Decimal] = mapped_column(
        Numeric(24, 10),
        nullable=False,
    )
    fee_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    estimated_source_debit: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    estimated_destination_credit: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    fx_rate_record_id: Mapped[str] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    rebalance_proposal_id: Mapped[str | None] = mapped_column(
        ForeignKey("rebalance_proposals.id", ondelete="SET NULL"),
        index=True,
    )
    rebalance_fx_requirement_id: Mapped[str | None] = mapped_column(
        String(36),
        index=True,
    )
    pricing_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    quote_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    cost_policy_version: Mapped[str] = mapped_column(String(80), nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="simulated",
    )
    rate_evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="draft",
    )
    review_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approval_reason: Mapped[str | None] = mapped_column(Text)
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
        onupdate=now_china,
    )

    execution: Mapped[FxConversionExecution | None] = relationship(
        back_populates="plan",
        uselist=False,
        cascade="all, delete-orphan",
    )
    submission: Mapped[FxConversionSubmission | None] = relationship(
        back_populates="plan",
        uselist=False,
        cascade="all, delete-orphan",
    )


class FxConversionExecution(Base):
    """一次且仅一次的已核实换汇结算结果。"""

    __tablename__ = "fx_conversion_executions"
    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            name="uq_fx_conversion_executions_plan",
        ),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_fx_conversion_executions_user_idempotency",
        ),
        CheckConstraint(
            "sell_amount > 0 AND execution_rate > 0",
            name="ck_fx_conversion_executions_positive_values",
        ),
        CheckConstraint(
            "fee_amount >= 0 AND source_debit > 0 AND destination_credit > 0",
            name="ck_fx_conversion_executions_settlement_amounts",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("fx_conversion_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    settlement_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="simulated",
    )
    sell_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    execution_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    fee_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    source_debit: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    destination_credit: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    source_cash_movement_id: Mapped[str | None] = mapped_column(
        ForeignKey("cash_movements.id", ondelete="SET NULL"),
        unique=True,
    )
    destination_cash_movement_id: Mapped[str | None] = mapped_column(
        ForeignKey("cash_movements.id", ondelete="SET NULL"),
        unique=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    settlement_evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )

    plan: Mapped[FxConversionPlan] = relationship(back_populates="execution")


class FxConversionSubmission(Base):
    """真实券商换汇提交、确认与结算核对状态。"""

    __tablename__ = "fx_conversion_submissions"
    __table_args__ = (
        UniqueConstraint("plan_id", name="uq_fx_conversion_submissions_plan"),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_fx_conversion_submissions_user_idempotency",
        ),
        UniqueConstraint(
            "connection_id",
            "client_order_id",
            name="uq_fx_conversion_submissions_connection_client_order",
        ),
        Index(
            "ix_fx_conversion_submissions_status_updated",
            "status",
            "updated_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("fx_conversion_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    connection_id: Mapped[str] = mapped_column(
        ForeignKey("broker_connections.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    source_binding_id: Mapped[str] = mapped_column(
        ForeignKey("broker_account_bindings.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    destination_binding_id: Mapped[str] = mapped_column(
        ForeignKey("broker_account_bindings.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    external_account_id: Mapped[str] = mapped_column(
        String(160),
        index=True,
        nullable=False,
    )
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    client_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    request_payload: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    reserved_source_cash: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
        default=Decimal("0"),
    )
    reservation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="active",
    )
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        nullable=False,
        default="pending_submission",
    )
    broker_order_id: Mapped[str | None] = mapped_column(String(160), index=True)
    broker_status: Mapped[str | None] = mapped_column(String(80))
    confirmation_id: Mapped[str | None] = mapped_column(String(160))
    confirmation_message: Mapped[str | None] = mapped_column(Text)
    baseline_ledger: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    latest_ledger: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    execution_evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    broker_response: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    error: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reservation_released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
        onupdate=now_china,
    )

    plan: Mapped[FxConversionPlan] = relationship(back_populates="submission")
    events: Mapped[list[FxConversionBrokerEvent]] = relationship(
        back_populates="submission",
        cascade="all, delete-orphan",
        order_by="FxConversionBrokerEvent.received_at",
    )


class FxConversionBrokerEvent(Base):
    """券商换汇提交、成交与 ledger 回报的不可变事件。"""

    __tablename__ = "fx_conversion_broker_events"
    __table_args__ = (
        UniqueConstraint(
            "submission_id",
            "source_event_id",
            name="uq_fx_conversion_broker_events_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    submission_id: Mapped[str] = mapped_column(
        ForeignKey("fx_conversion_submissions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_event_id: Mapped[str] = mapped_column(String(180), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
        default=now_china,
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    submission: Mapped[FxConversionSubmission] = relationship(back_populates="events")
