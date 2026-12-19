"""对策略版本和固定输入重新授权，生成或保存不可变的申请。"""

from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import uuid4

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.input_configuration import InputConfigurations
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.quant_gateway import (
    QuantGateway,
    QuantGatewayArtifactError,
    QuantGatewayInputError,
)
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_versions import StrategyVersions
from app.core.time import CHINA_TZ, now_china
from app.domain.execution_identity import canonical
from app.domain.strategy_applications import (
    DatasetChoice,
    StrategyApplicationConflict,
    StrategyDatasetSnapshot,
    StrategyExecutionPlan,
    StrategyExecutionSnapshot,
    StrategyInputError,
    StrategyPreflight,
    resolve_parameters,
)
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from app.models.strategy_application import StrategyExecutionApplication
from app.services.auth import write_audit

PAGE_SIZE = 20


class StrategyApplications:
    def __init__(
        self,
        db: Session,
        versions: StrategyVersions,
        configurations: InputConfigurations,
        gateway: QuantGateway,
        principal: CatalogPrincipal,
    ):
        self.db = db
        self.versions = versions
        self.configurations = configurations
        self.gateway = gateway
        self.principal = principal

    def dataset_options(self, after: str) -> dict[str, Any]:
        if not self.versions.can_manage:
            raise ExecutionForbiddenError("当前账号无权配置策略执行。")
        model = InputConfiguration
        rows = (
            self.db.execute(
                select(model.id, model.name, InputDatasetBinding.dataset_id)
                .join(InputDatasetBinding, InputDatasetBinding.configuration_id == model.id)
                .where(model.owner_subject == self.principal.subject, model.id > after)
                .order_by(model.id)
                .limit(PAGE_SIZE + 1)
            )
            .mappings()
            .all()
        )
        return {
            "items": [dict(row) for row in rows[:PAGE_SIZE]],
            "next_cursor": rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
        }

    def _bound_dataset(
        self, choice: DatasetChoice, *, source_identity: str
    ) -> StrategyDatasetSnapshot:
        frozen = self.configurations.get(
            self.principal, str(choice.configuration_id), include_dataset=False
        )
        workspace_key = frozen["dataset_workspace_key"]
        config = frozen["snapshot"]
        if (
            frozen["dataset_id"] != choice.dataset_id
            or not workspace_key
            or not config.get("input_bindings")
            or config.get("missing_inputs")
        ):
            raise StrategyApplicationConflict("所选配置没有该固定 Dataset 或缺少已授权来源。")
        if config["source_identity"] != source_identity:
            raise StrategyApplicationConflict("Dataset 与策略制品的源码环境不一致。")
        metadata = self.gateway.read_dataset(
            choice.dataset_id, workspace_key=workspace_key, include_rows=False
        )
        try:
            bound = StrategyDatasetSnapshot.model_validate(
                {
                    "configuration_id": choice.configuration_id,
                    "configuration_hash": frozen["configuration_hash"],
                    "dataset_id": metadata["dataset_id"],
                    "workspace_key": workspace_key,
                    "snapshot_id": metadata["snapshot_id"],
                    "name": metadata["name"],
                    "as_of": metadata["as_of"],
                    "start": metadata["start"],
                    "end": metadata["end"],
                    "source_versions": metadata["source_versions"],
                    "input_versions": [
                        {key: item[key] for key in ("data_name", "version_id", "reference_id")}
                        for item in config["input_bindings"]
                    ],
                }
            )
            expected_versions = {item.version_id for item in bound.input_versions}
            if (
                metadata["source_identity"] != source_identity
                or metadata["manifest_environment_id"] != source_identity
                or metadata["replayable"] is not True
                or metadata["input_hash"] != choice.dataset_id
                or bound.dataset_id != choice.dataset_id
                or bound.name != frozen["name"]
                or bound.as_of != datetime.fromisoformat(config["dataset_as_of"])
                or not expected_versions.issubset(bound.source_versions)
            ):
                raise ValueError("固定 Dataset 的公共身份与授权配置不同。")
        except (ValueError, KeyError, TypeError) as error:
            raise StrategyApplicationConflict("Dataset 元数据与固定输入不一致。") from error
        return bound

    def preflight(self, plan: StrategyExecutionPlan, *, lock: bool = False) -> StrategyPreflight:
        from app.application.model_adoptions import active_model_binding

        receipt = self.versions.execution_receipt(
            str(plan.strategy_version_id), revision=plan.strategy_revision, lock=lock
        )
        if set(plan.datasets) != set(receipt.package.dataset_names):
            raise StrategyInputError("请为策略声明的每个 Dataset 槽位选择固定数据。")
        parameters = resolve_parameters(
            receipt.package.parameter_defaults, plan.parameter_overrides
        )
        try:
            policy, portfolio = self.gateway.prepare_strategy_context(
                plan.random_seed, plan.logical_time, plan.portfolio
            )
        except QuantGatewayInputError as error:
            raise StrategyInputError(str(error)) from error
        logical_date = plan.logical_time.astimezone(CHINA_TZ).date()
        mode: Literal["single", "named"] = "single" if len(plan.datasets) == 1 else "named"
        datasets = {}
        for slot, choice in plan.datasets.items():
            try:
                dataset = self._bound_dataset(choice, source_identity=receipt.source_identity)
            except QuantGatewayArtifactError as error:
                raise StrategyApplicationConflict(str(error)) from error
            if dataset.as_of > plan.logical_time or dataset.end - timedelta(days=1) > logical_date:
                raise StrategyInputError(f"Dataset 槽位 {slot} 的可知时点或日期范围晚于逻辑时间。")
            if mode == "named" and slot != dataset.name:
                raise StrategyInputError(f"具名 Dataset 槽位 {slot} 必须绑定同名的数据。")
            datasets[slot] = dataset
        model_binding = active_model_binding(
            self.db, self.versions.owner, str(plan.strategy_version_id)
        )
        if model_binding is not None and (
            model_binding.source_identity != receipt.source_identity
            or all(item.dataset_id != model_binding.source_dataset_id for item in datasets.values())
        ):
            raise StrategyInputError("策略申请须包含已采用模型的固定源 Dataset，并匹配源码环境。")
        return StrategyPreflight.freeze(
            plan,
            StrategyExecutionSnapshot(
                artifact_id=receipt.artifact_id,
                receipt=receipt,
                dataset_mode=mode,
                datasets=datasets,
                parameters=parameters,
                policy=policy,
                logical_time=plan.logical_time,
                portfolio=portfolio,
                model_binding=model_binding,
            ),
        )

    def submit(self, plan: StrategyExecutionPlan, expected_snapshot_hash: str) -> dict[str, Any]:
        frozen = self.preflight(plan, lock=True)
        if frozen.snapshot_hash != expected_snapshot_hash:
            raise StrategyApplicationConflict("输入与已确认预检不同，请重新预检后提交。")
        restored = self.stage(frozen)
        self.db.commit()
        return restored

    def stage(self, frozen: StrategyPreflight) -> dict[str, Any]:
        """保存当前事务内已核验的申请，提交边界由调用方负责。"""
        model = StrategyExecutionApplication
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        statement = (
            insert(model)
            .values(
                id=str(uuid4()),
                owner_user_id=self.versions.owner,
                strategy_version_id=str(frozen.plan.strategy_version_id),
                snapshot_hash=frozen.snapshot_hash,
                plan_json=canonical(frozen.plan.model_dump(mode="json")),
                snapshot_json=canonical(frozen.snapshot.model_dump(mode="json")),
                created_at=now_china(),
            )
            .on_conflict_do_nothing(index_elements=[model.owner_user_id, model.snapshot_hash])
        )
        inserted = self.db.scalar(statement.returning(model.id))
        row = self.db.scalars(
            select(model).where(
                model.owner_user_id == self.versions.owner,
                model.snapshot_hash == frozen.snapshot_hash,
            )
        ).one()
        if inserted:
            write_audit(
                self.db,
                "strategy_application.submitted",
                "StrategyExecutionApplication",
                "已保存策略执行申请及其固定输入。",
                self.versions.owner,
                row.id,
                {
                    "snapshot_hash": row.snapshot_hash,
                    "strategy_version_id": row.strategy_version_id,
                },
            )
        return self._read(row, reused=inserted is None)

    def _owner_rows(self) -> Select[tuple[StrategyExecutionApplication]]:
        model = StrategyExecutionApplication
        return select(model).where(model.owner_user_id == self.versions.owner)

    def list(self, after: str) -> dict[str, Any]:
        model = StrategyExecutionApplication
        rows = self.db.scalars(
            self._owner_rows().where(model.id > after).order_by(model.id).limit(PAGE_SIZE + 1)
        ).all()
        return {
            "items": [
                {
                    "id": row.id,
                    "strategy_version_id": row.strategy_version_id,
                    "snapshot_hash": row.snapshot_hash,
                    "created_at": row.created_at,
                }
                for row in rows[:PAGE_SIZE]
            ],
            "next_cursor": rows[PAGE_SIZE - 1].id if len(rows) > PAGE_SIZE else None,
        }

    @staticmethod
    def _read(row: StrategyExecutionApplication, *, reused: bool = False) -> dict[str, Any]:
        try:
            frozen = StrategyPreflight.freeze(
                StrategyExecutionPlan.model_validate_json(row.plan_json),
                StrategyExecutionSnapshot.model_validate_json(row.snapshot_json),
            )
            if (
                frozen.snapshot_hash != row.snapshot_hash
                or str(frozen.plan.strategy_version_id) != row.strategy_version_id
            ):
                raise ValueError
        except ValueError as error:
            raise StrategyApplicationConflict("已保存的申请摘要无法验真。") from error
        return {
            **frozen.model_dump(mode="json"),
            "id": row.id,
            "created_at": row.created_at,
            "status": "submitted",
            "reused": reused,
        }

    def get(self, application_id: str) -> dict[str, Any]:
        row = self.db.scalar(
            self._owner_rows().where(StrategyExecutionApplication.id == application_id)
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该策略执行申请。")
        return self._read(row)

    def require_current(self, application_id: str) -> StrategyPreflight:
        saved = self.get(application_id)
        current = self.preflight(StrategyExecutionPlan.model_validate(saved["plan"]), lock=True)
        if current.snapshot_hash != saved["snapshot_hash"]:
            raise StrategyApplicationConflict("已提交申请的固定输入现已变化，请另行申请。")
        return current
