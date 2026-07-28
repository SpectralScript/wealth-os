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
from app.application.reference_event_data import (
    ReferenceEventDatasetError,
    ReferenceEventInstrument,
    freeze_reference_event_dataset_evidence,
)
from app.core.config import Settings
from app.models import DatasetRelease, DatasetSnapshot


class PerformanceDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenPerformanceDatasetReference:
    snapshot_id: str | None
    release_id: str | None
    read_mode: str
    query_start: date | None
    query_summary: dict[str, Any]


@dataclass(frozen=True)
class PerformanceInstrumentReference:
    instrument_id: str
    market: str
    symbol: str


class PerformanceDailyBarLike(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def instrument_id(self) -> str | None: ...

    @property
    def trade_date(self) -> date: ...

    @property
    def close(self) -> Decimal: ...


@dataclass(frozen=True)
class SnapshotPerformanceDailyBar:
    id: str
    instrument_id: str | None
    trade_date: date
    close: Decimal


def freeze_performance_reference_data_evidence(
    db: Session,
    *,
    instruments: list[PerformanceInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
) -> dict[str, dict[str, Any]]:
    """冻结绩效估值相关的复权与公司行动数据产品证据。

    绩效仍按原始收盘价加公司行动账本计算。本函数只验证并冻结上游
    production 数据产品，避免把复权因子或公司行动源事实重复计入收益。
    """

    try:
        evidence = freeze_reference_event_dataset_evidence(
            db,
            instruments=[
                ReferenceEventInstrument(
                    instrument_id=instrument.instrument_id,
                    market=instrument.market,
                    symbol=instrument.symbol,
                )
                for instrument in instruments
            ],
            start_date=start_date,
            end_date=end_date,
            known_at_lte=known_at_lte,
            settings=settings,
            adjustment_role="evidence_only_raw_close_policy",
            corporate_action_role="source_evidence_for_immutable_ledger",
            failure_context="绩效重建已失败关闭",
        )
    except ReferenceEventDatasetError as exc:
        raise PerformanceDatasetReferenceError(f"绩效参考数据产品不可用：{exc}") from exc
    evidence["adjustment_factor_dataset"]["valuation_role"] = "evidence_only_raw_close_policy"
    evidence["corporate_action_dataset"]["valuation_role"] = "source_evidence_for_immutable_ledger"
    return evidence


def resolve_performance_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    performance_date: date,
    symbols: list[str],
) -> FrozenPerformanceDatasetReference:
    release: DatasetRelease | None = None
    snapshot: DatasetSnapshot | None = None
    selection_mode = "explicit_snapshot" if snapshot_id else "production_release"

    if snapshot_id:
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise PerformanceDatasetReferenceError("指定的绩效数据 Snapshot 不存在。")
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
            raise PerformanceDatasetReferenceError(
                "绩效重建只能显式绑定已发布为 production 的数据 Snapshot。"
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
        return FrozenPerformanceDatasetReference(
            snapshot_id=None,
            release_id=None,
            read_mode="legacy_hot_projection",
            query_start=None,
            query_summary={
                "product_code": "cn_a_daily_bars",
                "selection_mode": "legacy_fallback",
                "release_alias": "production",
                "performance_date": performance_date.isoformat(),
                "symbols": symbols,
            },
        )

    _validate_performance_snapshot(snapshot, performance_date=performance_date)
    assert snapshot.effective_start is not None
    return FrozenPerformanceDatasetReference(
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
            "end": performance_date.isoformat(),
            "performance_date": performance_date.isoformat(),
            "symbols": symbols,
        },
    )


def load_performance_daily_bars_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[PerformanceInstrumentReference],
    start_date: date,
    end_date: date,
    settings: Settings,
) -> tuple[list[SnapshotPerformanceDailyBar], dict[str, Any]]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise PerformanceDatasetReferenceError("绩效重建绑定的数据 Snapshot 不存在。")
    if snapshot.product_code != "cn_a_daily_bars":
        raise PerformanceDatasetReferenceError("绩效收盘价只能从 cn_a_daily_bars Snapshot 读取。")

    instruments_by_alias: dict[str, list[PerformanceInstrumentReference]] = {}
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

    bars_by_identity: dict[tuple[str, date], SnapshotPerformanceDailyBar] = {}
    for row in rows:
        symbol = str(row.get("symbol", "")).strip().upper()
        market = str(row.get("market", "")).strip().upper()
        candidates = [
            candidate
            for candidate in instruments_by_alias.get(symbol, [])
            if market in _market_aliases(candidate.market)
        ]
        if len(candidates) != 1:
            raise PerformanceDatasetReferenceError(
                f"绩效 Snapshot 行 {market}/{symbol} 无法唯一映射到永久证券标识。"
            )
        instrument = candidates[0]
        trade_date = _as_date(row["trade_date"])
        identity = (instrument.instrument_id, trade_date)
        if identity in bars_by_identity:
            raise PerformanceDatasetReferenceError("绩效 Snapshot 存在重复的证券交易日记录。")
        bars_by_identity[identity] = SnapshotPerformanceDailyBar(
            id=f"dataset:{snapshot.id}:{instrument.instrument_id}:{trade_date.isoformat()}",
            instrument_id=instrument.instrument_id,
            trade_date=trade_date,
            close=Decimal(str(row["close"])),
        )

    bars = sorted(
        bars_by_identity.values(),
        key=lambda item: (item.instrument_id or "", item.trade_date),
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


def select_performance_price_bars(
    rows: Sequence[PerformanceDailyBarLike],
    *,
    instrument_ids: list[str],
    performance_date: date,
) -> dict[str, list[PerformanceDailyBarLike]]:
    selected: dict[str, list[PerformanceDailyBarLike]] = {}
    for instrument_id in instrument_ids:
        candidates = sorted(
            (
                row
                for row in rows
                if row.instrument_id == instrument_id and row.trade_date <= performance_date
            ),
            key=lambda row: (row.trade_date, row.id),
            reverse=True,
        )
        selected[instrument_id] = candidates[:2]
    return selected


def performance_price_bars_hash(
    rows_by_instrument: dict[str, list[PerformanceDailyBarLike]],
) -> str:
    payload = [
        {
            "instrument_id": instrument_id,
            "trade_date": row.trade_date.isoformat(),
            "close": format(row.close.normalize(), "f"),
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


def _validate_performance_snapshot(
    snapshot: DatasetSnapshot,
    *,
    performance_date: date,
) -> None:
    if snapshot.product_code != "cn_a_daily_bars":
        raise PerformanceDatasetReferenceError("绩效日线只能绑定 cn_a_daily_bars Snapshot。")
    if snapshot.status != "ready" or snapshot.quality_status != "passed":
        raise PerformanceDatasetReferenceError(
            "绩效重建只能绑定已就绪且通过质量门的数据 Snapshot。"
        )
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or snapshot.effective_end < performance_date
        or snapshot.effective_start > performance_date
    ):
        raise PerformanceDatasetReferenceError(
            "production Snapshot 未覆盖绩效日期，请先完成历史回补并重新发布。"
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
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))
