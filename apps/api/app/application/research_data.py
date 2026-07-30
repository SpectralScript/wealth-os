from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_consumers import ConsumerDataRequest, FrozenConsumerDataset
from app.application.risk_data import (
    RiskAdjustmentFactorLike,
    RiskCorporateActionLike,
    RiskInstrumentReference,
    SnapshotRiskAdjustmentFactor,
    SnapshotRiskCorporateAction,
)
from app.core.config import Settings
from app.domain.data import AssetKey, DataScope, Purpose, TimeRange, stable_hash
from app.infrastructure.data import (
    AssetReleaseModel,
    DataAssetModel,
    DatasetSnapshotModel,
)
from app.infrastructure.data.consumer_query_port import build_consumer_query_port


class ResearchDatasetReferenceError(ValueError):
    pass


@dataclass(frozen=True)
class FrozenResearchDatasetReference:
    snapshot_id: str | None
    release_id: str | None
    release_alias: str | None
    read_mode: str
    query_summary: dict[str, Any]


def freeze_research_job_dataset_reference(
    db: Session,
    *,
    payload: dict[str, object],
) -> dict[str, object]:
    frozen_payload = dict(payload)
    data_items = set(_string_list(payload.get("data_items")))
    if "cn_a_daily_bars" not in data_items:
        return frozen_payload

    reference = resolve_research_dataset_reference(
        db,
        snapshot_id=_optional_string(payload.get("dataset_snapshot_id")),
        release_alias=_optional_string(payload.get("dataset_release_alias")) or "research",
        start_date=date.fromisoformat(str(payload["start_date"])),
        end_date=date.fromisoformat(str(payload["end_date"])),
        symbols=[symbol.upper() for symbol in _string_list(payload.get("symbols"))],
    )
    adjustment_reference = resolve_research_adjustment_dataset_reference(
        db,
        snapshot_id=_optional_string(payload.get("adjustment_factor_dataset_snapshot_id")),
        release_alias=_optional_string(payload.get("adjustment_factor_dataset_release_alias"))
        or "research",
        start_date=date.fromisoformat(str(payload["start_date"])),
        end_date=date.fromisoformat(str(payload["end_date"])),
        symbols=[symbol.upper() for symbol in _string_list(payload.get("symbols"))],
    )
    query_summary = dict(reference.query_summary)
    query_summary["adjustment_factor_dataset"] = adjustment_reference.query_summary
    frozen_payload["dataset_snapshot_id"] = reference.snapshot_id
    frozen_payload["dataset_release_id"] = reference.release_id
    frozen_payload["dataset_release_alias"] = reference.release_alias
    frozen_payload["dataset_read_mode"] = reference.read_mode
    frozen_payload["dataset_query_summary"] = query_summary
    frozen_payload["adjustment_factor_dataset_snapshot_id"] = adjustment_reference.snapshot_id
    frozen_payload["adjustment_factor_dataset_release_id"] = adjustment_reference.release_id
    frozen_payload["adjustment_factor_dataset_release_alias"] = adjustment_reference.release_alias
    frozen_payload["adjustment_factor_dataset_read_mode"] = adjustment_reference.read_mode
    frozen_payload["adjustment_factor_dataset_query_summary"] = adjustment_reference.query_summary
    return frozen_payload


def resolve_research_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    release_alias: str,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenResearchDatasetReference:
    selection_mode = "explicit_snapshot" if snapshot_id else "release_alias"
    asset, snapshot, release = _resolve_research_asset(
        db,
        asset_key="cn_a_daily_bars",
        snapshot_id=snapshot_id,
        channel=release_alias,
        label="研究日线",
    )
    _validate_research_snapshot_coverage(
        snapshot,
        start_date=start_date,
        end_date=end_date,
        label="研究日线",
    )
    return FrozenResearchDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_alias=release.channel,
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


def resolve_research_adjustment_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    release_alias: str,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenResearchDatasetReference:
    selection_mode = "explicit_snapshot" if snapshot_id else "release_alias"
    asset, snapshot, release = _resolve_research_asset(
        db,
        asset_key="cn_a_adjustment_factors",
        snapshot_id=snapshot_id,
        channel=release_alias,
        label="研究复权因子",
    )
    _validate_research_snapshot_coverage(
        snapshot,
        start_date=start_date,
        end_date=end_date,
        label="研究复权因子",
    )
    return FrozenResearchDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_alias=release.channel,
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


def resolve_research_corporate_action_dataset_reference(
    db: Session,
    *,
    snapshot_id: str | None,
    release_alias: str,
    start_date: date,
    end_date: date,
    symbols: list[str],
) -> FrozenResearchDatasetReference:
    selection_mode = "explicit_snapshot" if snapshot_id else "release_alias"
    asset, snapshot, release = _resolve_research_asset(
        db,
        asset_key="cn_a_corporate_actions",
        snapshot_id=snapshot_id,
        channel=release_alias,
        label="研究公司行动",
    )
    _validate_research_snapshot_coverage(
        snapshot,
        start_date=start_date,
        end_date=end_date,
        label="研究公司行动",
    )
    return FrozenResearchDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_alias=release.channel,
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


