from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_products import query_snapshot_data
from app.core.config import Settings
from app.models import DataProviderRecord, DatasetRelease, DatasetSnapshot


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
    release: DatasetRelease | None = None
    snapshot: DatasetSnapshot | None = None
    selection_mode = "explicit_snapshot" if snapshot_id else "production_release"

    if snapshot_id:
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise TradingDatasetReferenceError("指定的交易数据 Snapshot 不存在。")
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_daily_bars",
                DatasetRelease.alias == "production",
                DatasetRelease.snapshot_id == snapshot.id,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is None:
            raise TradingDatasetReferenceError(
                "交易只能显式绑定已发布为 production 的数据 Snapshot。"
            )
    else:
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_daily_bars",
                DatasetRelease.alias == "production",
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is not None:
            snapshot = db.get(DatasetSnapshot, release.snapshot_id)

    if snapshot is None:
        return FrozenTradingDatasetReference(
            snapshot_id=None,
            release_id=None,
            read_mode="legacy_hot_projection",
            query_start=None,
            query_summary={
                "product_code": "cn_a_daily_bars",
                "selection_mode": "legacy_fallback",
                "release_alias": "production",
                "as_of": as_of.isoformat(),
                "symbols": symbols,
            },
        )

    _validate_trading_snapshot(snapshot, as_of=as_of)
    assert snapshot.effective_start is not None
    return FrozenTradingDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id if release is not None else None,
        read_mode="dataset_snapshot",
        query_start=snapshot.effective_start,
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id if release is not None else None,
            "release_alias": "production",
            "release_generation": release.generation if release is not None else None,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
            "start": snapshot.effective_start.isoformat(),
            "end": as_of.isoformat(),
            "as_of": as_of.isoformat(),
            "symbols": symbols,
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
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise TradingDatasetReferenceError("交易任务绑定的数据 Snapshot 不存在。")
    if snapshot.product_code != "cn_a_daily_bars":
        raise TradingDatasetReferenceError("交易日线只能从 cn_a_daily_bars Snapshot 读取。")

    instruments_by_alias: dict[str, list[TradingInstrumentReference]] = {}
    for instrument in instruments:
        for alias in _symbol_aliases(instrument.symbol):
            instruments_by_alias.setdefault(alias, []).append(instrument)
    query_symbols = sorted(instruments_by_alias)
    rows: list[dict[str, Any]] = []
    query_engines: set[str] = set()
    query_total_rows = 0
    for offset in range(0, len(query_symbols), 100):
        result = query_snapshot_data(
            db,
            snapshot_id=snapshot.id,
            settings=settings,
            symbols=query_symbols[offset : offset + 100],
            start=start_date,
            end=end_date,
            limit=max(snapshot.row_count, 1),
        )
        rows.extend(result.rows)
        query_engines.add(result.query_engine)
        query_total_rows += result.total_rows

    bars_by_identity: dict[tuple[str, date], SnapshotTradingDailyBar] = {}
    provider_codes = sorted(
        {str(row.get("provider_code", "")).strip() for row in rows} - {""}
    )
    provider_ids = {
        provider.code: provider.id
        for provider in db.scalars(
            select(DataProviderRecord).where(DataProviderRecord.code.in_(provider_codes))
        )
    }
    missing_provider_codes = sorted(set(provider_codes) - set(provider_ids))
    if missing_provider_codes:
        raise TradingDatasetReferenceError(
            "交易 Snapshot 引用了未登记的数据源："
            + "、".join(missing_provider_codes)
            + "。"
        )
    for row in rows:
        symbol = str(row.get("symbol", "")).strip().upper()
        market = str(row.get("market", "")).strip().upper()
        candidates = [
            candidate
            for candidate in instruments_by_alias.get(symbol, [])
            if market in _market_aliases(candidate.market)
        ]
        if len(candidates) != 1:
            raise TradingDatasetReferenceError(
                f"交易 Snapshot 行 {market}/{symbol} 无法唯一映射到永久证券标识。"
            )
        instrument = candidates[0]
        trade_date = _as_date(row["trade_date"])
        identity = (instrument.instrument_id, trade_date)
        if identity in bars_by_identity:
            raise TradingDatasetReferenceError("交易 Snapshot 存在重复的证券交易日记录。")
        bars_by_identity[identity] = SnapshotTradingDailyBar(
            id=f"dataset:{snapshot.id}:{instrument.instrument_id}:{trade_date.isoformat()}",
            instrument_id=instrument.instrument_id,
            provider_id=provider_ids[str(row["provider_code"])],
            trade_date=trade_date,
            open=Decimal(str(row["open"])),
            high=Decimal(str(row["high"])),
            low=Decimal(str(row["low"])),
            close=Decimal(str(row["close"])),
            volume=int(row["volume"]),
            amount=Decimal(str(row["amount"])),
        )

    bars = sorted(
        bars_by_identity.values(),
        key=lambda item: (item.instrument_id or "", item.trade_date, item.id),
    )
    return bars, {
        "snapshot_id": snapshot.id,
        "snapshot_manifest_sha256": snapshot.manifest_sha256,
        "query_engines": sorted(query_engines),
        "query_total_rows": query_total_rows,
        "loaded_row_count": len(bars),
        "loaded_instrument_ids": sorted(
            {bar.instrument_id for bar in bars if bar.instrument_id is not None}
        ),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }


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


def _validate_trading_snapshot(snapshot: DatasetSnapshot, *, as_of: date) -> None:
    if snapshot.product_code != "cn_a_daily_bars":
        raise TradingDatasetReferenceError("交易日线只能绑定 cn_a_daily_bars Snapshot。")
    if snapshot.status != "ready" or snapshot.quality_status != "passed":
        raise TradingDatasetReferenceError("交易只能绑定已就绪且通过质量门的数据 Snapshot。")
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or snapshot.effective_start > as_of
        or snapshot.effective_end < as_of
    ):
        raise TradingDatasetReferenceError(
            "production Snapshot 未覆盖交易决策日期，请先完成数据同步并重新发布。"
        )


def _symbol_aliases(symbol: str) -> list[str]:
    normalized = symbol.strip().upper()
    if normalized.endswith(".SS"):
        return [normalized, f"{normalized[:-3]}.SH"]
    if normalized.endswith(".SH"):
        return [normalized, f"{normalized[:-3]}.SS"]
    return [normalized]


def _market_aliases(market: str) -> set[str]:
    normalized = market.strip().upper()
    if normalized in {"CN", "CN_A"}:
        return {"CN", "CN_A"}
    return {normalized}


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")
