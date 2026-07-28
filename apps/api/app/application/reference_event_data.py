from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.risk_data import (
    RiskDatasetReferenceError,
    RiskInstrumentReference,
    load_risk_adjustment_factors_from_snapshot,
    load_risk_corporate_actions_from_snapshot,
    resolve_risk_adjustment_dataset_reference,
    resolve_risk_corporate_action_dataset_reference,
    risk_adjustment_factors_hash,
    risk_corporate_actions_hash,
)
from app.core.config import Settings
from app.models import AdjustmentFactorRecord, CorporateAction


class ReferenceEventDatasetError(ValueError):
    """复权与公司行动数据产品无法形成可复现证据。"""


@dataclass(frozen=True)
class ReferenceEventInstrument:
    instrument_id: str
    market: str
    symbol: str


def freeze_reference_event_dataset_evidence(
    db: Session,
    *,
    instruments: list[ReferenceEventInstrument],
    start_date: date,
    end_date: date,
    known_at_lte: datetime,
    settings: Settings,
    adjustment_role: str,
    corporate_action_role: str,
    failure_context: str,
) -> dict[str, dict[str, Any]]:
    """冻结复权因子与公司行动 production Snapshot，并与热投影双读校验。"""

    if start_date > end_date:
        raise ReferenceEventDatasetError("参考事件数据的开始日期不能晚于结束日期。")
    instrument_ids = [instrument.instrument_id for instrument in instruments]
    symbols = sorted({instrument.symbol for instrument in instruments})
    risk_instruments = [
        RiskInstrumentReference(
            instrument_id=instrument.instrument_id,
            market=instrument.market,
            symbol=instrument.symbol,
        )
        for instrument in instruments
    ]
    legacy_factors = list(
        db.scalars(
            select(AdjustmentFactorRecord)
            .where(
                AdjustmentFactorRecord.instrument_id.in_(instrument_ids),
                AdjustmentFactorRecord.trade_date >= start_date,
                AdjustmentFactorRecord.trade_date <= end_date,
                AdjustmentFactorRecord.known_at <= known_at_lte,
            )
            .order_by(
                AdjustmentFactorRecord.instrument_id,
                AdjustmentFactorRecord.trade_date,
                AdjustmentFactorRecord.known_at,
                AdjustmentFactorRecord.id,
            )
        )
    )
    legacy_actions = list(
        db.scalars(
            select(CorporateAction)
            .where(
                CorporateAction.instrument_id.in_(instrument_ids),
                CorporateAction.ex_date >= start_date,
                CorporateAction.ex_date <= end_date,
                CorporateAction.known_at <= known_at_lte,
            )
            .order_by(
                CorporateAction.instrument_id,
                CorporateAction.ex_date,
                CorporateAction.provider_code,
                CorporateAction.source_event_id,
                CorporateAction.known_at,
                CorporateAction.source_hash,
            )
        )
    )
    try:
        factor_reference = resolve_risk_adjustment_dataset_reference(
            db,
            start_date=start_date,
            end_date=end_date,
            symbols=symbols,
        )
        factor_evidence = dict(factor_reference.query_summary)
        if factor_reference.snapshot_id is not None:
            snapshot_factors, query_evidence = load_risk_adjustment_factors_from_snapshot(
                db,
                snapshot_id=factor_reference.snapshot_id,
                instruments=risk_instruments,
                start_date=start_date,
                end_date=end_date,
                known_at_lte=known_at_lte,
                settings=settings,
            )
            snapshot_hash = risk_adjustment_factors_hash(snapshot_factors)
            legacy_hash = risk_adjustment_factors_hash(legacy_factors)
            if snapshot_hash != legacy_hash:
                raise ReferenceEventDatasetError(
                    f"复权因子 production Snapshot 与兼容热投影不一致，{failure_context}。"
                )
            factor_evidence.update(query_evidence)
            factor_evidence.update(
                {
                    "read_mode": "dataset_snapshot",
                    "dual_read_status": "matched",
                    "snapshot_rows_sha256": snapshot_hash,
                    "legacy_rows_sha256": legacy_hash,
                }
            )
        else:
            factor_evidence.update(
                {
                    "read_mode": "legacy_hot_projection",
                    "dual_read_status": "not_applicable",
                    "legacy_rows_sha256": risk_adjustment_factors_hash(legacy_factors),
                }
            )
        factor_evidence.update(
            {
                "known_at_lte": known_at_lte.isoformat(),
                "instrument_ids": sorted(instrument_ids),
                "usage_role": adjustment_role,
            }
        )

        action_reference = resolve_risk_corporate_action_dataset_reference(
            db,
            start_date=start_date,
            end_date=end_date,
            symbols=symbols,
        )
        action_evidence = dict(action_reference.query_summary)
        if action_reference.snapshot_id is not None:
            snapshot_actions, query_evidence = load_risk_corporate_actions_from_snapshot(
                db,
                snapshot_id=action_reference.snapshot_id,
                instruments=risk_instruments,
                start_date=start_date,
                end_date=end_date,
                known_at_lte=known_at_lte,
                settings=settings,
            )
            snapshot_hash = risk_corporate_actions_hash(snapshot_actions)
            legacy_hash = risk_corporate_actions_hash(legacy_actions)
            if snapshot_hash != legacy_hash:
                raise ReferenceEventDatasetError(
                    f"公司行动 production Snapshot 与兼容热投影不一致，{failure_context}。"
                )
            action_evidence.update(query_evidence)
            action_evidence.update(
                {
                    "read_mode": "dataset_snapshot",
                    "dual_read_status": "matched",
                    "snapshot_rows_sha256": snapshot_hash,
                    "legacy_rows_sha256": legacy_hash,
                }
            )
        else:
            action_evidence.update(
                {
                    "read_mode": "legacy_hot_projection",
                    "dual_read_status": "not_applicable",
                    "legacy_rows_sha256": risk_corporate_actions_hash(legacy_actions),
                }
            )
        action_evidence.update(
            {
                "known_at_lte": known_at_lte.isoformat(),
                "instrument_ids": sorted(instrument_ids),
                "usage_role": corporate_action_role,
            }
        )
    except RiskDatasetReferenceError as exc:
        raise ReferenceEventDatasetError(f"参考事件数据产品不可用：{exc}") from exc

    return {
        "adjustment_factor_dataset": factor_evidence,
        "corporate_action_dataset": action_evidence,
    }


