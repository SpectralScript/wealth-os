from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.application.quant_gateway import (
    QuantCanonicalDataReadRequest,
    QuantDataCatalogRequest,
    QuantGatewayError,
)
from app.application.quant_purpose import QuantPurpose
from app.core.canonical import stable_hash
from app.core.config import Settings
from app.core.time import now_china
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway


class RiskDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenRiskDatasetReference:
    snapshot_id: str | None
    release_id: str | None
    read_mode: str
    query_summary: dict[str, Any]


@dataclass(frozen=True)
class RiskInstrumentReference:
    instrument_id: str
    market: str
    symbol: str


class RiskDailyBarLike(Protocol):
    id: str
    provider_id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


class RiskAdjustmentFactorLike(Protocol):
    id: str
    provider_id: str
    instrument_id: str | None
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str
    known_at: datetime


class RiskCorporateActionLike(Protocol):
    id: str
    instrument_id: str
    action_type: str
    provider_code: str
    source_event_id: str
    source_hash: str
    ex_date: date
    record_date: date | None
    payable_date: date | None
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    status: str
    terms: dict[str, object]


@dataclass
class SnapshotRiskDailyBar:
    id: str
    provider_id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal


@dataclass
class SnapshotRiskAdjustmentFactor:
    id: str
    provider_id: str
    instrument_id: str | None
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str
    known_at: datetime


@dataclass
class SnapshotRiskCorporateAction:
    id: str
    instrument_id: str
    action_type: str
    provider_code: str
    source_event_id: str
    source_hash: str
    ex_date: date
    record_date: date | None
    payable_date: date | None
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    status: str
    terms: dict[str, object]


@dataclass(frozen=True)
class _QuantAsset:
    asset_key: str


@dataclass(frozen=True)
class _QuantSnapshot:
    id: str
    manifest_hash: str
    degraded: bool
    effective_start: datetime
    effective_end: datetime


@dataclass(frozen=True)
class _QuantRelease:
    id: str
    channel: str = "canonical"
    generation: int = 1


@dataclass(frozen=True)
class _QuantReceipt:
    id: str
    receipt_hash: str
    result_hash: str


@dataclass(frozen=True)
class _QuantTable:
    rows: tuple[dict[str, object], ...]

    def to_pylist(self) -> list[dict[str, object]]:
        return [dict(row) for row in self.rows]


@dataclass(frozen=True)
class _QuantDataset:
    table: _QuantTable
    receipt: _QuantReceipt
    source_ids: tuple[str, ...] = ("wealth_quant",)


def resolve_risk_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenRiskDatasetReference:
    selection_mode = "explicit_snapshot" if snapshot_id else "production_release"
    asset, snapshot, release = _resolve_asset_version(
        db,
        asset_key="cn_a_daily_bars",
        snapshot_id=snapshot_id,
        label="风险日线",
    )
    _validate_snapshot_coverage(
        snapshot,
        start_date=start_date,
        end_date=end_date,
        label="风险日线",
    )
    return FrozenRiskDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        read_mode="wealth_quant_snapshot",
        query_summary={
            "asset_key": asset.asset_key,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "authority": "wealth_quant",
            "release_channel": release.channel,
            "release_generation": release.generation,
            "manifest_hash": snapshot.manifest_hash,
            "degraded": snapshot.degraded,
            "snapshot_effective_start": _aware_utc(snapshot.effective_start).date().isoformat(),
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "symbols": symbols,
        },
    )


def resolve_risk_adjustment_dataset_reference(
    db: Session,
    *,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenRiskDatasetReference:
    asset, snapshot, release = _resolve_asset_version(
        db,
        asset_key="cn_a_adjustment_factors",
        snapshot_id=None,
        label="风险复权因子",
    )
    _validate_snapshot_coverage(
        snapshot,
        start_date=start_date,
        end_date=end_date,
        label="风险复权因子",
    )
    return FrozenRiskDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        read_mode="wealth_quant_snapshot",
        query_summary={
            "asset_key": asset.asset_key,
            "selection_mode": "production_release",
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "authority": "wealth_quant",
            "release_channel": release.channel,
            "release_generation": release.generation,
            "manifest_hash": snapshot.manifest_hash,
            "degraded": snapshot.degraded,
            "snapshot_effective_start": _aware_utc(snapshot.effective_start).date().isoformat(),
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "symbols": symbols,
        },
    )


