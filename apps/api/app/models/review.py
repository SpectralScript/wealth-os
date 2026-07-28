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
    from app.models.auth import User
    from app.models.order import Trade
    from app.models.portfolio import Portfolio


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class DailyReview(Base):
    __tablename__ = "daily_reviews"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "portfolio_id",
            "review_date",
            name="uq_daily_reviews_user_portfolio_date",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    review_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    market_summary: Mapped[str | None] = mapped_column(Text)
    discipline_score: Mapped[int | None] = mapped_column(Integer)
    mood_score: Mapped[int | None] = mapped_column(Integer)
    key_decisions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    action_items: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="daily_reviews")
    portfolio: Mapped[Portfolio] = relationship(back_populates="daily_reviews")


class WeeklyReview(Base):
    __tablename__ = "weekly_reviews"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "portfolio_id",
            "week_start",
            name="uq_weekly_reviews_user_portfolio_week",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    week_start: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    wins: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    issues: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    action_items: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="weekly_reviews")
    portfolio: Mapped[Portfolio] = relationship(back_populates="weekly_reviews")


class DrawdownReview(Base):
    __tablename__ = "drawdown_reviews"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "started_on",
            name="uq_drawdown_reviews_portfolio_started_on",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    started_on: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    ended_on: Mapped[date | None] = mapped_column(Date, index=True)
    peak_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    trough_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    drawdown_rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    root_causes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    lessons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="drawdown_reviews")
    portfolio: Mapped[Portfolio] = relationship(back_populates="drawdown_reviews")


class TradeReview(Base):
    __tablename__ = "trade_reviews"
    __table_args__ = (UniqueConstraint("trade_id", name="uq_trade_reviews_trade_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    trade_id: Mapped[str] = mapped_column(
        ForeignKey("trades.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    review_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    thesis: Mapped[str | None] = mapped_column(Text)
    execution_notes: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    lessons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="trade_reviews")
    portfolio: Mapped[Portfolio] = relationship(back_populates="trade_reviews")
    trade: Mapped[Trade] = relationship(back_populates="trade_review")
    mistake_reviews: Mapped[list[MistakeReview]] = relationship(
        back_populates="trade_review",
        cascade="all, delete-orphan",
    )


class PerformanceDaily(Base):
    __tablename__ = "performance_daily"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "performance_date",
            "attribution_type",
            name="uq_performance_daily_portfolio_date_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    performance_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    attribution_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        default="legacy",
        nullable=False,
    )
    model_version: Mapped[str] = mapped_column(
        String(80),
        default="manual-v0",
        nullable=False,
    )
    input_hash: Mapped[str] = mapped_column(
        String(64),
        index=True,
        default="",
        nullable=False,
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
    generation: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    beginning_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    ending_equity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    cash_flow: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    return_rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    attribution: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    data_lineage: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    portfolio: Mapped[Portfolio] = relationship(back_populates="performance_daily")


class MonthlyReview(Base):
    __tablename__ = "monthly_reviews"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "portfolio_id",
            "year",
            "month",
            name="uq_monthly_reviews_user_portfolio_month",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    year: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    month: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    performance_summary: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    attribution_summary: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    mistake_summary: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    action_items: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="monthly_reviews")
    portfolio: Mapped[Portfolio] = relationship(back_populates="monthly_reviews")


class MistakeReview(Base):
    __tablename__ = "mistake_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    trade_review_id: Mapped[str | None] = mapped_column(
        ForeignKey("trade_reviews.id", ondelete="CASCADE"),
        index=True,
    )
    mistake_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    root_cause: Mapped[str | None] = mapped_column(Text)
    prevention: Mapped[str | None] = mapped_column(Text)
    occurred_on: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    user: Mapped[User] = relationship(back_populates="mistake_reviews")
    portfolio: Mapped[Portfolio] = relationship(back_populates="mistake_reviews")
    trade_review: Mapped[TradeReview | None] = relationship(back_populates="mistake_reviews")
