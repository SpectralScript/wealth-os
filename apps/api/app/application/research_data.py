from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.risk_data import (
    RiskAdjustmentFactorLike,
    RiskCorporateActionLike,
    RiskInstrumentReference,
    load_risk_adjustment_factors_from_snapshot,
    load_risk_corporate_actions_from_snapshot,
    risk_adjustment_factors_hash,
    risk_corporate_actions_hash,
)
from app.core.config import Settings
from app.models import (
    AdjustmentFactorRecord,
    CorporateAction,
    DatasetRelease,
    DatasetSnapshot,
)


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
    release: DatasetRelease | None = None
    snapshot: DatasetSnapshot | None = None
    selection_mode = "explicit_snapshot" if snapshot_id else "release_alias"

    if snapshot_id:
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise ResearchDatasetReferenceError("指定的数据 Snapshot 不存在。")
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_daily_bars",
                DatasetRelease.alias == release_alias,
                DatasetRelease.snapshot_id == snapshot.id,
            )
            .order_by(DatasetRelease.generation.desc())
        )
    else:
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_daily_bars",
                DatasetRelease.alias == release_alias,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is not None:
            snapshot = db.get(DatasetSnapshot, release.snapshot_id)

    if snapshot is None:
        return FrozenResearchDatasetReference(
            snapshot_id=None,
            release_id=None,
            release_alias=release_alias,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": "cn_a_daily_bars",
                "selection_mode": "legacy_fallback",
                "release_alias": release_alias,
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "symbols": symbols,
            },
        )

    _validate_research_snapshot(
        snapshot,
        start_date=start_date,
        end_date=end_date,
    )
    return FrozenResearchDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id if release is not None else None,
        release_alias=release.alias if release is not None else None,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id if release is not None else None,
            "release_alias": release.alias if release is not None else None,
            "release_generation": release.generation if release is not None else None,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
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
    release: DatasetRelease | None = None
    snapshot: DatasetSnapshot | None = None
    selection_mode = "explicit_snapshot" if snapshot_id else "release_alias"

    if snapshot_id:
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise ResearchDatasetReferenceError("指定的研究复权因子 Snapshot 不存在。")
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_adj_factors",
                DatasetRelease.alias == release_alias,
                DatasetRelease.snapshot_id == snapshot.id,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is None:
            raise ResearchDatasetReferenceError(
                "研究复权因子只能显式绑定已发布到指定 research Release 的 Snapshot。"
            )
    else:
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_adj_factors",
                DatasetRelease.alias == release_alias,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is not None:
            snapshot = db.get(DatasetSnapshot, release.snapshot_id)

    if snapshot is None:
        return FrozenResearchDatasetReference(
            snapshot_id=None,
            release_id=None,
            release_alias=release_alias,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": "cn_a_adj_factors",
                "selection_mode": "legacy_fallback",
                "release_alias": release_alias,
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "symbols": symbols,
            },
        )

    _validate_research_product_snapshot(
        snapshot,
        product_code="cn_a_adj_factors",
        start_date=start_date,
        end_date=end_date,
        label="研究复权因子",
    )
    assert release is not None
    return FrozenResearchDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_alias=release.alias,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_alias": release.alias,
            "release_generation": release.generation,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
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
    release: DatasetRelease | None = None
    snapshot: DatasetSnapshot | None = None
    selection_mode = "explicit_snapshot" if snapshot_id else "release_alias"

    if snapshot_id:
        snapshot = db.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise ResearchDatasetReferenceError("指定的研究公司行动 Snapshot 不存在。")
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_corporate_actions",
                DatasetRelease.alias == release_alias,
                DatasetRelease.snapshot_id == snapshot.id,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is None:
            raise ResearchDatasetReferenceError(
                "研究公司行动只能显式绑定已发布到指定 research Release 的 Snapshot。"
            )
    else:
        release = db.scalar(
            select(DatasetRelease)
            .where(
                DatasetRelease.product_code == "cn_a_corporate_actions",
                DatasetRelease.alias == release_alias,
            )
            .order_by(DatasetRelease.generation.desc())
        )
        if release is not None:
            snapshot = db.get(DatasetSnapshot, release.snapshot_id)

    if snapshot is None:
        return FrozenResearchDatasetReference(
            snapshot_id=None,
            release_id=None,
            release_alias=release_alias,
            read_mode="legacy_hot_projection",
            query_summary={
                "product_code": "cn_a_corporate_actions",
                "selection_mode": "legacy_fallback",
                "release_alias": release_alias,
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "symbols": symbols,
            },
        )

    _validate_research_product_snapshot(
        snapshot,
        product_code="cn_a_corporate_actions",
        start_date=start_date,
        end_date=end_date,
        label="研究公司行动",
    )
    assert release is not None
    return FrozenResearchDatasetReference(
        snapshot_id=snapshot.id,
        release_id=release.id,
        release_alias=release.alias,
        read_mode="dataset_snapshot",
        query_summary={
            "product_code": snapshot.product_code,
            "selection_mode": selection_mode,
            "snapshot_id": snapshot.id,
            "release_id": release.id,
            "release_alias": release.alias,
            "release_generation": release.generation,
            "snapshot_manifest_sha256": snapshot.manifest_sha256,
            "snapshot_quality_status": snapshot.quality_status,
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
    instrument_ids = [instrument.instrument_id for instrument in instruments]
    hot_factors = list(
        db.scalars(
            select(AdjustmentFactorRecord)
            .where(
                AdjustmentFactorRecord.instrument_id.in_(instrument_ids),
                AdjustmentFactorRecord.trade_date >= start_date,
                AdjustmentFactorRecord.trade_date <= end_date,
                AdjustmentFactorRecord.known_at <= known_at_lte,
            )
            .order_by(
                AdjustmentFactorRecord.instrument_id.asc(),
                AdjustmentFactorRecord.trade_date.asc(),
                AdjustmentFactorRecord.known_at.asc(),
                AdjustmentFactorRecord.ingested_at.asc(),
                AdjustmentFactorRecord.id.asc(),
            )
        )
    )
    hot_hash = risk_adjustment_factors_hash(hot_factors)
    if snapshot_id is None:
        return list(hot_factors), {
            "read_mode": "legacy_hot_projection",
            "dual_read_status": "not_applicable",
            "legacy_rows_sha256": hot_hash,
            "loaded_row_count": len(hot_factors),
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "known_at_lte": known_at_lte.isoformat(),
        }

    snapshot_factors, snapshot_evidence = load_risk_adjustment_factors_from_snapshot(
        db,
        snapshot_id=snapshot_id,
        instruments=instruments,
        start_date=start_date,
        end_date=end_date,
        known_at_lte=known_at_lte,
        settings=settings,
    )
    snapshot_hash = risk_adjustment_factors_hash(snapshot_factors)
    if snapshot_hash != hot_hash:
        raise ResearchDatasetReferenceError(
            "复权因子 Snapshot 与兼容热投影双读不一致，研究任务已停止；"
            "请重建热投影或重新发布 research Snapshot 后重试。"
        )
    return list(snapshot_factors), {
        **snapshot_evidence,
        "read_mode": "dataset_snapshot",
        "dual_read_status": "matched",
        "snapshot_rows_sha256": snapshot_hash,
        "legacy_rows_sha256": hot_hash,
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
    instrument_ids = [instrument.instrument_id for instrument in instruments]
    hot_actions = list(
        db.scalars(
            select(CorporateAction)
            .where(
                CorporateAction.instrument_id.in_(instrument_ids),
                CorporateAction.ex_date >= start_date,
                CorporateAction.ex_date <= end_date,
                CorporateAction.known_at <= known_at_lte,
            )
            .order_by(
                CorporateAction.instrument_id.asc(),
                CorporateAction.ex_date.asc(),
                CorporateAction.provider_code.asc(),
                CorporateAction.source_event_id.asc(),
                CorporateAction.known_at.asc(),
                CorporateAction.ingested_at.asc(),
                CorporateAction.source_hash.asc(),
            )
        )
    )
    hot_hash = risk_corporate_actions_hash(hot_actions)
    if snapshot_id is None:
        return list(hot_actions), {
            "read_mode": "legacy_hot_projection",
            "dual_read_status": "not_applicable",
            "legacy_rows_sha256": hot_hash,
            "loaded_row_count": len(hot_actions),
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "known_at_lte": known_at_lte.isoformat(),
        }

    snapshot_actions, snapshot_evidence = load_risk_corporate_actions_from_snapshot(
        db,
        snapshot_id=snapshot_id,
        instruments=instruments,
        start_date=start_date,
        end_date=end_date,
        known_at_lte=known_at_lte,
        settings=settings,
    )
    snapshot_hash = risk_corporate_actions_hash(snapshot_actions)
    if snapshot_hash != hot_hash:
        raise ResearchDatasetReferenceError(
            "公司行动 Snapshot 与兼容热投影双读不一致，研究事件回测已停止；"
            "请重建热投影或重新发布 research Snapshot 后重试。"
        )
    return list(snapshot_actions), {
        **snapshot_evidence,
        "read_mode": "dataset_snapshot",
        "dual_read_status": "matched",
        "snapshot_rows_sha256": snapshot_hash,
        "legacy_rows_sha256": hot_hash,
    }


def _validate_research_snapshot(
    snapshot: DatasetSnapshot,
    *,
    start_date: date,
    end_date: date,
) -> None:
    if snapshot.product_code != "cn_a_daily_bars":
        raise ResearchDatasetReferenceError("研究日线只能绑定 cn_a_daily_bars Snapshot。")
    if snapshot.status != "ready" or snapshot.quality_status != "passed":
        raise ResearchDatasetReferenceError("研究只能绑定已就绪且通过质量门的数据 Snapshot。")
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or snapshot.effective_start > start_date
        or snapshot.effective_end < end_date
    ):
        raise ResearchDatasetReferenceError(
            "所选数据 Snapshot 未完整覆盖研究日期范围，请先生成覆盖完整区间的 research Release。"
        )


def _validate_research_product_snapshot(
    snapshot: DatasetSnapshot,
    *,
    product_code: str,
    start_date: date,
    end_date: date,
    label: str,
) -> None:
    if snapshot.product_code != product_code:
        raise ResearchDatasetReferenceError(f"{label}绑定了错误的数据产品。")
    if snapshot.status != "ready" or snapshot.quality_status != "passed":
        raise ResearchDatasetReferenceError(f"{label}只能绑定已就绪且通过质量门的数据 Snapshot。")
    if (
        snapshot.effective_start is None
        or snapshot.effective_end is None
        or snapshot.effective_start > start_date
        or snapshot.effective_end < end_date
    ):
        raise ResearchDatasetReferenceError(
            f"{label} Snapshot 未完整覆盖研究日期范围，请先完成历史回补并重新发布。"
        )


def _optional_string(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]