def resolve_risk_corporate_action_dataset_reference(
    db: Session,
    *,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenRiskDatasetReference:
    asset, snapshot, release = _resolve_asset_version(
        db,
        asset_key="cn_a_corporate_actions",
        snapshot_id=None,
        label="风险公司行动",
    )
    _validate_snapshot_coverage(
        snapshot,
        start_date=start_date,
        end_date=end_date,
        label="风险公司行动",
    )
    return FrozenRiskDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        read_mode="wealth_quant_snapshot",
        query_summary={
            "asset_key": asset.asset_key,
            "selection_mode": "production_release",
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "authority": "wealth_quant",
            "release_channel": release.channel,
            "release_generation": release.generation,
            "manifest_hash": snapshot.manifest_hash,
            "degraded": snapshot.degraded,
            "snapshot_effective_start": _aware_utc(snapshot.effective_start).date().isoformat(),
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "symbols": symbols,
        },
    )


def load_risk_daily_bars_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    settings: Settings,
    purpose: QuantPurpose = QuantPurpose.RISK,
) -> tuple[list[SnapshotRiskDailyBar], dict[str, Any]]:
    _, snapshot, release = _resolve_asset_version(
        db,
        asset_key="cn_a_daily_bars",
        snapshot_id=snapshot_id,
        label="风险日线",
    )
    dataset = _query_dataset(
        db,
        settings=settings,
        input_name="daily_bars",
        asset_key="cn_a_daily_bars",
        snapshot=snapshot,
        release=release,
        instruments=instruments,
        start_date=start_date,
        end_date=end_date,
        decision_time=now_china(),
        purpose=purpose,
        selected_fields=(
            "instrument_id",
            "trade_date",
            "known_at",
            "ingested_at",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "amount",
        ),
    )
    rows = dataset.table.to_pylist()
    instruments_by_id = {item.instrument_id: item for item in instruments}
    provider_id = dataset.source_ids[0] if dataset.source_ids else "data-platform"
    bars_by_identity: dict[tuple[str, date], SnapshotRiskDailyBar] = {}
    for row in rows:
        instrument_id = str(row["instrument_id"])
        instrument = instruments_by_id.get(instrument_id)
        if instrument is None:
            raise RiskDatasetReferenceError(
                f"风险日线返回未请求的永久证券标识：{instrument_id}。"
            )
        trade_date = _as_date(row["trade_date"])
        bar = SnapshotRiskDailyBar(
            id=f"snapshot:{snapshot.id}:{instrument.instrument_id}:{trade_date.isoformat()}",
            provider_id=provider_id,
            instrument_id=instrument.instrument_id,
            market=instrument.market,
            symbol=instrument.symbol,
            trade_date=trade_date,
            open=Decimal(str(row["open"])),
            high=Decimal(str(row["high"])),
            low=Decimal(str(row["low"])),
            close=Decimal(str(row["close"])),
            volume=int(str(row["volume"])),
            amount=Decimal(str(row["amount"])),
        )
        identity = (instrument.instrument_id, trade_date)
        if identity in bars_by_identity:
            raise RiskDatasetReferenceError("风险 Snapshot 存在重复的证券交易日记录。")
        bars_by_identity[identity] = bar

    bars = sorted(
        bars_by_identity.values(),
        key=lambda item: (item.instrument_id or "", item.trade_date),
    )
    return bars, {
        "snapshot_id": snapshot.id,
        "release_id": release.id,
        "manifest_hash": snapshot.manifest_hash,
        "query_receipt_id": dataset.receipt.id,
        "query_receipt_hash": dataset.receipt.receipt_hash,
        "result_hash": dataset.receipt.result_hash,
        "loaded_row_count": len(bars),
        "loaded_instrument_ids": sorted(
            {bar.instrument_id for bar in bars if bar.instrument_id is not None}
        ),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }


