"""通过同一 ProgramRun 提交固定 Dataset，并在短事务中重新授权结果。"""

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
    ExecutionRepository,
    submit_execution,
)
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import now_china
from app.domain.dataset_execution import DatasetSubmission, freeze_dataset_input
from app.domain.dataset_readiness import freeze_check_input
from app.domain.execution_identity import content_hash
from app.domain.factor_execution import refreeze_factor_input
from app.models import AuditLog, User
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from app.models.program_run import ProgramRunRecord


def latest_dataset_run(
    db: Session, owner: str, configuration_id: str, *, active_only: bool = False
) -> ProgramRunRecord | None:
    statement = select(ProgramRunRecord).where(
        ProgramRunRecord.owner_user_id == owner,
        ProgramRunRecord.snapshot["domain_run_ref"].as_string() == configuration_id,
        ProgramRunRecord.snapshot["runner"]["name"].as_string() == "dataset.create",
    )
    if active_only:
        statement = statement.where(ProgramRunRecord.status.in_(["QUEUED", "RUNNING"]))
    return db.scalar(
        statement.order_by(ProgramRunRecord.created_at.desc(), ProgramRunRecord.id.desc()).limit(1)
    )


class DatasetExecutions:
    def __init__(
        self,
        sessions: Callable[[], Session],
        catalog: Any,
        queue: str,
        repository: Callable[[Session], ExecutionRepository],
    ):
        self.sessions, self.catalog, self.queue = sessions, catalog, queue
        self.repository = repository

    def submit(
        self, principal: CatalogPrincipal, frozen: dict[str, Any], key: str
    ) -> dict[str, Any]:
        profile = next(
            (p for p in self.catalog.entries() if p["operation"] == "dataset.create"), None
        )
        if profile is None:
            raise ExecutionEnvironmentError("当前环境没有准入固定 Dataset 作业。")
        if profile["execution_environment_id"] != frozen["snapshot"]["source_identity"]:
            raise ValueError("执行环境与冻结输入不同，请另冻新配置。")
        command = DatasetSubmission(
            freeze_dataset_input(frozen["id"], frozen["configuration_hash"], frozen["snapshot"]),
            profile["profile_id"],
            key,
        )
        with self.sessions() as db:
            user = db.get(User, principal.subject.removeprefix("user:"))
            if (
                not user
                or not user.is_active
                or not {r.code for r in user.roles} & {"admin", "operator", "researcher"}
            ):
                raise ExecutionForbiddenError("当前主体不可提交 Dataset 作业。")
            db.get(InputConfiguration, frozen["id"], with_for_update=True)
            stored = db.get(InputDatasetBinding, frozen["id"])
            if stored:
                return {"run_id": stored.run_id, "reused": True, "status": "SUCCEEDED"}
            active = latest_dataset_run(db, user.id, frozen["id"], active_only=True)
            if active:
                return {"run_id": active.id, "reused": True, "status": active.status}
            record, reused = submit_execution(
                self.repository(db),
                self.catalog,
                owner=principal.subject.removeprefix("user:"),
                active=True,
                command=command,
                now=now_china(),
                queue=self.queue,
            )
        return {"run_id": record.run.run_id, "reused": reused, "status": record.run.status.value}


def validate_dataset_sources(db: Session, record: ExecutionRecord) -> None:
    from app.application.input_configuration import InputConfigurations

    values = json.loads(record.input_json)
    user = db.get(User, record.run.owner_ref)
    row = db.get(InputConfiguration, values["configuration_id"])
    if record.run.runner.name in {"dataset.check", "factor.evaluate"}:
        binding = db.get(InputDatasetBinding, values["configuration_id"])
        if (
            not binding
            or binding.dataset_id != values["dataset_id"]
            or binding.workspace_key != values["workspace_key"]
        ):
            raise ValueError("消费运行的固定 Dataset 绑定已变化。")
        expected = freeze_check_input(
            values["configuration_id"],
            values["configuration_hash"],
            values["configuration"],
            binding.dataset_id,
            binding.workspace_key,
        )
        if record.run.runner.name == "factor.evaluate":
            expected = refreeze_factor_input(values, expected)
    else:
        expected = freeze_dataset_input(
            values["configuration_id"], values["configuration_hash"], values["configuration"]
        )
    if (
        user is None
        or not user.is_active
        or not {r.code for r in user.roles} & {"admin", "operator", "researcher"}
        or row is None
        or row.owner_subject != "user:" + user.id
        or row.configuration_hash != values["configuration_hash"]
        or json.loads(row.snapshot_json) != values["configuration"]
        or "sha256:" + content_hash(values["configuration"]) != row.configuration_hash
        or expected != record.input_json
    ):
        raise ValueError("Dataset 主体、配置或冻结输入已变化。")
    principal = CatalogPrincipal("user:" + user.id, frozenset(r.code for r in user.roles))
    for item in values["configuration"]["input_bindings"]:
        reference = InputConfigurations._reference(db, principal, item["reference_id"])
        prepared = json.loads(reference.input_versions_json or "{}")
        if (
            reference.workspace_key != item["workspace_key"]
            or prepared.get(item["data_name"])
            != {"version_id": item["version_id"], "plan_id": item["plan_id"]}
            or InputConfigurations._source_binding(db, reference) != item["source_binding"]
        ):
            raise ValueError("Dataset 的精确依赖引用、来源权限或配置已变化。")


def register_dataset_result(db: Session, record: ExecutionRecord, result: dict[str, Any]) -> None:
    values = json.loads(record.input_json)
    db.get(InputConfiguration, values["configuration_id"], with_for_update=True)
    validate_dataset_sources(db, record)
    existing = db.get(InputDatasetBinding, values["configuration_id"])
    if existing:
        if (
            existing.dataset_id != result["dataset_id"]
            or existing.workspace_key != result["workspace_key"]
        ):
            raise ValueError("同一冻结配置产生了不同 Dataset，拒绝改写已有绑定。")
        return
    db.add(
        InputDatasetBinding(
            configuration_id=values["configuration_id"],
            run_id=record.run.run_id,
            dataset_id=result["dataset_id"],
            workspace_key=result["workspace_key"],
        )
    )
    db.add(
        AuditLog(
            user_id=record.run.owner_ref,
            action="input_configuration.dataset_registered",
            entity_type="InputConfiguration",
            entity_id=values["configuration_id"],
            message="已登记公共 Dataset 的固定身份，旧输入和结果保持原身份。",
            details={
                "run_id": record.run.run_id,
                "dataset_id": result["dataset_id"],
                "configuration_hash": values["configuration_hash"],
            },
        )
    )
