from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.strategy import StrategyVersion


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class BacktestRun(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    owner_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    strategy_version_id: Mapped[str] = mapped_column(
        ForeignKey("strategy_versions.id"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    universe: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    holdings: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    parameters: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    fee_model: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    slippage_model: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    rule_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    strategy_version: Mapped[StrategyVersion] = relationship(
        "StrategyVersion",
        back_populates="backtest_runs",
    )
    equity_points: Mapped[list[BacktestEquityPoint]] = relationship(
        back_populates="backtest_run",
        cascade="all, delete-orphan",
    )
    trades: Mapped[list[BacktestTrade]] = relationship(
        back_populates="backtest_run",
        cascade="all, delete-orphan",
    )
    report: Mapped[BacktestReport | None] = relationship(
        back_populates="backtest_run",
        cascade="all, delete-orphan",
        uselist=False,
    )


class BacktestEquityPoint(Base):
    __tablename__ = "backtest_equity_points"
    __table_args__ = (
        UniqueConstraint("backtest_run_id", "trade_date", name="uq_backtest_equity_points_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    backtest_run_id: Mapped[str] = mapped_column(
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    market_value: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    total_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    daily_return: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    drawdown: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    positions: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    backtest_run: Mapped[BacktestRun] = relationship(back_populates="equity_points")


class BacktestTrade(Base):
    __tablename__ = "backtest_trades"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    backtest_run_id: Mapped[str] = mapped_column(
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    side: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    slippage: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    signal_id: Mapped[str | None] = mapped_column(ForeignKey("signals.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    backtest_run: Mapped[BacktestRun] = relationship(back_populates="trades")


class BacktestReport(Base):
    __tablename__ = "backtest_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    backtest_run_id: Mapped[str] = mapped_column(
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    metrics: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    backtest_run: Mapped[BacktestRun] = relationship(back_populates="report")
