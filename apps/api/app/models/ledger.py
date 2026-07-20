from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.market import Instrument
    from app.models.market_data import FxRateRecord
    from app.models.portfolio import Portfolio


def new_id() -> str:
    return str(uuid4())


class PortfolioLedgerSnapshot(Base):
    __tablename__ = "portfolio_ledger_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "snapshot_date",
            "generation",
            name="uq_portfolio_ledger_snapshots_generation",
        ),
        UniqueConstraint(
            "portfolio_id",
            "snapshot_date",
            "input_hash",
            name="uq_portfolio_ledger_snapshots_input",
        ),
        Index(
            "ix_portfolio_ledger_snapshots_latest",
            "portfolio_id",
            "snapshot_date",
            "generation",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    snapshot_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    base_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    account_count: Mapped[int] = mapped_column(Integer, nullable=False)
    position_count: Mapped[int] = mapped_column(Integer, nullable=False)
    lot_count: Mapped[int] = mapped_column(Integer, nullable=False)
    fx_rate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data_lineage: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_china,
        nullable=False,
    )

    portfolio: Mapped[Portfolio] = relationship()
    accounts: Mapped[list[AccountLedgerSnapshot]] = relationship(
        back_populates="ledger_snapshot",
        cascade="all, delete-orphan",
    )
    positions: Mapped[list[PositionLedgerSnapshot]] = relationship(
        back_populates="ledger_snapshot",
        cascade="all, delete-orphan",
    )
    position_lots: Mapped[list[PositionLotLedgerSnapshot]] = relationship(
        back_populates="ledger_snapshot",
        cascade="all, delete-orphan",
    )
    fx_rates: Mapped[list[FxRateLedgerSnapshot]] = relationship(
        back_populates="ledger_snapshot",
        cascade="all, delete-orphan",
    )


class FxRateLedgerSnapshot(Base):
    __tablename__ = "fx_rate_ledger_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "ledger_snapshot_id",
            "currency",
            name="uq_fx_rate_ledger_snapshots_currency",
        ),
        CheckConstraint(
            "current_rate > 0 AND previous_rate > 0",
            name="ck_fx_rate_ledger_snapshots_positive_rates",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ledger_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("portfolio_ledger_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(8), index=True, nullable=False)
    base_currency: Mapped[str] = mapped_column(String(8), index=True, nullable=False)
    current_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    previous_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    current_record_id: Mapped[str] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    previous_record_id: Mapped[str] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    current_rate_date: Mapped[date] = mapped_column(Date, nullable=False)
    previous_rate_date: Mapped[date] = mapped_column(Date, nullable=False)
    conversion_method: Mapped[str] = mapped_column(String(40), nullable=False)

    ledger_snapshot: Mapped[PortfolioLedgerSnapshot] = relationship(back_populates="fx_rates")
    current_record: Mapped[FxRateRecord] = relationship(foreign_keys=[current_record_id])
    previous_record: Mapped[FxRateRecord] = relationship(foreign_keys=[previous_record_id])


class AccountLedgerSnapshot(Base):
    __tablename__ = "account_ledger_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "ledger_snapshot_id",
            "source_account_id",
            name="uq_account_ledger_snapshots_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ledger_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("portfolio_ledger_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_account_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[str] = mapped_column(String(40), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    available_cash: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    previous_fx_rate: Mapped[Decimal] = mapped_column(
        Numeric(24, 10),
        nullable=False,
    )
    fx_rate_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
    )
    previous_fx_rate_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
    )
    cash_balance_base: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    available_cash_base: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ledger_snapshot: Mapped[PortfolioLedgerSnapshot] = relationship(back_populates="accounts")
    positions: Mapped[list[PositionLedgerSnapshot]] = relationship(
        back_populates="account_snapshot"
    )
    position_lots: Mapped[list[PositionLotLedgerSnapshot]] = relationship(
        back_populates="account_snapshot"
    )


class PositionLedgerSnapshot(Base):
    __tablename__ = "position_ledger_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "ledger_snapshot_id",
            "source_position_id",
            name="uq_position_ledger_snapshots_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ledger_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("portfolio_ledger_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("account_ledger_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_position_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    source_account_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    available_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    average_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    last_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    market_value: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    previous_fx_rate: Mapped[Decimal] = mapped_column(
        Numeric(24, 10),
        nullable=False,
    )
    fx_rate_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
    )
    previous_fx_rate_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("fx_rate_records.id", ondelete="RESTRICT"),
        index=True,
    )
    market_value_base: Mapped[Decimal] = mapped_column(
        Numeric(24, 4),
        nullable=False,
    )
    industry: Mapped[str | None] = mapped_column(String(120))
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ledger_snapshot: Mapped[PortfolioLedgerSnapshot] = relationship(back_populates="positions")
    account_snapshot: Mapped[AccountLedgerSnapshot] = relationship(back_populates="positions")
    instrument: Mapped[Instrument] = relationship()


class PositionLotLedgerSnapshot(Base):
    __tablename__ = "position_lot_ledger_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "ledger_snapshot_id",
            "source_position_lot_id",
            name="uq_position_lot_ledger_snapshots_source",
        ),
        CheckConstraint(
            "original_quantity > 0",
            name="ck_position_lot_ledger_snapshots_original_quantity",
        ),
        CheckConstraint(
            "remaining_quantity >= 0 AND remaining_quantity <= original_quantity",
            name="ck_position_lot_ledger_snapshots_remaining_quantity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ledger_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("portfolio_ledger_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    account_snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("account_ledger_snapshots.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_position_lot_id: Mapped[str] = mapped_column(
        String(36),
        index=True,
        nullable=False,
    )
    source_account_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    opened_by_trade_id: Mapped[str | None] = mapped_column(String(36), index=True)
    source_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(80), index=True)
    strategy_id: Mapped[str | None] = mapped_column(String(36), index=True)
    strategy_version_id: Mapped[str | None] = mapped_column(String(36), index=True)
    strategy_run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    strategy_code: Mapped[str | None] = mapped_column(String(80))
    strategy_version: Mapped[str | None] = mapped_column(String(40))
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    original_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    remaining_quantity: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    original_cost_basis: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    remaining_cost_basis: Mapped[Decimal] = mapped_column(Numeric(24, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    provenance: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    ledger_snapshot: Mapped[PortfolioLedgerSnapshot] = relationship(back_populates="position_lots")
    account_snapshot: Mapped[AccountLedgerSnapshot] = relationship(back_populates="position_lots")
    instrument: Mapped[Instrument] = relationship()