def load_research_adjustment_factors(
    db: Session,
    *,
    snapshot_id: str | None,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
) -> tuple[list[RiskAdjustmentFactorLike], dict[str, Any]]:
    if snapshot_id is None:
        raise ResearchDatasetReferenceError("研究复权因子必须固定 Snapshot。")
    _, snapshot, release = _resolve_research_asset(
        db,
        asset_key="cn_a_adjustment_factors",
        snapshot_id=snapshot_id,
        channel="research",
        label="研究复权因子",
    )
    dataset = _query_research_dataset(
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
        selected_fields=(
            "instrument_id",
            "effective_date",
            "qfq_factor",
            "known_at",
            "ingested_at",
        ),
    )
    instruments_by_id = {item.instrument_id: item for item in instruments}
    provider_id = dataset.source_ids[0] if dataset.source_ids else "data-platform"
    factors: list[RiskAdjustmentFactorLike] = []
    for row in dataset.table.to_pylist():
        instrument_id = str(row["instrument_id"])
        instrument = instruments_by_id.get(instrument_id)
        if instrument is None:
            raise ResearchDatasetReferenceError(
                f"研究复权因子返回未请求的永久证券标识：{instrument_id}。"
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
    return factors, {
        "read_mode": "data_platform_release",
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


def load_research_corporate_actions(
    db: Session,
    *,
    snapshot_id: str | None,
    instruments: list[RiskInstrumentReference],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
) -> tuple[list[RiskCorporateActionLike], dict[str, Any]]:
    if snapshot_id is None:
        raise ResearchDatasetReferenceError("研究公司行动必须固定 Snapshot。")
    _, snapshot, release = _resolve_research_asset(
        db,
        asset_key="cn_a_corporate_actions",
        snapshot_id=snapshot_id,
        channel="research",
        label="研究公司行动",
    )
    dataset = _query_research_dataset(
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
    requested_ids = {item.instrument_id for item in instruments}
    actions: list[RiskCorporateActionLike] = []
    for row in dataset.table.to_pylist():
        instrument_id = str(row["instrument_id"])
        if instrument_id not in requested_ids:
            raise ResearchDatasetReferenceError(
                f"研究公司行动返回未请求的永久证券标识：{instrument_id}。"
            )
        action_id = str(row["action_id"])
        ex_date = _as_date(row["ex_date"])
        known_at = _as_datetime(row["known_at"])
        actions.append(
            SnapshotRiskCorporateAction(
                id=action_id,
                instrument_id=instrument_id,
                action_type=str(row["event_type"]),
                provider_code="data_platform",
                source_event_id=action_id,
                source_hash=stable_hash(
                    {
                        "snapshot_id": snapshot.id,
                        "action_id": action_id,
                        "known_at": known_at,
                    }
                ).value,
                ex_date=ex_date,
                record_date=_as_optional_date(row.get("record_date")),
                payable_date=_as_optional_date(row.get("pay_date")),
                effective_at=datetime.combine(ex_date, time.min, tzinfo=UTC),
                known_at=known_at,
                ingested_at=_as_datetime(row["ingested_at"]),
                status="confirmed",
                terms={
                    "cash_amount": row["cash_amount"],
                    "ratio": row["ratio"],
                },
            )
        )
    return actions, {
        "read_mode": "data_platform_release",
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


def _resolve_research_asset(
    db: Session,
    *,
    asset_key: str,
    snapshot_id: str | None,
    channel: str,
    label: str,
) -> tuple[DataAssetModel, DatasetSnapshotModel, AssetReleaseModel]:
    if channel != "research":
        raise ResearchDatasetReferenceError("研究消费者只能读取 research Release。")
    asset = db.scalar(select(DataAssetModel).where(DataAssetModel.asset_key == asset_key))
    if asset is None:
        raise ResearchDatasetReferenceError(f"{label}资产不存在。")
    statement = select(AssetReleaseModel).where(
        AssetReleaseModel.data_asset_id == asset.id,
        AssetReleaseModel.channel == channel,
    )
    if snapshot_id is not None:
        statement = statement.where(AssetReleaseModel.snapshot_id == snapshot_id)
    release = db.scalar(
        statement.order_by(
            AssetReleaseModel.generation.desc(),
            AssetReleaseModel.published_at.desc(),
        )
    )
    if release is None:
        raise ResearchDatasetReferenceError(f"{label}没有可用的 research Release。")
    snapshot = db.get(DatasetSnapshotModel, release.snapshot_id)
    if snapshot is None or snapshot.data_asset_id != asset.id:
        raise ResearchDatasetReferenceError(f"{label} Release 引用的 Snapshot 不存在。")
    if snapshot_id is not None and snapshot.id != snapshot_id:
        raise ResearchDatasetReferenceError(f"{label}没有发布指定 Snapshot。")
    return asset, snapshot, release


def _validate_research_snapshot_coverage(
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
        raise ResearchDatasetReferenceError(f"{label} Snapshot 未完整覆盖研究范围。")


def _query_research_dataset(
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
    selected_fields: tuple[str, ...],
    purpose: Purpose = Purpose.RESEARCH,
) -> FrozenConsumerDataset:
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
        decision_time=_aware_utc(decision_time),
        semantics={"query_mode": "point_in_time"},
        selected_fields=selected_fields,
    )
    try:
        return build_consumer_query_port(db, settings=settings).query(request)
    except Exception as exc:
        raise ResearchDatasetReferenceError(f"{input_name} 统一查询失败：{exc}") from exc


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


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


def _optional_string(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]