def load_risk_adjustment_factors_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
    purpose: QuantPurpose = QuantPurpose.RISK,
) -> tuple[list[SnapshotRiskAdjustmentFactor], dict[str, Any]]:
    _, snapshot, release = _resolve_asset_version(
        db,
        asset_key="cn_a_adjustment_factors",
        snapshot_id=snapshot_id,
        label="风险复权因子",
    )
    dataset = _query_dataset(
        db,
        settings=settings,
        input_name="adjustment_factors",
        asset_key="cn_a_adjustment_factors",
        snapshot=snapshot,
        release=release,
        instruments=instruments,
        start_date=start_date,
        end_date=end_date,
        decision_time=known_at_lte,
        purpose=purpose,
        selected_fields=(
            "instrument_id",
            "effective_date",
            "qfq_factor",
            "known_at",
            "ingested_at",
        ),
    )
    rows = dataset.table.to_pylist()
    instruments_by_id = {item.instrument_id: item for item in instruments}
    provider_id = dataset.source_ids[0] if dataset.source_ids else "data-platform"
    factors: list[SnapshotRiskAdjustmentFactor] = []
    for row in rows:
        instrument_id = str(row["instrument_id"])
        instrument = instruments_by_id.get(instrument_id)
        if instrument is None:
            raise RiskDatasetReferenceError(
                f"复权因子返回未请求的永久证券标识：{instrument_id}。"
            )
        effective_date = _as_date(row["effective_date"])
        source_hash = stable_hash(
            {
                "snapshot_id": snapshot.id,
                "instrument_id": instrument_id,
                "effective_date": effective_date,
                "qfq_factor": row["qfq_factor"],
                "known_at": row["known_at"],
            }
        ).value
        factors.append(
            SnapshotRiskAdjustmentFactor(
                id=f"snapshot:{snapshot.id}:{instrument_id}:{effective_date.isoformat()}",
                provider_id=provider_id,
                instrument_id=instrument_id,
                symbol=instrument.symbol,
                trade_date=effective_date,
                adj_factor=Decimal(str(row["qfq_factor"])),
                source_hash=source_hash,
                known_at=_as_datetime(row["known_at"]),
            )
        )
    factors.sort(
        key=lambda item: (
            item.instrument_id or "",
            item.trade_date,
            item.provider_id,
            item.known_at,
            item.source_hash,
        )
    )
    return factors, {
        "snapshot_id": snapshot.id,
        "release_id": release.id,
        "manifest_hash": snapshot.manifest_hash,
        "query_receipt_id": dataset.receipt.id,
        "query_receipt_hash": dataset.receipt.receipt_hash,
        "result_hash": dataset.receipt.result_hash,
        "loaded_row_count": len(factors),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "known_at_lte": known_at_lte.isoformat(),
    }


