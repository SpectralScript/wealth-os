from datetime import date, datetime, time
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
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
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    market: Mapped[Market] = relationship(back_populates="instruments")
    exchange: Mapped[Exchange] = relationship(back_populates="instruments")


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
