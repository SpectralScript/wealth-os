"""数据准备的来源准入、运行登记与结果授权；技术事实继续由量化库持有。"""

from __future__ import annotations

import json
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionForbiddenError, ExecutionRecord
from app.models import AuditLog, User
from app.models.fixed_data import FixedDataAccessReference
from app.models.source_control import SourceControlConnection


class PreparationAccessConflictError(ValueError):
    """已有精确版本授权与本次共享意图不同。"""


def preparation_options(db: Session, user: User) -> dict[str, Any]:
    allowed = user.is_active and bool({r.code for r in user.roles} & {"admin", "operator"})
    sources = db.scalars(
        select(SourceControlConnection)
        .where(
            SourceControlConnection.connector_code == "tushare",
            SourceControlConnection.enabled.is_(True),
            SourceControlConnection.environment.in_(["development", "test"]),
            SourceControlConnection.connector_revision == 1,
        )
        .limit(2)
    ).all()
    return {
        "can_submit": allowed,
        "mode": "cache_only",
        "sources": [{"id": s.id, "name": s.name, "revision": s.lock_version} for s in sources],
    }


def require_preparation_role(user: User) -> None:
    if not user.is_active or not {r.code for r in user.roles} & {"admin", "operator"}:
        raise ExecutionForbiddenError("仅管理员或操作员可提交数据准备。")


def preparation_source(db: Session, source_id: str) -> SourceControlConnection:
    source = db.scalar(
        select(SourceControlConnection)
        .where(SourceControlConnection.id == source_id)
        .with_for_update()
    )
    if (
        source is None
        or source.connector_code != "tushare"
        or source.connector_revision != 1
        or not source.enabled
        or source.environment not in {"development", "test"}
    ):
        raise ValueError("请选择已启用的开发或测试 TuShare 来源；本轮只支持归档日行情的离线准备。")
    if source.quota_policy or source.compliance_policy:
        raise ValueError("该来源包含尚未接入的配额或使用限制，本轮离线准备不可执行。")
    return source


def validate_preparation_source(db: Session, record: ExecutionRecord) -> None:
    user = db.get(User, record.run.owner_ref)
    if user is None:
        raise ExecutionForbiddenError("提交主体已不可用。")
    require_preparation_role(user)
    values = json.loads(record.input_json)
    if preparation_source(db, values["source_id"]).lock_version != values["source_revision"]:
        raise ValueError("来源配置已变化，请按新配置重新提交。")


def register_preparation_result(
    db: Session, record: ExecutionRecord, result: dict[str, Any]
) -> str:
    """与运行成功在同一宿主事务登记精确引用；不枚举公共技术目录。"""
    validate_preparation_source(db, record)
    values = json.loads(record.input_json)
    owner = f"user:{record.run.owner_ref}"
    existing = db.scalar(
        select(FixedDataAccessReference).where(
            FixedDataAccessReference.owner_subject == owner,
            FixedDataAccessReference.item_code == values["item_code"],
            FixedDataAccessReference.version_id == result["version_id"],
            FixedDataAccessReference.workspace_key == values["workspace_key"],
        )
    )
    if existing:
        if existing.shared != values["shared"]:
            raise PreparationAccessConflictError("已有引用的共享意图不同，请保留原授权范围。")
        if existing.input_versions_json != (
            json.dumps(result["prepared_inputs"], sort_keys=True, separators=(",", ":"))
            if "prepared_inputs" in result
            else None
        ):
            raise PreparationAccessConflictError("已有引用的固定依赖组不同，不能改写原输入。")
        return existing.id
    reference_id = str(
        uuid5(NAMESPACE_URL, f"wealth-os:{owner}:{values['workspace_key']}:{result['version_id']}")
    )
    label = "日行情与依赖" if "prepared_inputs" in result else "日行情"
    db.add(
        FixedDataAccessReference(
            id=reference_id,
            owner_subject=owner,
            item_code=values["item_code"],
            version_id=result["version_id"],
            workspace_key=values["workspace_key"],
            label=f"{label} · {values['start']} 至 {values['end']}",
            preparation_run_id=record.run.run_id,
            input_versions_json=json.dumps(
                result["prepared_inputs"], sort_keys=True, separators=(",", ":")
            )
            if "prepared_inputs" in result
            else None,
            shared=values["shared"],
        )
    )
    db.add(
        AuditLog(
            user_id=record.run.owner_ref,
            action="data.preparation_registered",
            entity_type="ProgramRun",
            entity_id=record.run.run_id,
            message="已登记准备结果的精确版本与共享意图。",
            details={
                "reference_id": reference_id,
                "version_id": result["version_id"],
                "plan_id": result["plan_id"],
                "shared": values["shared"],
            },
        )
    )
    db.flush()
    return reference_id