def load_risk_corporate_actions_from_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
    purpose: QuantPurpose = QuantPurpose.RISK,
) -> tuple[list[SnapshotRiskCorporateAction], dict[str, Any]]:
    _, snapshot, release = _resolve_asset_version(
        db,
        asset_key="cn_a_corporate_actions",
        snapshot_id=snapshot_id,
        label="风险公司行动",
    )
    dataset = _query_dataset(
        db,
        settings=settings,
        input_name="corporate_actions",
        asset_key="cn_a_corporate_actions",
        snapshot=snapshot,
        release=release,
        instruments=instruments,
        start_date=start_date,
        end_date=end_date,
        decision_time=known_at_lte,
        purpose=purpose,
        selected_fields=(
            "action_id",
            "instrument_id",
            "event_type",
            "ex_date",
            "record_date",
            "pay_date",
            "cash_amount",
            "ratio",
            "known_at",
            "ingested_at",
        ),
    )
    rows = dataset.table.to_pylist()
    instruments_by_id = {item.instrument_id: item for item in instruments}
    actions: list[SnapshotRiskCorporateAction] = []
    for row in rows:
        instrument_id = str(row["instrument_id"])
        if instrument_id not in instruments_by_id:
            raise RiskDatasetReferenceError(
                f"公司行动返回未请求的永久证券标识：{instrument_id}。"
            )
        action_id = str(row["action_id"])
        known_at = _as_datetime(row["known_at"])
        ingested_at = _as_datetime(row["ingested_at"])
        ex_date = _as_date(row["ex_date"])
        source_hash = stable_hash(
            {
                "snapshot_id": snapshot.id,
                "action_id": action_id,
                "known_at": known_at,
            }
        ).value
        actions.append(
            SnapshotRiskCorporateAction(
                id=action_id,
                instrument_id=instrument_id,
                action_type=str(row["event_type"]),
                provider_code="data_platform",
                source_event_id=action_id,
                source_hash=source_hash,
                ex_date=ex_date,
                record_date=_as_optional_date(row.get("record_date")),
                payable_date=_as_optional_date(row.get("pay_date")),
                effective_at=datetime.combine(ex_date, time.min, tzinfo=UTC),
                known_at=known_at,
                ingested_at=ingested_at,
                status="confirmed",
                terms={
                    "cash_amount": row["cash_amount"],
                    "ratio": row["ratio"],
                },
            )
        )
    actions.sort(
        key=lambda item: (
            item.instrument_id,
            item.ex_date,
            item.provider_code,
            item.source_event_id,
            item.known_at,
            item.source_hash,
        )
    )
    return actions, {
        "snapshot_id": snapshot.id,
        "release_id": release.id,
        "manifest_hash": snapshot.manifest_hash,
        "query_receipt_id": dataset.receipt.id,
        "query_receipt_hash": dataset.receipt.receipt_hash,
        "result_hash": dataset.receipt.result_hash,
        "loaded_row_count": len(actions),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "known_at_lte": known_at_lte.isoformat(),
    }


