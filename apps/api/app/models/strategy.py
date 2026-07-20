from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.backtest import BacktestRun
    from app.models.research import ResearchRun


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class Strategy(Base):
    __tablename__ = "strategies"
    __table_args__ = (
        UniqueConstraint(
            "owner_user_id",
            "code",
            name="uq_strategies_owner_code",
        ),
        Index(
            "uq_strategies_builtin_code",
            "code",
            unique=True,
            postgresql_where=text("owner_user_id IS NULL"),
            sqlite_where=text("owner_user_id IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    owner_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    versions: Mapped[list[StrategyVersion]] = relationship(
        back_populates="strategy",
        cascade="all, delete-orphan",
    )
    owner: Mapped[User | None] = relationship()


class StrategyVersion(Base):
    __tablename__ = "strategy_versions"
    __table_args__ = (
        UniqueConstraint("strategy_id", "version", name="uq_strategy_versions_identity"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    strategy_id: Mapped[str] = mapped_column(
        ForeignKey("strategies.id"),
        index=True,
        nullable=False,
    )
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    parameters: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    language: Mapped[str] = mapped_column(String(40), default="builtin", nullable=False)
    source_code: Mapped[str | None] = mapped_column(Text)
    runtime: Mapped[str] = mapped_column(String(80), default="signal_engine_v1", nullable=False)
    data_items: Mapped[list[str]] = mapped_column(
        JSON,
        default=lambda: ["cn_a_daily_bars"],
        nullable=False,
    )
    lifecycle_status: Mapped[str] = mapped_column(
        String(32),
        default="active",
        nullable=False,
        index=True,
    )
    lifecycle_version: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    lifecycle_reason: Mapped[str | None] = mapped_column(Text)
    lifecycle_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lifecycle_updated_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    health_status: Mapped[str] = mapped_column(
        String(32),
        default="unknown",
        nullable=False,
        index=True,
    )
    health_policy_version: Mapped[str] = mapped_column(
        String(80),
        default="personal-strategy-health-v1",
        nullable=False,
    )
    health_findings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    health_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    strategy: Mapped[Strategy] = relationship(back_populates="versions")
    lifecycle_updated_by: Mapped[User | None] = relationship(
        foreign_keys=[lifecycle_updated_by_user_id],
    )
    backtest_runs: Mapped[list[BacktestRun]] = relationship(
        "BacktestRun",
        back_populates="strategy_version",
    )
    runs: Mapped[list[StrategyRun]] = relationship(back_populates="strategy_version")
    signals: Mapped[list[Signal]] = relationship(back_populates="strategy_version")
    promotions: Mapped[list[StrategyVersionPromotion]] = relationship(
        back_populates="strategy_version",
        cascade="all, delete-orphan",
        order_by="StrategyVersionPromotion.created_at.desc()",
    )
    health_checks: Mapped[list[StrategyHealthCheck]] = relationship(
        back_populates="strategy_version",
        cascade="all, delete-orphan",
        order_by="StrategyHealthCheck.checked_at.desc()",
    )


class StrategyHealthScanRun(Base):
    __tablename__ = "strategy_health_scan_runs"
    __table_args__ = (
        UniqueConstraint(
            "policy_version",
            "scheduled_for",
            name="uq_strategy_health_scan_runs_schedule",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    policy_version: Mapped[str] = mapped_column(String(80), nullable=False)
    scheduled_for: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="running",
        index=True,
    )
    scanned_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    healthy_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attention_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blocked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    auto_paused_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    checks: Mapped[list[StrategyHealthCheck]] = relationship(
        back_populates="scan_run",
        cascade="all, delete-orphan",
    )
    alert_deliveries: Mapped[list[StrategyHealthAlertDelivery]] = relationship(
        back_populates="scan_run",
        cascade="all, delete-orphan",
        order_by="StrategyHealthAlertDelivery.created_at.desc()",
    )


class StrategyHealthCheck(Base):
    __tablename__ = "strategy_health_checks"
    __table_args__ = (
        UniqueConstraint(
            "scan_run_id",
            "strategy_version_id",
            name="uq_strategy_health_checks_scan_version",
        ),
        Index(
            "ix_strategy_health_checks_owner_version_checked",
            "owner_user_id",
            "strategy_version_id",
            "checked_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scan_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("strategy_health_scan_runs.id", ondelete="CASCADE"),
        index=True,
    )
    owner_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    policy_version: Mapped[str] = mapped_column(String(80), nullable=False)
    trigger: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    findings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    lifecycle_status_before: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )
    lifecycle_status_after: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )
    lifecycle_version: Mapped[int] = mapped_column(Integer, nullable=False)
    auto_action: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="none",
    )
    checked_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    scan_run: Mapped[StrategyHealthScanRun | None] = relationship(
        back_populates="checks",
    )
    owner: Mapped[User] = relationship(foreign_keys=[owner_user_id])
    strategy_version: Mapped[StrategyVersion] = relationship(
        back_populates="health_checks",
    )


class StrategyHealthAlertDelivery(Base):
    __tablename__ = "strategy_health_alert_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "scan_run_id",
            "event_type",
            name="uq_strategy_health_alert_deliveries_run_event",
        ),
        Index(
            "ix_strategy_health_alert_deliveries_retry",
            "status",
            "next_attempt_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scan_run_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_health_scan_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        index=True,
    )
    consecutive_failure_count: Mapped[int] = mapped_column(Integer, nullable=False)
    failure_threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    endpoint_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_status: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    scan_run: Mapped[StrategyHealthScanRun] = relationship(
        back_populates="alert_deliveries",
    )


class StrategyVersionPromotion(Base):
    __tablename__ = "strategy_version_promotions"
    __table_args__ = (
        UniqueConstraint(
            "strategy_version_id",
            "validation_research_run_id",
            "validation_review_version",
            name="uq_strategy_promotions_evidence_generation",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    owner_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    exploration_research_run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    validation_research_run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    validation_review_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        index=True,
        nullable=False,
        default="promoted",
    )
    policy_version: Mapped[str] = mapped_column(String(80), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence: Mapped[dict[str, object]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    promoted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    promoted_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    strategy_version: Mapped[StrategyVersion] = relationship(
        back_populates="promotions",
    )
    exploration_research_run: Mapped[ResearchRun] = relationship(
        foreign_keys=[exploration_research_run_id],
    )
    validation_research_run: Mapped[ResearchRun] = relationship(
        foreign_keys=[validation_research_run_id],
    )
    owner: Mapped[User] = relationship(foreign_keys=[owner_user_id])
    promoted_by: Mapped[User] = relationship(foreign_keys=[promoted_by_user_id])


class FactorDefinition(Base):
    __tablename__ = "factor_definitions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class StrategyRun(Base):
    __tablename__ = "strategy_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id"),
        index=True,
        nullable=False,
    )
    run_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    universe: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    strategy_version: Mapped[StrategyVersion] = relationship(back_populates="runs")
    signals: Mapped[list[Signal]] = relationship(back_populates="strategy_run")


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint(
            "strategy_version_id",
            "market",
            "symbol",
            "signal_date",
            "signal_type",
            name="uq_signals_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id"),
        index=True,
        nullable=False,
    )
    strategy_run_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_runs.id"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    signal_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    signal_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    direction: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    strategy_version: Mapped[StrategyVersion] = relationship(back_populates="signals")
    strategy_run: Mapped[StrategyRun] = relationship(back_populates="signals")
