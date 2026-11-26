"""比较本人两条受管开发验证，并冻结对照引用。"""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.input_configuration import InputConfigurationConflictError
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_versions import EDITORS
from app.core.time import now_china
from app.domain.model_comparison import (
    ModelComparisonCreate,
    ModelComparisonListItem,
    ModelComparisonPage,
    ModelComparisonPair,
    ModelComparisonPreview,
    ModelComparisonRead,
    ModelComparisonRunOption,
    ModelComparisonRunPage,
    ModelComparisonSide,
    compare,
)
from app.domain.model_validation import OPERATION, ModelDevelopmentValidation, ModelValidationInput
from app.domain.program_run import ProgramRunStatus
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import MAX_BYTES, ResultPort, ResultUnavailable
from app.infrastructure.program_runs.strategy import require_run_result_access
from app.models.model_comparison import ModelComparison
from app.models.program_run import ProgramRunRecord
from app.services.auth import write_audit

PAGE_SIZE = 20


class ModelComparisons:
    def __init__(self, db: Session, results: ResultPort, principal: CatalogPrincipal) -> None:
        self.db = db
        self.results = results
        self.principal = principal
        self.owner = principal.subject.removeprefix("user:")

    def runs(self, cursor: str) -> ModelComparisonRunPage:
        model = ProgramRunRecord
        rows = self.db.execute(
            select(model.id, model.created_at, model.input_json)
            .where(
                model.owner_user_id == self.owner,
                model.snapshot["runner"]["name"].as_string() == OPERATION,
                model.status == ProgramRunStatus.SUCCEEDED.value,
                model.persist_result.is_(True),
                model.id > cursor,
            )
            .order_by(model.id)
            .limit(PAGE_SIZE + 1)
        ).all()
        items = []
        for row in rows[:PAGE_SIZE]:
            try:
                plan = ModelValidationInput.from_json(row.input_json).baseline.experiment.plan
            except ValueError:
                continue
            items.append(
                ModelComparisonRunOption(
                    run_id=UUID(row.id),
                    experiment_name=plan.name,
                    alpha=plan.parameters.alpha,
                    created_at=row.created_at,
                )
            )
        return ModelComparisonRunPage(
            items=items, next_cursor=UUID(rows[PAGE_SIZE - 1].id) if len(rows) > PAGE_SIZE else None
        )

    def preview(self, pair: ModelComparisonPair) -> ModelComparisonPreview:
        return compare(
            self._side(pair.baseline_validation_id),
            self._side(pair.candidate_validation_id),
        )

    def save(self, request: ModelComparisonCreate) -> ModelComparisonRead:
        if not self.principal.roles & EDITORS:
            raise ExecutionForbiddenError("当前账号无权保存模型比较。")
        preview = self.preview(request)
        if preview.comparison_hash != request.expected_comparison_hash:
            raise InputConfigurationConflictError("对照引用或比较口径已变化，请重新核对。")
        model = ModelComparison
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        statement = (
            insert(model)
            .values(
                id=str(uuid4()),
                owner_user_id=self.owner,
                baseline_validation_id=str(request.baseline_validation_id),
                candidate_validation_id=str(request.candidate_validation_id),
                comparison_hash=preview.comparison_hash,
                created_at=now_china(),
            )
            .on_conflict_do_nothing(index_elements=[model.owner_user_id, model.comparison_hash])
        )
        inserted = self.db.scalar(statement.returning(model.id))
        row = self.db.scalars(
            select(model).where(
                model.owner_user_id == self.owner, model.comparison_hash == preview.comparison_hash
            )
        ).one()
        if inserted:
            write_audit(
                self.db,
                "model_comparison.saved",
                "ModelComparison",
                "已保存固定开发验证对照。",
                self.owner,
                row.id,
                {
                    "comparison_hash": row.comparison_hash,
                    "baseline_validation_id": row.baseline_validation_id,
                    "candidate_validation_id": row.candidate_validation_id,
                    "differences": list(preview.differences),
                },
            )
        result = ModelComparisonRead(
            **preview.model_dump(),
            id=UUID(row.id),
            created_at=row.created_at,
            reused=inserted is None,
        )
        self.db.commit()
        return result

    def list(self, cursor: str) -> ModelComparisonPage:
        model = ModelComparison
        rows = self.db.scalars(
            select(model)
            .where(model.owner_user_id == self.owner, model.id > cursor)
            .order_by(model.id)
            .limit(PAGE_SIZE + 1)
        ).all()
        return ModelComparisonPage(
            items=[
                ModelComparisonListItem(
                    id=UUID(row.id),
                    created_at=row.created_at,
                    baseline_validation_id=UUID(row.baseline_validation_id),
                    candidate_validation_id=UUID(row.candidate_validation_id),
                )
                for row in rows[:PAGE_SIZE]
            ],
            next_cursor=UUID(rows[PAGE_SIZE - 1].id) if len(rows) > PAGE_SIZE else None,
        )

    def get(self, identifier: UUID) -> ModelComparisonRead:
        model = ModelComparison
        row = self.db.scalar(
            select(model).where(model.id == str(identifier), model.owner_user_id == self.owner)
        )
        if row is None:
            raise ExecutionNotFoundError("未找到该模型比较记录。")
        preview = self.preview(
            ModelComparisonPair(
                baseline_validation_id=UUID(row.baseline_validation_id),
                candidate_validation_id=UUID(row.candidate_validation_id),
            )
        )
        if row.comparison_hash != preview.comparison_hash:
            raise InputConfigurationConflictError("已保存的比较记录未通过原引用核验。")
        return ModelComparisonRead(
            **preview.model_dump(),
            id=identifier,
            created_at=row.created_at,
        )

    def _side(self, run_id: UUID) -> ModelComparisonSide:
        record = SqlExecutionRepository(self.db).owned(self.owner, str(run_id))
        if record is None or record.run.runner.name != OPERATION:
            raise ExecutionNotFoundError("未找到该开发验证运行。")
        reference = record.result_reference
        if record.run.status != ProgramRunStatus.SUCCEEDED or reference is None:
            raise InputConfigurationConflictError("请选择成功且已保存结果的开发验证。")
        require_run_result_access(self.db, record)
        report = ModelDevelopmentValidation.model_validate(
            self.results.read(record, max_bytes=MAX_BYTES)
        )
        baseline = ModelValidationInput.from_json(record.input_json).baseline
        try:
            return ModelComparisonSide(
                validation_run_id=run_id,
                validation_artifact_hash=str(reference["artifact_hash"]),
                validation_manifest_hash=str(reference["manifest_hash"]),
                experiment_id=baseline.experiment_id,
                experiment_name=baseline.experiment.plan.name,
                parameters=baseline.experiment.plan.parameters,
                random_seed=baseline.experiment.plan.random_seed,
                receipt=baseline.experiment.receipt,
                report=report,
            )
        except (KeyError, ValueError) as error:
            raise ResultUnavailable("开发验证制品引用无效。") from error
