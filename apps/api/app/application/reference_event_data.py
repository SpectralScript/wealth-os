from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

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


class ReferenceEventDatasetError(ValueError):
    """复权与公司行动资产无法形成可复现证据。"""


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
    del failure_context
    if start_date > end_date:
        raise ReferenceEventDatasetError("参考事件数据的开始日期不能晚于结束日期。")
    instrument_ids = sorted(instrument.instrument_id for instrument in instruments)
    symbols = sorted({instrument.symbol for instrument in instruments})
    risk_instruments = [
        RiskInstrumentReference(
            instrument_id=instrument.instrument_id,
            market=instrument.market,
            symbol=instrument.symbol,
        )
        for instrument in instruments
    ]
    try:
        factor_reference = resolve_risk_adjustment_dataset_reference(
            db,
            start_date=start_date,
            end_date=end_date,
            symbols=symbols,
        )
        action_reference = resolve_risk_corporate_action_dataset_reference(
            db,
            start_date=start_date,
            end_date=end_date,
            symbols=symbols,
        )
        if factor_reference.snapshot_id is None or action_reference.snapshot_id is None:
            raise ReferenceEventDatasetError(
                "复权因子与公司行动必须存在 production Release。"
            )
        factors, factor_query = load_risk_adjustment_factors_from_snapshot(
            db,
            snapshot_id=factor_reference.snapshot_id,
            instruments=risk_instruments,
            start_date=start_date,
            end_date=end_date,
            known_at_lte=known_at_lte,
            settings=settings,
        )
        actions, action_query = load_risk_corporate_actions_from_snapshot(
            db,
            snapshot_id=action_reference.snapshot_id,
            instruments=risk_instruments,
            start_date=start_date,
            end_date=end_date,
            known_at_lte=known_at_lte,
            settings=settings,
        )
    except RiskDatasetReferenceError as exc:
        raise ReferenceEventDatasetError(f"参考事件数据资产不可用：{exc}") from exc
    common = {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "known_at_lte": known_at_lte.isoformat(),
        "instrument_ids": instrument_ids,
        "read_mode": "data_platform_release",
    }
    return {
        "adjustment_factor_dataset": {
            **factor_reference.query_summary,
            **factor_query,
            **common,
            "rows_sha256": risk_adjustment_factors_hash(factors),
            "usage_role": adjustment_role,
        },
        "corporate_action_dataset": {
            **action_reference.query_summary,
            **action_query,
            **common,
            "rows_sha256": risk_corporate_actions_hash(actions),
            "usage_role": corporate_action_role,
        },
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
    if not isinstance(evidence, dict):
        raise ReferenceEventDatasetError("缺少复权与公司行动数据资产证据。")
    factor_evidence = evidence.get("adjustment_factor_dataset")
    action_evidence = evidence.get("corporate_action_dataset")
    if not isinstance(factor_evidence, dict) or not isinstance(action_evidence, dict):
        raise ReferenceEventDatasetError("复权与公司行动数据资产证据不完整。")
    try:
        start_date = date.fromisoformat(str(factor_evidence["start"]))
        end_date = date.fromisoformat(str(factor_evidence["end"]))
        known_at_lte = datetime.fromisoformat(str(factor_evidence["known_at_lte"]))
        adjustment_role = str(factor_evidence["usage_role"])
        corporate_action_role = str(action_evidence["usage_role"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ReferenceEventDatasetError("参考事件数据资产的冻结查询参数无效。") from exc
    if require_production and (
        factor_evidence.get("release_channel") != "production"
        or action_evidence.get("release_channel") != "production"
    ):
        raise ReferenceEventDatasetError("production 执行必须使用 production Release。")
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
            "release_generation",
            "manifest_hash",
            "rows_sha256",
            "instrument_ids",
            "usage_role",
        ):
            if frozen_item.get(field) != current_item.get(field):
                raise ReferenceEventDatasetError(
                    f"{label} production Release 或数据内容已变化，{failure_context}。"
                )
