"""绑定实际 Dataset 消费运行，统一执行公共就绪门禁。"""

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRepository,
    submit_execution,
)
from app.application.quant_gateway import QuantDatasetInspectionRequest
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import now_china
from app.domain.dataset_readiness import (
    DatasetCheckSubmission,
    freeze_check_input,
    require_frozen_policy,
)
from app.domain.execution_identity import canonical
from app.domain.input_configuration import expected_dataset_features
from app.models import AuditLog, User
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from app.models.program_run import ProgramRunRecord


def inspection_request(frozen: dict[str, Any]) -> QuantDatasetInspectionRequest:
    policy = require_frozen_policy(frozen["snapshot"])
    if not frozen.get("dataset_id") or not frozen.get("dataset_workspace_key"):
        raise ValueError("请先构建并保存固定 Dataset，再检查研究就绪。")
    return QuantDatasetInspectionRequest(
        frozen["dataset_id"], frozen["dataset_workspace_key"], canonical(policy)
    )


def validate_report(frozen: dict[str, Any], report: dict[str, Any]) -> None:
    request = inspection_request(frozen)
    choice = frozen["snapshot"]["selection"]
    if (
        report["dataset_id"] != request.dataset_id
        or report["source_identity"] != frozen["snapshot"]["source_identity"]
        or canonical(report["policy"]) != request.policy_json
        or report["features"] != expected_dataset_features(choice)
        or any(report[k] != choice[k] for k in ("start", "end", "symbols", "labels"))
    ):
        raise ValueError("Dataset 检查结果与冻结的身份、选择或策略不同。")
    for binding in frozen["snapshot"]["input_bindings"]:
        actual = {
            v["version_id"]
            for v in report["versions"]
            if v["kind"] == "standard" and v["data_name"] == binding["data_name"]
        }
        if actual != {binding["version_id"]}:
            raise ValueError("Dataset 来源链与冻结的精确标准输入不同。")


class DatasetChecks:
    def __init__(
        self,
        sessions: Callable[[], Session],
        catalog: Any,
        queue: str,
        repository: Callable[[Session], ExecutionRepository],
    ):
        self.sessions, self.catalog, self.queue, self.repository = (
            sessions,
            catalog,
            queue,
            repository,
        )

    def submit(
        self, principal: CatalogPrincipal, frozen: dict[str, Any], key: str
    ) -> dict[str, Any]:
        profile = next(
            (p for p in self.catalog.entries() if p["operation"] == "dataset.check"), None
        )
        if (
            profile is None
            or profile["execution_environment_id"] != frozen["snapshot"]["source_identity"]
        ):
            raise ExecutionEnvironmentError("就绪验证环境未准入或已漂移，请重新核对输入。")
        request = inspection_request(frozen)
        command = DatasetCheckSubmission(
            freeze_check_input(
                frozen["id"],
                frozen["configuration_hash"],
                frozen["snapshot"],
                request.dataset_id,
                request.workspace_key,
            ),
            profile["profile_id"],
            key,
        )
        with self.sessions() as db:
            user = db.get(User, principal.subject.removeprefix("user:"))
            row = db.get(InputConfiguration, frozen["id"], with_for_update=True)
            binding = db.get(InputDatasetBinding, frozen["id"])
            if (
                not user
                or not user.is_active
                or not {r.code for r in user.roles} & {"admin", "operator", "researcher"}
            ):
                raise ExecutionForbiddenError("当前主体不可提交就绪验证。")
            if (
                not row
                or row.owner_subject != principal.subject
                or row.configuration_hash != frozen["configuration_hash"]
                or not binding
                or binding.dataset_id != request.dataset_id
                or binding.workspace_key != request.workspace_key
            ):
                raise ValueError("Dataset 绑定或配置已变化。")
            from app.application.input_configuration import InputConfigurations

            for item in frozen["snapshot"]["input_bindings"]:
                ref = InputConfigurations._reference(db, principal, item["reference_id"])
                if InputConfigurations._source_binding(db, ref) != item[
                    "source_binding"
                ] or json.loads(ref.input_versions_json or "{}").get(item["data_name"]) != {
                    "version_id": item["version_id"],
                    "plan_id": item["plan_id"],
                }:
                    raise ValueError("检查期间输入来源或授权已变化。")
            active = db.scalar(
                select(ProgramRunRecord)
                .where(
                    ProgramRunRecord.owner_user_id == user.id,
                    ProgramRunRecord.snapshot["domain_run_ref"].as_string() == row.id,
                    ProgramRunRecord.snapshot["runner"]["name"].as_string() == "dataset.check",
                    ProgramRunRecord.status.in_(["QUEUED", "RUNNING"]),
                )
                .order_by(ProgramRunRecord.created_at.desc())
                .limit(1)
            )
            if active:
                return {"run_id": active.id, "status": active.status, "reused": True}
            record, reused = submit_execution(
                self.repository(db),
                self.catalog,
                owner=user.id,
                active=True,
                command=command,
                now=now_china(),
                queue=self.queue,
            )
        return {"run_id": record.run.run_id, "status": record.run.status.value, "reused": reused}


def accept_check(db: Session, record: Any) -> None:
    from app.application.dataset_execution import validate_dataset_sources

    validate_dataset_sources(db, record)
    values = json.loads(record.input_json)
    db.add(
        AuditLog(
            user_id=record.run.owner_ref,
            action="input_configuration.readiness_checked",
            entity_type="InputConfiguration",
            entity_id=values["configuration_id"],
            message="公共就绪门禁已通过，已登记固定 Dataset、策略与实际验证运行。",
            details={
                "run_id": record.run.run_id,
                "dataset_id": values["dataset_id"],
                "policy_hash": values["policy_hash"],
            },
        )
    )