def validate_reference_event_dataset_evidence(
    db: Session,
    *,
    instruments: list[ReferenceEventInstrument],
    evidence: object,
    settings: Settings,
    require_production: bool,
    failure_context: str,
) -> None:
    """重放冻结查询，确保 Release 未换代且 Snapshot/热投影仍一致。"""

    if not isinstance(evidence, dict):
        raise ReferenceEventDatasetError("缺少复权与公司行动数据产品证据。")
    factor_evidence = evidence.get("adjustment_factor_dataset")
    action_evidence = evidence.get("corporate_action_dataset")
    if not isinstance(factor_evidence, dict) or not isinstance(action_evidence, dict):
        raise ReferenceEventDatasetError("复权与公司行动数据产品证据不完整。")
    try:
        start_date = date.fromisoformat(str(factor_evidence["start"]))
        end_date = date.fromisoformat(str(factor_evidence["end"]))
        known_at_lte = datetime.fromisoformat(str(factor_evidence["known_at_lte"]))
        adjustment_role = str(factor_evidence["usage_role"])
        corporate_action_role = str(action_evidence["usage_role"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ReferenceEventDatasetError("参考事件数据产品的冻结查询参数无效。") from exc
    if (
        action_evidence.get("start") != start_date.isoformat()
        or action_evidence.get("end") != end_date.isoformat()
        or action_evidence.get("known_at_lte") != known_at_lte.isoformat()
    ):
        raise ReferenceEventDatasetError("复权与公司行动数据产品的冻结窗口不一致。")
    if require_production and (
        factor_evidence.get("read_mode") != "dataset_snapshot"
        or action_evidence.get("read_mode") != "dataset_snapshot"
    ):
        raise ReferenceEventDatasetError(
            "production 执行必须先冻结复权与公司行动 production Snapshot。"
        )

    current = freeze_reference_event_dataset_evidence(
        db,
        instruments=instruments,
        start_date=start_date,
        end_date=end_date,
        known_at_lte=known_at_lte,
        settings=settings,
        adjustment_role=adjustment_role,
        corporate_action_role=corporate_action_role,
        failure_context=failure_context,
    )
    for key, label in (
        ("adjustment_factor_dataset", "复权因子"),
        ("corporate_action_dataset", "公司行动"),
    ):
        frozen_item = evidence[key]
        current_item = current[key]
        assert isinstance(frozen_item, dict)
        for field in (
            "snapshot_id",
            "release_id",
            "read_mode",
            "snapshot_rows_sha256",
            "legacy_rows_sha256",
            "instrument_ids",
            "usage_role",
        ):
            if frozen_item.get(field) != current_item.get(field):
                raise ReferenceEventDatasetError(
                    f"{label} production Release 或数据内容已变化，{failure_context}。"
                )
