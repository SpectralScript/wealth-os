"""投影公共 Dataset 质量，并按本人权限查询实际输入消费运行。"""

import json
import re
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select

from app.application.dataset_readiness import inspection_request, validate_report
from app.application.fixed_data import FixedDataCorruptionError
from app.application.source_control_contracts import (
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogValidationError,
)
from app.domain.dataset_execution import freeze_dataset_input
from app.domain.dataset_readiness import freeze_check_input
from app.domain.execution_identity import content_hash
from app.models import User
from app.models.input_configuration import InputConfiguration
from app.models.program_run import ProgramRunRecord

if TYPE_CHECKING:
    from app.application.input_configuration import InputConfigurations


class InputInspections:
    def __init__(self, configurations: "InputConfigurations"):
        self.configurations = configurations
        self.gateway = configurations.gateway

    def _principal(self, principal: CatalogPrincipal) -> CatalogPrincipal:
        with self.configurations.sessions() as db:
            user = db.get(User, principal.subject.removeprefix("user:"))
            roles = principal.roles & frozenset(r.code for r in user.roles) if user else frozenset()
            if (
                not user
                or not user.is_active
                or not roles & {"admin", "operator", "researcher", "viewer", "trader"}
            ):
                raise CatalogPermissionDeniedError("当前主体不可检查冻结输入。")
            return CatalogPrincipal(principal.subject, roles)

    def inspect(
        self,
        principal: CatalogPrincipal,
        identifier: str,
        *,
        after: str = "",
        limit: int = 20,
        run_after: str = "",
    ) -> dict[str, Any]:
        service = self.configurations
        service._require(principal)
        if (
            isinstance(limit, bool)
            or not 1 <= limit <= 20
            or any(c and not re.fullmatch(r"[A-Za-z0-9-]{1,36}", c) for c in (after, run_after))
        ):
            raise CatalogValidationError("影响查询的游标或每页数量无效。")
        principal = self._principal(principal)
        frozen = service.get(principal, identifier)
        values = frozen["snapshot"]
        with service.sessions() as db:
            reference = service._reference(db, principal, values["reference_id"])
            workspace_key = reference.workspace_key
        source = service._call(
            lambda: self.gateway.inspect_data_version(
                values["version_id"], workspace_key=workspace_key
            )
        )
        if (
            source.version_id != values["version_id"]
            or source.source_identity != values["source_identity"]
        ):
            from app.application.input_configuration import InputConfigurationConflictError

            raise InputConfigurationConflictError("检查来源与冻结的精确版本或源码身份不同。")
        dataset: dict[str, Any] | None = None
        readiness: dict[str, Any] = {
            "status": "not_evaluated",
            "ready": None,
            "coverage": None,
            "missing": None,
            "reason": "尚无消费精确版本并冻结质量策略的 Dataset；物理回读成功不代表研究就绪。",
            "checks": [],
            "exclusion_counts": {},
            "blockers": [],
            "warnings": [],
            "policy_hash": None,
        }
        blockers = list(frozen["blockers"])
        if values["contract"] == "wealth-os.input-configuration/v3" and frozen["dataset_id"]:
            request = inspection_request(frozen)
            dataset = dict(service._call(lambda: self.gateway.inspect_dataset(request)))
            try:
                validate_report(frozen, dataset)
            except ValueError as error:
                raise FixedDataCorruptionError(str(error)) from error
            readiness = dataset["readiness"]
            blockers = [
                {"code": "INPUT-READINESS", "owner": "WealthQuant", "message": message}
                for message in readiness["blockers"]
            ]
        elif frozen["dataset_id"]:
            readiness["reason"] = (
                "旧配置未冻结质量策略；保留原 Dataset，另冻新配置后才能评估和验证就绪。"
            )
            blockers.append(
                {"code": "INPUT-POLICY", "owner": "WealthOS", "message": readiness["reason"]}
            )
        # 公共 I/O 后再次核对全部依赖授权；任何失权都会撤下先前的成功结论。
        principal = self._principal(principal)
        current = service.get(principal, identifier)
        if (
            current["configuration_hash"] != frozen["configuration_hash"]
            or current["dataset_id"] != frozen["dataset_id"]
        ):
            raise FixedDataCorruptionError("检查期间冻结输入或 Dataset 绑定已变化。")
        with service.sessions() as db:
            reference = service._reference(db, principal, values["reference_id"])
            rows = db.scalars(
                select(InputConfiguration)
                .where(InputConfiguration.owner_subject == principal.subject)
                .order_by(InputConfiguration.id)
                .limit(101)
            ).all()
            if len(rows) > 100:
                raise CatalogValidationError("本人配置超过 100 个的检查预算。")
            affected, snapshots = [], {}
            for row in rows:
                if len(row.snapshot_json.encode()) > 32768:
                    raise FixedDataCorruptionError("宿主配置正文超过冻结预算。")
                snapshot = service._result(row, reused=False)["snapshot"]
                matches = (
                    snapshot["reference_id"] == reference.id
                    and snapshot["version_id"] == source.version_id
                )
                matches |= any(
                    b["reference_id"] == reference.id and b["workspace_key"] == workspace_key
                    for b in snapshot.get("input_bindings", [])
                )
                if matches:
                    affected.append(
                        {
                            "id": row.id,
                            "name": row.name,
                            "configuration_hash": row.configuration_hash,
                        }
                    )
                    snapshots[row.id] = snapshot
            following = [item for item in affected if item["id"] > after]
            producer = (
                db.get(ProgramRunRecord, reference.preparation_run_id)
                if reference.preparation_run_id
                else None
            )
            producer_read = (
                {"run_id": producer.id, "status": producer.status}
                if producer and producer.owner_user_id == principal.subject.removeprefix("user:")
                else None
            )
            domain_ref = ProgramRunRecord.snapshot["domain_run_ref"].as_string()
            where = (
                ProgramRunRecord.owner_user_id == principal.subject.removeprefix("user:"),
                domain_ref.in_(list(snapshots)),
                ProgramRunRecord.snapshot["runner"]["name"]
                .as_string()
                .in_(["dataset.create", "dataset.check"]),
            )
            total_runs = (
                db.scalar(select(func.count()).select_from(ProgramRunRecord).where(*where)) or 0
            )
            run_rows = db.scalars(
                select(ProgramRunRecord)
                .where(*where, ProgramRunRecord.id > run_after)
                .order_by(ProgramRunRecord.id)
                .limit(limit + 1)
            ).all()
            runs = [self._run(row, snapshots) for row in run_rows[:limit]]
        bindings = {item["data_name"]: item for item in values.get("input_bindings", [])}
        return {
            "configuration_id": identifier,
            "configuration_hash": frozen["configuration_hash"],
            "execution_status": "ready" if readiness["ready"] is True else "blocked",
            "readiness": readiness,
            "blockers": blockers,
            "source": asdict(source),
            "dataset": dataset,
            "integrity_scope": "dataset_components_and_root_partitions_and_lineage_metadata"
            if dataset
            else "root_partitions_and_lineage_metadata",
            "history_notice": "来源链包含当前重述版本，不能提升为完整历史或历史 PIT。"
            if (dataset["history_mode"] if dataset else source.history_mode) == "current_restated"
            else "完整历史声明只对应当前固定来源链，不证明市场全量完整或标签成熟。",
            "dependencies": [
                {
                    "kind": d["kind"],
                    "definition": d["name"],
                    "asset": asset,
                    "status": "bound"
                    if dataset and asset in bindings
                    else "frozen_not_built"
                    if asset in bindings
                    else "selected_source_only"
                    if asset == values["data_name"]
                    else "not_bound",
                    "version_id": bindings[asset]["version_id"] if asset in bindings else None,
                }
                for d in values["definitions"]
                for asset in d["input_assets"]
            ],
            "impact": {
                "scope": "own_configurations_and_runs_for_reference_or_dataset",
                "configurations": following[:limit],
                "total_configurations": len(affected),
                "next_cursor": following[limit - 1]["id"] if len(following) > limit else None,
                "producer_run": producer_read,
                "downstream_status": "recorded"
                if total_runs
                else "none"
                if dataset
                else "not_admitted",
                "runs": runs,
                "total_runs": total_runs,
                "runs_next_cursor": run_rows[limit - 1].id if len(run_rows) > limit else None,
                "reason": (
                    "仅列本人实际 Dataset 构建与就绪验证运行；来源准备是生产者，"
                    "模型/策略尚无已准入消费者。本页不提供跨账号或全局影响结论。"
                ),
            },
            "recovery": {
                "can_prepare": bool(principal.roles & {"admin", "operator"}),
                "can_freeze": bool(principal.roles & {"admin", "operator", "researcher"}),
                "can_check": bool(
                    dataset
                    and readiness["ready"] is True
                    and principal.roles & {"admin", "operator", "researcher"}
                ),
                "preserves_old_references": True,
                "notice": (
                    "修复来源应准备新版本并另冻配置，再由公共门禁复验；"
                    "不自动降低阈值、丢弃问题样本或改写旧输入/运行。"
                ),
            },
        }

    @staticmethod
    def _run(row: ProgramRunRecord, snapshots: dict[str, Any]) -> dict[str, Any]:
        if len(row.input_json.encode()) > 65536:
            raise FixedDataCorruptionError("输入消费运行超过冻结预算。")
        try:
            value = json.loads(row.input_json)
            config = value["configuration_id"]
            snapshot = snapshots[config]
            operation = row.snapshot["runner"]["name"]
            expected = (
                freeze_check_input(
                    config,
                    value["configuration_hash"],
                    snapshot,
                    value["dataset_id"],
                    value["workspace_key"],
                )
                if operation == "dataset.check"
                else freeze_dataset_input(config, value["configuration_hash"], snapshot)
            )
            if (
                expected != row.input_json
                or value["configuration"] != snapshot
                or value["configuration_hash"] != "sha256:" + content_hash(snapshot)
                or row.snapshot["domain_run_ref"] != config
            ):
                raise ValueError("身份不一致")
        except (ValueError, TypeError, KeyError) as error:
            raise FixedDataCorruptionError("实际输入消费运行与不可变配置不一致。") from error
        return {
            "run_id": row.id,
            "configuration_id": config,
            "configuration_hash": value["configuration_hash"],
            "operation": operation,
            "status": row.status,
            "dataset_id": value.get("dataset_id")
            if operation == "dataset.check"
            else (row.result_projection or {}).get("dataset_id"),
            "policy_hash": snapshot.get("readiness_policy", {}).get("policy_hash"),
        }
