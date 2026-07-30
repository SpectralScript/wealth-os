from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.application.risk_data import (
    RiskInstrumentReference,
    load_risk_daily_bars_from_snapshot,
    resolve_risk_dataset_reference,
)
from app.core.config import Settings
from app.domain.data import Purpose
from app.infrastructure.data import DatasetSnapshotModel


class TradingDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenTradingDatasetReference:
    snapshot_id: str | None
    release_id: str | None
    read_mode: str
    query_start: date | None
    query_summary: dict[str, Any]


@dataclass(frozen=True)
class TradingInstrumentReference:
    instrument_id: str
    market: str
    symbol: str


class TradingDailyBarLike(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def instrument_id(self) -> str | None: ...

    @property
    def provider_id(self) -> str: ...

    @property
    def market(self) -> str: ...

    @property
    def symbol(self) -> str: ...

    @property
    def trade_date(self) -> date: ...

    @property
    def open(self) -> Decimal: ...

    @property
    def high(self) -> Decimal: ...

    @property
    def low(self) -> Decimal: ...

    @property
    def close(self) -> Decimal: ...

    @property
    def volume(self) -> int: ...

    @property
    def amount(self) -> Decimal: ...


@dataclass(frozen=True)
class SnapshotTradingDailyBar:
    id: str
    instrument_id: str | None
    provider_id: str
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


def resolve_trading_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    as_of: date,
    symbols: list[str],
) -> FrozenTradingDatasetReference:
    selection_mode = "explicit_snapshot" if snapshot_id else "production_release"
    try:
        reference = resolve_risk_dataset_reference(
            db,
            snapshot_id=snapshot_id,
            start_date=as_of,
            end_date=as_of,
            symbols=symbols,
        )
    except ValueError as exc:
        raise TradingDatasetReferenceError(str(exc)) from exc
    assert reference.snapshot_id is not None
    snapshot = db.get(DatasetSnapshotModel, reference.snapshot_id)
    if snapshot is None:
        raise TradingDatasetReferenceError("交易 Snapshot 不存在。")
    return FrozenTradingDatasetReference(
        snapshot_id=snapshot.id,
        release_id=reference.release_id,
        read_mode="data_platform_release",
        query_start=_as_date(snapshot.effective_start),
        query_summary={
            **reference.query_summary,
            "selection_mode": selection_mode,
            "start": _as_date(snapshot.effective_start).isoformat(),
            "end": as_of.isoformat(),
            "as_of": as_of.isoformat(),
        },
    )


def load_trading_daily_bars_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[TradingInstrumentReference],
    start_date: date,
    end_date: date,
    settings: Settings,
) -> tuple[list[SnapshotTradingDailyBar], dict[str, Any]]:
    try:
        rows, evidence = load_risk_daily_bars_from_snapshot(
            db,
            snapshot_id=snapshot_id,
            instruments=[
                RiskInstrumentReference(
                    instrument_id=item.instrument_id,
                    market=item.market,
                    symbol=item.symbol,
                )
                for item in instruments
            ],
            start_date=start_date,
            end_date=end_date,
            settings=settings,
            purpose=Purpose.TRADING,
        )
    except ValueError as exc:
        raise TradingDatasetReferenceError(str(exc)) from exc
    instruments_by_id = {item.instrument_id: item for item in instruments}
    converted: list[SnapshotTradingDailyBar] = []
    for row in rows:
        if row.instrument_id is None or row.instrument_id not in instruments_by_id:
            raise TradingDatasetReferenceError(
                "交易日线返回未请求或缺失的永久证券标识。"
            )
        instrument = instruments_by_id[row.instrument_id]
        converted.append(
            SnapshotTradingDailyBar(
                id=row.id,
                instrument_id=row.instrument_id,
                provider_id=row.provider_id,
                market=instrument.market,
                symbol=instrument.symbol,
                trade_date=row.trade_date,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume=row.volume,
                amount=row.amount,
            )
        )
    bars = sorted(
        converted,
        key=lambda item: (item.instrument_id or "", item.trade_date, item.id),
    )
    return bars, evidence


def select_trading_price_bars(
    rows: Sequence[TradingDailyBarLike],
    *,
    instrument_ids: list[str],
    as_of: date,
    limit: int,
) -> dict[str, list[TradingDailyBarLike]]:
    selected: dict[str, list[TradingDailyBarLike]] = {}
    for instrument_id in instrument_ids:
        candidates = sorted(
            (
                row
                for row in rows
                if row.instrument_id == instrument_id and row.trade_date <= as_of
            ),
            key=lambda row: (row.trade_date, row.id),
            reverse=True,
        )
        selected[instrument_id] = candidates[:limit]
    return selected


def trading_price_bars_hash(
    rows_by_instrument: dict[str, list[TradingDailyBarLike]],
) -> str:
    payload = [
        {
            "instrument_id": instrument_id,
            "trade_date": row.trade_date.isoformat(),
            "open": _decimal_text(row.open),
            "high": _decimal_text(row.high),
            "low": _decimal_text(row.low),
            "close": _decimal_text(row.close),
            "volume": row.volume,
            "amount": _decimal_text(row.amount),
        }
        for instrument_id in sorted(rows_by_instrument)
        for row in sorted(
            rows_by_instrument[instrument_id],
            key=lambda item: (item.trade_date, item.id),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")
