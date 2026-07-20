from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.order import Order
    from app.models.portfolio import Account, Portfolio


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class BrokerConnection(Base):
    __tablename__ = "broker_connections"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "broker_type",
            "environment",
            name="uq_broker_connections_user_type_env",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    capabilities: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="broker_connections")
    credentials: Mapped[list[BrokerCredential]] = relationship(
        back_populates="connection",
        cascade="all, delete-orphan",
    )
    account_bindings: Mapped[list[BrokerAccountBinding]] = relationship(
        back_populates="connection",
        cascade="all, delete-orphan",
    )


class BrokerCredential(Base):
    __tablename__ = "broker_credentials"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "key_name",
            name="uq_broker_credentials_connection_key",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    connection_id: Mapped[str] = mapped_column(
        ForeignKey("broker_connections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    key_name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    encrypted_secret_ref: Mapped[str] = mapped_column(Text, nullable=False)
    secret_hint: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    encryption_version: Mapped[str] = mapped_column(
        String(40),
        default="external-ref-v0",
        nullable=False,
    )
    key_version: Mapped[str | None] = mapped_column(String(80))
    secret_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rewrapped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    connection: Mapped[BrokerConnection] = relationship(back_populates="credentials")


class BrokerSafetySwitch(Base):
    __tablename__ = "broker_safety_switches"
    __table_args__ = (
        UniqueConstraint(
            "scope_type",
            "scope_id",
            "broker_type",
            "environment",
            "switch_code",
            name="uq_broker_safety_switch_scope",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str | None] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
    )
    scope_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    scope_id: Mapped[str] = mapped_column(String(120), default="global", nullable=False)
    broker_type: Mapped[str] = mapped_column(String(40), default="*", nullable=False)
    environment: Mapped[str] = mapped_column(String(40), default="*", nullable=False)
    switch_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio | None] = relationship(back_populates="broker_safety_switches")


class BrokerAccountBinding(Base):
    __tablename__ = "broker_account_bindings"
    __table_args__ = (
        UniqueConstraint(
            "connection_id",
            "account_id",
            name="uq_broker_account_bindings_connection_account",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    connection_id: Mapped[str] = mapped_column(
        ForeignKey("broker_connections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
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
    external_account_id: Mapped[str] = mapped_column(
        String(160),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    reconciliation_interval_minutes: Mapped[int] = mapped_column(
        Integer,
        default=1440,
        nullable=False,
    )
    snapshot_max_age_minutes: Mapped[int] = mapped_column(
        Integer,
        default=2160,
        nullable=False,
    )
    latest_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    snapshot_as_of: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    snapshot_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    last_reconciled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    next_reconcile_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    last_reconciliation_run_id: Mapped[str | None] = mapped_column(
        String(36),
        index=True,
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    connection: Mapped[BrokerConnection] = relationship(back_populates="account_bindings")
    portfolio: Mapped[Portfolio] = relationship()
    account: Mapped[Account] = relationship()


class BrokerShadowObservation(Base):
    __tablename__ = "broker_shadow_observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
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
    binding_id: Mapped[str] = mapped_column(
        ForeignKey("broker_account_bindings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    reconciliation_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("reconciliation_runs.id", ondelete="SET NULL"),
        index=True,
    )
    observed_on: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    coverage: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    issue_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    blocking_issue_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class BrokerLiveAdmission(Base):
    __tablename__ = "broker_live_admissions"
    __table_args__ = (
        UniqueConstraint(
            "binding_id",
            "version",
            name="uq_broker_live_admissions_binding_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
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
    binding_id: Mapped[str] = mapped_column(
        ForeignKey("broker_account_bindings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    automation_level: Mapped[str] = mapped_column(
        String(20),
        default="L2",
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), nullable=False)
    allowed_symbols: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    allowed_strategy_version_ids: Mapped[list[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    max_order_notional: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    max_daily_notional: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    window_timezone: Mapped[str] = mapped_column(String(80), nullable=False)
    window_start: Mapped[time] = mapped_column(Time, nullable=False)
    window_end: Mapped[time] = mapped_column(Time, nullable=False)
    requires_manual_confirmation: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    minimum_shadow_days: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    shadow_days_at_approval: Mapped[int] = mapped_column(Integer, nullable=False)
    approval_reason: Mapped[str] = mapped_column(Text, nullable=False)
    approved_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    revocation_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class BrokerOrderEvent(Base):
    __tablename__ = "broker_order_events"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "broker_type",
            "environment",
            "broker_order_id",
            "event_id",
            name="uq_broker_order_events_external_event",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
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
    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    broker_order_id: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    event_id: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    broker_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    execution_id: Mapped[str | None] = mapped_column(String(160), index=True)
    cumulative_filled_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    last_fill_quantity: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        default=Decimal("0"),
        nullable=False,
    )
    fill_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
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
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    apply_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    apply_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    order: Mapped[Order] = relationship()


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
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
    binding_id: Mapped[str | None] = mapped_column(
        ForeignKey("broker_account_bindings.id", ondelete="SET NULL"),
        index=True,
    )
    broker_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    expected_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    broker_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    summary: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    issues: Mapped[list[ReconciliationIssue]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


class ReconciliationIssue(Base):
    __tablename__ = "reconciliation_issues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("reconciliation_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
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
    order_id: Mapped[str | None] = mapped_column(
        ForeignKey("orders.id", ondelete="SET NULL"),
        index=True,
    )
    issue_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    expected: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    actual: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    blocks_submission: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    run: Mapped[ReconciliationRun] = relationship(back_populates="issues")
