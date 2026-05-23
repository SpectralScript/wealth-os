from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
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


def utc_now() -> datetime:
    return now_china()


class DataProviderRecord(Base):
    __tablename__ = "data_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(back_populates="provider")
    daily_bars: Mapped[list["DailyBarRecord"]] = relationship(back_populates="provider")


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    job_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_path: Mapped[str | None] = mapped_column(String(500))
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    provider: Mapped[DataProviderRecord] = relationship(back_populates="ingestion_jobs")
    daily_bars: Mapped[list["DailyBarRecord"]] = relationship(back_populates="source_job")
    quality_results: Mapped[list["DataQualityResult"]] = relationship(back_populates="job")


class DailyBarRecord(Base):
    __tablename__ = "daily_bars"
    __table_args__ = (
        UniqueConstraint("market", "symbol", "trade_date", name="uq_daily_bars_identity"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    source_job_id: Mapped[str | None] = mapped_column(ForeignKey("ingestion_jobs.id"), index=True)
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    provider: Mapped[DataProviderRecord] = relationship(back_populates="daily_bars")
    source_job: Mapped[IngestionJob | None] = relationship(back_populates="daily_bars")


class AdjustmentFactorRecord(Base):
    __tablename__ = "adjustment_factors"
    __table_args__ = (
        UniqueConstraint(
            "market",
            "symbol",
            "trade_date",
            name="uq_adjustment_factors_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    adj_factor: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    provider: Mapped[DataProviderRecord] = relationship()


class FinanceBasicRecord(Base):
    __tablename__ = "finance_basic"
    __table_args__ = (
        UniqueConstraint(
            "market",
            "symbol",
            "period_end",
            name="uq_finance_basic_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    announcement_date: Mapped[date | None] = mapped_column(Date, index=True)
    eps: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    bps: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    roe: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    roa: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    gross_profit_margin: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    net_profit_margin: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    debt_to_assets: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    provider: Mapped[DataProviderRecord] = relationship()


class DataQualityResult(Base):
    __tablename__ = "data_quality_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("ingestion_jobs.id"), index=True, nullable=False)
    market: Mapped[str | None] = mapped_column(String(16), index=True)
    symbol: Mapped[str | None] = mapped_column(String(40), index=True)
    trade_date: Mapped[date | None] = mapped_column(Date, index=True)
    check_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    job: Mapped[IngestionJob] = relationship(back_populates="quality_results")