def risk_daily_bars_hash(rows: Sequence[RiskDailyBarLike]) -> str:
    payload = [
        {
            "instrument_id": row.instrument_id,
            "trade_date": row.trade_date.isoformat(),
            "open": str(row.open),
            "high": str(row.high),
            "low": str(row.low),
            "close": str(row.close),
            "volume": row.volume,
            "amount": str(row.amount),
        }
        for row in sorted(
            rows,
            key=lambda item: (item.instrument_id or "", item.trade_date),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def risk_adjustment_factors_hash(
    rows: Sequence[RiskAdjustmentFactorLike],
) -> str:
    payload = [
        {
            "provider_id": row.provider_id,
            "instrument_id": row.instrument_id,
            "symbol": row.symbol,
            "trade_date": row.trade_date.isoformat(),
            "adj_factor": str(row.adj_factor),
            "source_hash": row.source_hash,
            "known_at": row.known_at.replace(tzinfo=None).isoformat(),
        }
        for row in sorted(
            rows,
            key=lambda item: (
                item.instrument_id or "",
                item.trade_date,
                item.provider_id,
                item.known_at,
                item.source_hash,
            ),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def risk_corporate_actions_hash(
    rows: Sequence[RiskCorporateActionLike],
) -> str:
    payload = [
        {
            "instrument_id": row.instrument_id,
            "action_type": row.action_type,
            "provider_code": row.provider_code,
            "source_event_id": row.source_event_id,
            "source_hash": row.source_hash,
            "ex_date": row.ex_date.isoformat(),
            "record_date": row.record_date.isoformat() if row.record_date else None,
            "payable_date": row.payable_date.isoformat() if row.payable_date else None,
            "effective_at": row.effective_at.replace(tzinfo=None).isoformat(),
            "known_at": row.known_at.replace(tzinfo=None).isoformat(),
            "ingested_at": row.ingested_at.replace(tzinfo=None).isoformat(),
            "status": row.status,
            "terms": row.terms,
        }
        for row in sorted(
            rows,
            key=lambda item: (
                item.instrument_id,
                item.ex_date,
                item.provider_code,
                item.source_event_id,
                item.known_at,
                item.source_hash,
            ),
        )
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _resolve_asset_version(
    db: Session,
    *,
    asset_key: str,
    snapshot_id: str | None,
    label: str,
) -> tuple[_QuantAsset, _QuantSnapshot, _QuantRelease]:
    del db
    try:
        entries = get_quant_gateway().list_data_snapshots(
            QuantDataCatalogRequest(
                asset_key=asset_key,
                include_quarantine=False,
                limit=100,
            )
        )
    except QuantGatewayError as exc:
        raise RiskDatasetReferenceError(f"{label} WealthQuant 目录读取失败：{exc}") from exc
    selected = next(
        (
            item
            for item in entries
            if item.disposition == "canonical"
            and item.quality_status == "pass"
            and (snapshot_id is None or item.identity.snapshot_id == snapshot_id)
        ),
        None,
    )
    if selected is None:
        raise RiskDatasetReferenceError(f"{label}没有质量通过的 canonical Snapshot。")
    effective_start = min(
        (partition.effective_start for partition in selected.partitions),
        default=selected.as_of,
    )
    effective_end = max(
        (partition.effective_end for partition in selected.partitions),
        default=selected.as_of,
    )
    asset = _QuantAsset(asset_key=selected.identity.asset_key)
    snapshot = _QuantSnapshot(
        id=selected.identity.snapshot_id,
        manifest_hash=selected.identity.manifest_hash,
        degraded=False,
        effective_start=effective_start,
        effective_end=effective_end,
    )
    release = _QuantRelease(id=selected.identity.manifest_hash)
    return asset, snapshot, release


def _validate_snapshot_coverage(
    snapshot: _QuantSnapshot,
    *,
    start_date: date,
    end_date: date,
    label: str,
) -> None:
    required_start = datetime.combine(start_date, time.min, tzinfo=UTC)
    required_end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
    effective_start = _aware_utc(snapshot.effective_start)
    effective_end = _aware_utc(snapshot.effective_end)
    if effective_start > required_start or effective_end < required_end:
        raise RiskDatasetReferenceError(f"{label} Snapshot 未完整覆盖请求范围。")


def _query_dataset(
    db: Session,
    *,
    settings: Settings,
    input_name: str,
    asset_key: str,
    snapshot: _QuantSnapshot,
    release: _QuantRelease,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    decision_time: datetime,
    purpose: QuantPurpose,
    selected_fields: tuple[str, ...],
) -> _QuantDataset:
    aware_decision_time = _aware_utc(decision_time)
    del db, settings, release, purpose
    try:
        result = get_quant_gateway().read_canonical_data(
            QuantCanonicalDataReadRequest(
                asset_key=asset_key,
                columns=selected_fields,
                effective_start=datetime.combine(start_date, time.min, tzinfo=UTC),
                effective_end=datetime.combine(
                    end_date + timedelta(days=1), time.min, tzinfo=UTC
                ),
                known_at_lte=aware_decision_time,
            )
        )
    except QuantGatewayError as exc:
        raise RiskDatasetReferenceError(
            f"{input_name} WealthQuant 有界读取失败：{exc}"
        ) from exc
    if result.snapshot.identity.snapshot_id != snapshot.id:
        raise RiskDatasetReferenceError(
            f"{input_name} canonical Snapshot 已更新，请重新冻结引用。"
        )
    requested_ids = {item.instrument_id for item in instruments}
    rows = tuple(dict(row) for row in result.rows)
    unexpected = sorted(
        {
            str(row["instrument_id"])
            for row in rows
            if "instrument_id" in row and str(row["instrument_id"]) not in requested_ids
        }
    )
    if unexpected:
        raise RiskDatasetReferenceError(
            f"{input_name} 返回未请求的永久证券标识：{','.join(unexpected)}。"
        )
    result_hash = stable_hash(rows).value
    return _QuantDataset(
        table=_QuantTable(rows),
        receipt=_QuantReceipt(
            id=f"wealth-quant:{snapshot.id}:{result_hash[:16]}",
            receipt_hash=result_hash,
            result_hash=result_hash,
        ),
    )


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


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


def _as_optional_date(value: object) -> date | None:
    if value in (None, ""):
        return None
    return _as_date(value)


def _as_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))
