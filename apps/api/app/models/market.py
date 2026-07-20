from datetime import date, datetime, time
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class Market(Base):
    __tablename__ = "markets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    country_code: Mapped[str | None] = mapped_column(String(2), index=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    exchanges: Mapped[list["Exchange"]] = relationship(back_populates="market")
    instruments: Mapped[list["Instrument"]] = relationship(back_populates="market")
    calendars: Mapped[list["MarketCalendar"]] = relationship(back_populates="market")
    sessions: Mapped[list["MarketSession"]] = relationship(back_populates="market")
    rules: Mapped[list["MarketRule"]] = relationship(back_populates="market")


class Exchange(Base):
    __tablename__ = "exchanges"
    __table_args__ = (UniqueConstraint("market_id", "code", name="uq_exchanges_market_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    market: Mapped[Market] = relationship(back_populates="exchanges")
    instruments: Mapped[list["Instrument"]] = relationship(back_populates="exchange")
    rules: Mapped[list["MarketRule"]] = relationship(back_populates="exchange")


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("market_id", "symbol", name="uq_instruments_market_symbol"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    exchange_id: Mapped[str] = mapped_column(ForeignKey("exchanges.id"), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(40), nullable=False)
    lot_size: Mapped[int] = mapped_column(Integer, nullable=False)
    tick_size: Mapped[str] = mapped_column(String(32), nullable=False)
    listing_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    listed_on: Mapped[date | None] = mapped_column(Date, index=True)
    delisted_on: Mapped[date | None] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    market: Mapped[Market] = relationship(back_populates="instruments")
    exchange: Mapped[Exchange] = relationship(back_populates="instruments")
    identifiers: Mapped[list["InstrumentIdentifier"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
    )
    corporate_actions: Mapped[list["CorporateAction"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
    )
    trading_statuses: Mapped[list["InstrumentTradingStatus"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
    )
    classifications: Mapped[list["InstrumentClassification"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
        order_by="InstrumentClassification.known_at.desc()",
    )


class InstrumentClassification(Base):
    __tablename__ = "instrument_classifications"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "scheme",
            "level",
            "source_hash",
            name="uq_instrument_classifications_source",
        ),
        Index(
            "ix_instrument_classifications_lookup",
            "instrument_id",
            "scheme",
            "level",
            "valid_from",
            "known_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    scheme: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str | None] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    scheme_version: Mapped[str | None] = mapped_column(String(40))
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(500))
    source_record_id: Mapped[str | None] = mapped_column(String(160))
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, index=True)
    known_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )

    instrument: Mapped[Instrument] = relationship(back_populates="classifications")


class InstrumentIdentifier(Base):
    __tablename__ = "instrument_identifiers"
    __table_args__ = (
        UniqueConstraint(
            "identifier_type",
            "value",
            "provider_code",
            "valid_from",
            name="uq_instrument_identifier_version",
        ),
        Index(
            "ix_instrument_identifier_lookup",
            "identifier_type",
            "value",
            "valid_from",
            "valid_to",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    identifier_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    value: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, index=True)
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    identifier_metadata: Mapped[dict[str, object]] = mapped_column(
        "metadata",
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    instrument: Mapped[Instrument] = relationship(back_populates="identifiers")


class CorporateAction(Base):
    __tablename__ = "corporate_actions"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "provider_code",
            "source_event_id",
            "source_hash",
            name="uq_corporate_action_version",
        ),
        Index(
            "ix_corporate_action_point_in_time",
            "instrument_id",
            "effective_at",
            "known_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    action_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_event_id: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    ex_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    record_date: Mapped[date | None] = mapped_column(Date, index=True)
    payable_date: Mapped[date | None] = mapped_column(Date, index=True)
    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    known_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    terms: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    instrument: Mapped[Instrument] = relationship(back_populates="corporate_actions")


class InstrumentTradingStatus(Base):
    __tablename__ = "instrument_trading_statuses"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "provider_code",
            "effective_at",
            "known_at",
            name="uq_instrument_trading_status_version",
        ),
        Index(
            "ix_instrument_trading_status_point_in_time",
            "instrument_id",
            "effective_at",
            "known_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))
    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    known_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    instrument: Mapped[Instrument] = relationship(back_populates="trading_statuses")


class MarketCalendar(Base):
    __tablename__ = "market_calendars"
    __table_args__ = (
        UniqueConstraint("market_id", "trade_date", name="uq_market_calendars_market_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255))

    market: Mapped[Market] = relationship(back_populates="calendars")


class MarketSession(Base):
    __tablename__ = "market_sessions"
    __table_args__ = (UniqueConstraint("market_id", "name", name="uq_market_sessions_market_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False)

    market: Mapped[Market] = relationship(back_populates="sessions")


class MarketRule(Base):
    __tablename__ = "market_rules"
    __table_args__ = (
        UniqueConstraint(
            "market_id",
            "exchange_id",
            "rule_code",
            "effective_from",
            name="uq_market_rules_version",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    exchange_id: Mapped[str | None] = mapped_column(ForeignKey("exchanges.id"), index=True)
    rule_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, index=True)
    rules: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)

    market: Mapped[Market] = relationship(back_populates="rules")
    exchange: Mapped[Exchange | None] = relationship(back_populates="rules")
