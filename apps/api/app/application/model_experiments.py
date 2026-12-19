"""预检、冻结和回读本人模型实验业务记录。"""

import json
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.quant_gateway import QuantGateway
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_versions import EDITORS
from app.core.time import now_china
from app.domain.execution_identity import canonical
from app.domain.model_experiments import (
    ExperimentDatasetOption,
    ExperimentDatasetPage,
    ModelExperimentCreate,
    ModelExperimentListItem,
    ModelExperimentPage,
    ModelExperimentPlan,
    ModelExperimentPreview,
    ModelExperimentRead,
)
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from app.models.model_experiment import ModelExperiment
from app.services.auth import write_audit

PAGE_SIZE = 20


class ModelExperiments:
    def __init__(
        self,
        db: Session,
        configurations: InputConfigurations,
        gateway: QuantGateway,
        principal: CatalogPrincipal,
    ) -> None:
        self.db = db
        self.configurations = configurations
        self.gateway = gateway
        self.principal = principal
        self.owner = principal.subject.removeprefix("user:")

    def datasets(self, after: str) -> ExperimentDatasetPage:
        self._require_editor()
        model = InputConfiguration
        rows = self.db.execute(
            select(model.id, model.name, model.snapshot_json, InputDatasetBinding.dataset_id)
            .join(InputDatasetBinding, InputDatasetBinding.configuration_id == model.id)
            .where(model.owner_subject == self.principal.subject, model.id > after)
            .order_by(model.id)
            .limit(PAGE_SIZE + 1)
        ).all()
        return ExperimentDatasetPage(
            items=[
                ExperimentDatasetOption(
                    id=UUID(row.id),
                    name=row.name,
                    dataset_id=row.dataset_id,
                    labels=tuple(json.loads(row.snapshot_json)["selection"]["labels"]),
                )
                for row in rows[:PAGE_SIZE]
            ],
            next_cursor=UUID(rows[PAGE_SIZE - 1].id) if len(rows) > PAGE_SIZE else None,
        )

    def preflight(self, plan: ModelExperimentPlan) -> ModelExperimentPreview:
        self._require_editor()
        configuration = self.binding(plan)
        snapshot = configuration["snapshot"]
        workspace_key = configuration["dataset_workspace_key"]
        receipt = self.gateway.describe_model_experiment(plan, workspace_key=workspace_key)
        if (
            receipt.dataset_id != plan.dataset.dataset_id
            or receipt.source_identity != snapshot["source_identity"]
            or receipt.dataset_as_of != datetime.fromisoformat(snapshot["dataset_as_of"])
        ):
            raise InputConfigurationConflictError("Dataset 的冻结时点、源码或技术版本已变化。")
        return ModelExperimentPreview.freeze(
            plan, configuration["name"], configuration["configuration_hash"], receipt
        )

    def binding(self, plan: ModelExperimentPlan) -> dict[str, Any]:
        configuration = self.configurations.get(
            self.principal, str(plan.dataset.configuration_id), include_dataset=False
        )
        snapshot = configuration["snapshot"]
        workspace_key = configuration.get("dataset_workspace_key")
        if (
            configuration.get("dataset_id") != plan.dataset.dataset_id
            or not workspace_key
            or not snapshot.get("input_bindings")
            or snapshot.get("missing_inputs")
        ):
            raise InputConfigurationConflictError("请选用来源已授权且版本匹配的固定 Dataset。")
        return configuration

    def submit(self, request: ModelExperimentCreate) -> ModelExperimentRead:
        preview = self.preflight(request.plan)
        if preview.snapshot_hash != request.expected_snapshot_hash:
            raise InputConfigurationConflictError("本次规格与已确认预检不同，请重新预检。")
        model = ModelExperiment
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        statement = (
            insert(model)
            .values(
                id=str(uuid4()),
                owner_user_id=self.owner,
                configuration_id=str(preview.plan.dataset.configuration_id),
                name=preview.plan.name,
                snapshot_hash=preview.snapshot_hash,
                snapshot_json=canonical(preview.model_dump(mode="json")),
                created_at=now_china(),
            )
            .on_conflict_do_nothing(index_elements=[model.owner_user_id, model.snapshot_hash])
        )
        inserted = self.db.scalar(statement.returning(model.id))
        row = self.db.scalars(
            self._owned().where(model.snapshot_hash == preview.snapshot_hash)
        ).one()
        if inserted:
            write_audit(
                self.db,
                "model_experiment.submitted",
                "ModelExperiment",
                "已登记固定模型实验规格。",
                self.owner,
                row.id,
                {
                    "snapshot_hash": row.snapshot_hash,
                    "split_plan_hash": preview.receipt.split_plan_hash,
                },
            )
        response = self._read(row, reused=inserted is None)
        self.db.commit()
        return response

    def list(self, after: str) -> ModelExperimentPage:
        model = ModelExperiment
        rows = self.db.scalars(
            self._owned().where(model.id > after).order_by(model.id).limit(PAGE_SIZE + 1)
        ).all()
        return ModelExperimentPage(
            items=[
                ModelExperimentListItem(id=UUID(row.id), name=row.name, created_at=row.created_at)
                for row in rows[:PAGE_SIZE]
            ],
            next_cursor=UUID(rows[PAGE_SIZE - 1].id) if len(rows) > PAGE_SIZE else None,
        )

    def get(self, identifier: str) -> ModelExperimentRead:
        row = self.db.scalar(self._owned().where(ModelExperiment.id == identifier))
        if row is None:
            raise ExecutionNotFoundError("未找到该模型实验。")
        return self._read(row)

    def _owned(self) -> Select[tuple[ModelExperiment]]:
        return select(ModelExperiment).where(ModelExperiment.owner_user_id == self.owner)

    def _require_editor(self) -> None:
        if not self.principal.roles & EDITORS:
            raise ExecutionForbiddenError("当前账号无权登记模型实验。")

    @staticmethod
    def _read(row: ModelExperiment, *, reused: bool = False) -> ModelExperimentRead:
        try:
            saved = ModelExperimentPreview.model_validate_json(row.snapshot_json)
            check = ModelExperimentPreview.freeze(
                saved.plan, saved.dataset_name, saved.configuration_hash, saved.receipt
            )
            if (
                saved.snapshot_hash != check.snapshot_hash
                or row.snapshot_hash != check.snapshot_hash
                or row.configuration_id != str(saved.plan.dataset.configuration_id)
                or row.name != saved.plan.name
            ):
                raise ValueError("模型实验摘要不一致。")
        except ValueError as error:
            raise InputConfigurationConflictError("已保存的模型实验未通过固定身份核验。") from error
        return ModelExperimentRead(
            **saved.model_dump(), id=UUID(row.id), created_at=row.created_at, reused=reused
        )
