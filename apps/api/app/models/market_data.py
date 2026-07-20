from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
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
    from app.models.market import Instrument
    from app.models.research import FactorModelRelease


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
    fx_rates: Mapped[list["FxRateRecord"]] = relationship(back_populates="provider")
    factor_exposures: Mapped[list["FactorExposureRecord"]] = relationship(back_populates="provider")


class FxRateRecord(Base):
    __tablename__ = "fx_rate_records"
    __table_args__ = (
        UniqueConstraint(
            "provider_id",
            "base_currency",
            "quote_currency",
            "rate_date",
            "source_hash",
            name="uq_fx_rate_records_version",
        ),
        CheckConstraint("rate > 0", name="ck_fx_rate_records_positive_rate"),
        CheckConstraint(
            "base_currency <> quote_currency",
            name="ck_fx_rate_records_distinct_pair",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    base_currency: Mapped[str] = mapped_column(String(8), index=True, nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(8), index=True, nullable=False)
    rate_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(500))
    source_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    known_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
        default=utc_now,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    provider: Mapped[DataProviderRecord] = relationship(back_populates="fx_rates")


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
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"),
        index=True,
    )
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
    instrument: Mapped["Instrument | None"] = relationship()


class AdjustmentFactorRecord(Base):
    __tablename__ = "adjustment_factors"
    __table_args__ = (
        UniqueConstraint(
            "provider_id",
            "market",
            "symbol",
            "trade_date",
            "source_hash",
            name="uq_adjustment_factor_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"),
        index=True,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    adj_factor: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    known_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
        default=utc_now,
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
        default=utc_now,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    provider: Mapped[DataProviderRecord] = relationship()
    instrument: Mapped["Instrument | None"] = relationship()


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
    instrument_id: Mapped[str | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"),
        index=True,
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
    instrument: Mapped["Instrument | None"] = relationship()


class FactorExposureRecord(Base):
    __tablename__ = "factor_exposure_records"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "factor_code",
            "model_code",
            "as_of",
            "source_hash",
            name="uq_factor_exposure_records_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_id: Mapped[str] = mapped_column(
        ForeignKey("data_providers.id"),
        index=True,
        nullable=False,
    )
    factor_model_release_id: Mapped[str | None] = mapped_column(
        ForeignKey("factor_model_releases.id", ondelete="CASCADE"),
        index=True,
    )
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    factor_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    model_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    as_of: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    exposure: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    observation_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    known_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
        default=utc_now,
    )
    data_lineage: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    provider: Mapped[DataProviderRecord] = relationship(back_populates="factor_exposures")
    factor_model_release: Mapped["FactorModelRelease | None"] = relationship()
    instrument: Mapped["Instrument"] = relationship()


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
