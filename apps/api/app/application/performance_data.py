from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.application.reference_event_data import (
    ReferenceEventDatasetError,
    ReferenceEventInstrument,
    freeze_reference_event_dataset_evidence,
)
from app.application.risk_data import (
    RiskInstrumentReference,
    load_risk_daily_bars_from_snapshot,
    resolve_risk_dataset_reference,
)
from app.core.config import Settings
from app.domain.data import Purpose
from app.infrastructure.data import DatasetSnapshotModel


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
    selection_mode = "explicit_snapshot" if snapshot_id else "production_release"
    try:
        reference = resolve_risk_dataset_reference(
            db,
            snapshot_id=snapshot_id,
            start_date=performance_date,
            end_date=performance_date,
            symbols=symbols,
        )
    except ValueError as exc:
        raise PerformanceDatasetReferenceError(str(exc)) from exc
    assert reference.snapshot_id is not None
    snapshot = db.get(DatasetSnapshotModel, reference.snapshot_id)
    if snapshot is None:
        raise PerformanceDatasetReferenceError("绩效 Snapshot 不存在。")
    return FrozenPerformanceDatasetReference(
        snapshot_id=snapshot.id,
        release_id=reference.release_id,
        read_mode="data_platform_release",
        query_start=_as_date(snapshot.effective_start),
        query_summary={
            **reference.query_summary,
            "selection_mode": selection_mode,
            "start": _as_date(snapshot.effective_start).isoformat(),
            "end": performance_date.isoformat(),
            "performance_date": performance_date.isoformat(),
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
            purpose=Purpose.PERFORMANCE,
        )
    except ValueError as exc:
        raise PerformanceDatasetReferenceError(str(exc)) from exc
    bars = sorted(
        (
            SnapshotPerformanceDailyBar(
                id=row.id,
                instrument_id=row.instrument_id,
                trade_date=row.trade_date,
                close=row.close,
            )
            for row in rows
        ),
        key=lambda item: (item.instrument_id or "", item.trade_date),
    )
    return bars, evidence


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


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.astimezone(UTC).date() if value.tzinfo else value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))
