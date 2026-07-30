from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_consumers import ConsumerDataRequest, FrozenConsumerDataset
from app.core.config import Settings
from app.core.time import now_china
from app.domain.data import AssetKey, DataScope, Purpose, TimeRange, stable_hash
from app.infrastructure.data import (
    AssetReleaseModel,
    DataAssetModel,
    DatasetSnapshotModel,
)
from app.infrastructure.data.consumer_query_port import build_consumer_query_port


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
        read_mode="data_platform_release",
        query_summary={
            "asset_key": asset.asset_key,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_channel": release.channel,
            "release_generation": release.generation,
            "manifest_hash": snapshot.manifest_hash,
            "degraded": snapshot.degraded,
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
        read_mode="data_platform_release",
        query_summary={
            "asset_key": asset.asset_key,
            "selection_mode": "production_release",
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_channel": release.channel,
            "release_generation": release.generation,
            "manifest_hash": snapshot.manifest_hash,
            "degraded": snapshot.degraded,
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
        read_mode="data_platform_release",
        query_summary={
            "asset_key": asset.asset_key,
            "selection_mode": "production_release",
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_channel": release.channel,
            "release_generation": release.generation,
            "manifest_hash": snapshot.manifest_hash,
            "degraded": snapshot.degraded,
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
    purpose: Purpose = Purpose.RISK,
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
            volume=int(row["volume"]),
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
    purpose: Purpose = Purpose.RISK,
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
    purpose: Purpose = Purpose.RISK,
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
) -> tuple[DataAssetModel, DatasetSnapshotModel, AssetReleaseModel]:
    asset = db.scalar(select(DataAssetModel).where(DataAssetModel.asset_key == asset_key))
    if asset is None:
        raise RiskDatasetReferenceError(f"{label}资产不存在。")
    if snapshot_id is None:
        release = db.scalar(
            select(AssetReleaseModel)
            .where(
                AssetReleaseModel.data_asset_id == asset.id,
                AssetReleaseModel.channel == "production",
            )
            .order_by(
                AssetReleaseModel.generation.desc(),
                AssetReleaseModel.published_at.desc(),
            )
        )
    else:
        release = db.scalar(
            select(AssetReleaseModel)
            .where(
                AssetReleaseModel.data_asset_id == asset.id,
                AssetReleaseModel.snapshot_id == snapshot_id,
                AssetReleaseModel.channel == "production",
            )
            .order_by(AssetReleaseModel.generation.desc())
        )
    if release is None:
        raise RiskDatasetReferenceError(f"{label}没有可用的 production Release。")
    snapshot = db.get(DatasetSnapshotModel, release.snapshot_id)
    if snapshot is None or snapshot.data_asset_id != asset.id:
        raise RiskDatasetReferenceError(f"{label} Release 引用的 Snapshot 不存在。")
    if snapshot_id is not None and snapshot.id != snapshot_id:
        raise RiskDatasetReferenceError(f"{label}没有发布指定 Snapshot。")
    if snapshot.degraded:
        raise RiskDatasetReferenceError(f"{label}禁止使用 degraded Snapshot。")
    return asset, snapshot, release


def _validate_snapshot_coverage(
    snapshot: DatasetSnapshotModel,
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
    snapshot: DatasetSnapshotModel,
    release: AssetReleaseModel,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    decision_time: datetime,
    purpose: Purpose,
    selected_fields: tuple[str, ...],
) -> FrozenConsumerDataset:
    aware_decision_time = _aware_utc(decision_time)
    request = ConsumerDataRequest(
        input_name=input_name,
        asset_key=AssetKey(asset_key),
        snapshot_id=snapshot.id,
        release_id=release.id,
        purpose=purpose,
        scope=DataScope(
            time_range=TimeRange(
                start=datetime.combine(start_date, time.min, tzinfo=UTC),
                end=datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC),
            ),
            entity_ids=tuple(sorted(item.instrument_id for item in instruments)),
        ),
        decision_time=aware_decision_time,
        semantics={"query_mode": "point_in_time"},
        selected_fields=selected_fields,
    )
    try:
        return build_consumer_query_port(db, settings=settings).query(request)
    except Exception as exc:
        raise RiskDatasetReferenceError(f"{input_name} 统一查询失败：{exc}") from exc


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
