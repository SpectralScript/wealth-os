from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from app.core.time import now_china


@dataclass(frozen=True)
class ProviderHealth:
    provider_code: str
    status: str
    message: str
    checked_at: datetime
    details: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedInstrument:
    market: str
    symbol: str
    exchange: str
    name: str
    instrument_type: str
    listing_status: str
    list_date: date | None
    lot_size: int
    tick_size: str
    delist_date: date | None = None
    industry_name: str | None = None
    industry_scheme: str | None = None
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedTradeCalendar:
    market: str
    exchange: str
    trade_date: date
    is_open: bool
    previous_trade_date: date | None
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedDailyBar:
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedAdjustmentFactor:
    market: str
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str | None = None
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedFxRate:
    base_currency: str
    quote_currency: str
    rate_date: date
    rate: Decimal
    source_reference: str
    source_hash: str
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedTradingStatusEvent:
    market: str
    symbol: str
    trade_date: date
    event_type: str
    suspend_timing: str | None
    source_hash: str
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedCorporateAction:
    market: str
    symbol: str
    action_type: str
    source_event_id: str
    source_hash: str
    ex_date: date
    record_date: date | None
    payable_date: date | None
    known_date: date
    status: str
    terms: dict[str, object] = field(default_factory=dict)
    lineage: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedFinanceBasic:
    market: str
    symbol: str
    period_end: date
    announcement_date: date | None
    eps: Decimal | None
    bps: Decimal | None
    roe: Decimal | None
    roa: Decimal | None
    gross_profit_margin: Decimal | None
    net_profit_margin: Decimal | None
    debt_to_assets: Decimal | None
    lineage: dict[str, object] = field(default_factory=dict)


def utc_now() -> datetime:
    return now_china()


def parse_compact_date(value: object) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    if "T" in text:
        text = text.split("T", maxsplit=1)[0]
    if " " in text:
        text = text.split(" ", maxsplit=1)[0]
    if "-" in text:
        return date.fromisoformat(text)
    return date(int(text[0:4]), int(text[4:6]), int(text[6:8]))


def format_compact_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def decimal_from(value: object) -> Decimal:
    return Decimal(str(value).strip())


def optional_decimal_from(value: object) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return Decimal(text)


def normalize_cn_a_symbol(raw_symbol: str, *, exchange_hint: str | None = None) -> str:
    symbol = raw_symbol.strip().upper()
    if "." in symbol:
        code, suffix = symbol.split(".", maxsplit=1)
        if suffix == "SS":
            suffix = "SH"
        return f"{code}.{suffix}"

    exchange = (exchange_hint or infer_cn_a_exchange(raw_symbol)).upper()
    return f"{symbol}.{exchange}"


def infer_cn_a_exchange(raw_symbol: str) -> str:
    code = raw_symbol.strip().upper().split(".", maxsplit=1)[0]
    if code.startswith(("5", "6", "9")):
        return "SH"
    if code.startswith(("0", "1", "2", "3")):
        return "SZ"
    if code.startswith(("4", "8")):
        return "BJ"
    return "SH"


def symbol_exchange(symbol: str) -> str:
    suffix = normalize_cn_a_symbol(symbol).split(".", maxsplit=1)[1]
    return {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}.get(suffix, suffix)
