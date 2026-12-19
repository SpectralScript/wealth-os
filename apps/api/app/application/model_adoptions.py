"""把经过签收的模型证据绑定到本人的策略版本。"""

from uuid import UUID, uuid4

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.model_comparisons import ModelComparisons
from app.application.program_runs import (
    ExecutionForbiddenError,
    ExecutionNotFoundError,
    ExecutionRecord,
)
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_versions import StrategyVersions
from app.core.time import ensure_china_timezone, now_china
from app.domain.execution_identity import canonical
from app.domain.model_adoption import (
    ModelDecisionCommand,
    ModelDecisionPage,
    ModelDecisionRead,
    ModelResultReference,
    ModelUseState,
    StrategyModelBinding,
)
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_baseline import BaselineReceipt
from app.domain.model_validation import OPERATION as VALIDATION_OPERATION
from app.domain.model_validation import ModelDevelopmentValidation
from app.domain.program_run import ProgramRunStatus
from app.domain.strategy_applications import StrategyApplicationConflict
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import MAX_BYTES, ResultPort
from app.infrastructure.program_runs.strategy import require_run_result_access
from app.models.strategy_model_decision import StrategyModelDecision
from app.services.auth import write_audit

PAGE_SIZE = 20


def _decisions(version_id: str) -> Select[tuple[StrategyModelDecision]]:
    return select(StrategyModelDecision).where(
        StrategyModelDecision.strategy_version_id == version_id
    )


def _latest(db: Session, version_id: str) -> StrategyModelDecision | None:
    return db.scalar(
        _decisions(version_id).order_by(StrategyModelDecision.revision.desc()).limit(1)
    )


def _binding(row: StrategyModelDecision) -> StrategyModelBinding:
    try:
        binding = StrategyModelBinding.model_validate_json(row.binding_json)
        if binding.decision_id != UUID(row.id) or binding.model_hash != row.model_hash:
            raise ValueError("引用与决定索引不同。")
        return binding
    except ValueError as error:
        raise StrategyApplicationConflict("模型决定引用无法验真。") from error


def require_model_binding_access(
    db: Session, owner: str, binding: StrategyModelBinding
) -> ExecutionRecord:
    validation = SqlExecutionRepository(db).owned(owner, str(binding.validation_run_id))
    if (
        validation is None
        or validation.run.runner.name != VALIDATION_OPERATION
        or validation.run.status != ProgramRunStatus.SUCCEEDED
        or validation.run.domain_run_ref != str(binding.baseline_run_id)
        or (validation.result_reference or {}).get("artifact_hash")
        != binding.validation_artifact_hash
    ):
        raise StrategyApplicationConflict("固定模型的开发验证引用已失效。")
    require_run_result_access(db, validation)
    return validation


def active_model_binding(db: Session, owner: str, version_id: str) -> StrategyModelBinding | None:
    event = _latest(db, version_id)
    if event is None:
        return None
    if event.status != "active":
        raise StrategyApplicationConflict("当前模型已暂停或退役，请先选择可用版本。")
    binding = _binding(event)
    require_model_binding_access(db, owner, binding)
    return binding


class ModelAdoptions:
    def __init__(
        self, versions: StrategyVersions, principal: CatalogPrincipal, results: ResultPort
    ) -> None:
        self.versions = versions
        self.db = versions.db
        self.results = results
        self.comparisons = ModelComparisons(self.db, results, principal)

    def list(self, version_id: UUID, before: int | None) -> ModelDecisionPage:
        key = str(version_id)
        self.versions.owned(key)
        current = _latest(self.db, key)
        rows_query = _decisions(key)
        if before is not None:
            rows_query = rows_query.where(StrategyModelDecision.revision < before)
        rows = self.db.scalars(
            rows_query.order_by(StrategyModelDecision.revision.desc()).limit(PAGE_SIZE + 1)
        ).all()
        return ModelDecisionPage(
            current=self._read(current) if current is not None else None,
            items=[self._read(row) for row in rows[:PAGE_SIZE]],
            next_before=rows[PAGE_SIZE - 1].revision if len(rows) > PAGE_SIZE else None,
        )

    def decide(self, version_id: UUID, command: ModelDecisionCommand) -> ModelDecisionRead:
        if not self.versions.can_manage:
            raise ExecutionForbiddenError("当前账号无权记录模型采用决定。")
        key = str(version_id)
        version = self.versions.owned(key, lock=True)
        current = _latest(self.db, key)
        revision = current.revision if current is not None else 0
        if command.expected_revision != revision:
            raise StrategyApplicationConflict("模型决定已更新，请刷新后重新确认。")
        identifier = uuid4()
        status: ModelUseState = "active"
        if command.action == "adopt":
            assert command.comparison_id is not None and command.side is not None
            binding = self._from_comparison(command.comparison_id, command.side, identifier)
        elif command.action == "rollback":
            target = self.db.scalar(
                _decisions(key).where(
                    StrategyModelDecision.id == str(command.target_adoption_id),
                    StrategyModelDecision.action == "adopt",
                )
            )
            if target is None:
                raise ExecutionNotFoundError("未找到该策略版本的历史采用记录。")
            old = _binding(target)
            self._verify_historical_binding(old)
            binding = old.model_copy(update={"decision_id": identifier})
        else:
            if (
                current is None
                or current.status == "retired"
                or (command.action == "pause" and current.status != "active")
            ):
                raise StrategyApplicationConflict("当前模型状态无法执行这项决定。")
            status = "paused" if command.action == "pause" else "retired"
            binding = _binding(current).model_copy(update={"decision_id": identifier})
        if status == "active":
            if binding.source_identity != version.receipt.get("source_identity"):
                raise StrategyApplicationConflict("策略版本与模型的源码环境不同。")
            retired = self.db.scalar(
                _decisions(key)
                .where(
                    StrategyModelDecision.model_hash == binding.model_hash,
                    StrategyModelDecision.status == "retired",
                )
                .limit(1)
            )
            if retired is not None:
                raise StrategyApplicationConflict("该模型版本已退役，请选择其他模型版本。")
            if current is not None and current.status == "active":
                fixed = _binding(current)
                if (binding.model_hash, binding.prediction_hash) == (
                    fixed.model_hash,
                    fixed.prediction_hash,
                ):
                    raise StrategyApplicationConflict("当前策略已采用这份模型及预测。")
        model = StrategyModelDecision
        created_at = now_china()
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        inserted = self.db.scalar(
            insert(model)
            .values(
                id=str(identifier),
                strategy_version_id=key,
                revision=revision + 1,
                status=status,
                action=command.action,
                model_hash=binding.model_hash,
                reason=command.reason,
                binding_json=canonical(binding.model_dump(mode="json")),
                created_at=created_at,
            )
            .on_conflict_do_nothing(index_elements=[model.strategy_version_id, model.revision])
            .returning(model.id)
        )
        if inserted is None:
            raise StrategyApplicationConflict("模型决定已更新，请刷新后重新确认。")
        write_audit(
            self.db,
            f"strategy_model.{command.action}",
            "StrategyModelDecision",
            "已记录策略模型人工决定。",
            self.versions.owner,
            str(identifier),
            {
                "strategy_version_id": key,
                "revision": revision + 1,
                "model_hash": binding.model_hash,
                "adoption_id": str(binding.adoption_id),
            },
        )
        response = ModelDecisionRead(
            id=identifier,
            revision=revision + 1,
            action=command.action,
            status=status,
            reason=command.reason,
            binding=binding,
            created_at=created_at,
        )
        self.db.commit()
        return response

    def _from_comparison(
        self, comparison_id: UUID, side: str, adoption_id: UUID
    ) -> StrategyModelBinding:
        comparison = self.comparisons.get(comparison_id)
        selected = comparison.baseline if side == "baseline" else comparison.candidate
        report = selected.report
        reference, receipt = self._baseline_evidence(report, selected.receipt.dataset_id)
        return StrategyModelBinding.model_validate(
            {
                "decision_id": adoption_id,
                "adoption_id": adoption_id,
                "comparison_id": comparison_id,
                "side": side,
                "validation_run_id": selected.validation_run_id,
                "validation_artifact_hash": selected.validation_artifact_hash,
                "baseline_run_id": report.baseline_run_id,
                "baseline_reference": reference,
                "source_identity": selected.receipt.source_identity,
                "source_dataset_id": receipt.source_dataset_id,
                "model_hash": receipt.model_hash,
                "prediction_hash": receipt.prediction_hash,
                "reliability_status": report.reliability_status,
            }
        )

    def _verify_historical_binding(self, binding: StrategyModelBinding) -> None:
        validation = require_model_binding_access(self.db, self.versions.owner, binding)
        report = ModelDevelopmentValidation.model_validate(
            self.results.read(validation, max_bytes=MAX_BYTES)
        )
        reference, receipt = self._baseline_evidence(report, binding.source_dataset_id)
        if (
            report.baseline_run_id != binding.baseline_run_id
            or reference != binding.baseline_reference
            or (receipt.model_hash, receipt.prediction_hash)
            != (binding.model_hash, binding.prediction_hash)
        ):
            raise StrategyApplicationConflict("历史采用引用已变化。")

    def _baseline_evidence(
        self, report: ModelDevelopmentValidation, dataset_id: str
    ) -> tuple[ModelResultReference, BaselineReceipt]:
        source = SqlExecutionRepository(self.db).owned(
            self.versions.owner, str(report.baseline_run_id)
        )
        if (
            source is None
            or source.run.runner.name != BASELINE_OPERATION
            or source.run.status != ProgramRunStatus.SUCCEEDED
            or not source.result_reference
            or source.result_reference.get("artifact_hash") != report.baseline_artifact_hash
        ):
            raise StrategyApplicationConflict("原训练运行或固定制品已失效。")
        payload = self.results.read(source, max_bytes=MAX_BYTES)
        receipt = BaselineReceipt.model_validate(payload["receipt"])
        if (
            receipt.model_hash != report.model_hash
            or receipt.prediction_hash != report.prediction_hash
            or receipt.source_dataset_id != dataset_id
            or receipt.prediction_dataset_id != report.prediction_dataset_id
        ):
            raise StrategyApplicationConflict("原训练及预测制品与开发验证不同。")
        return ModelResultReference.model_validate(source.result_reference), receipt

    @staticmethod
    def _read(row: StrategyModelDecision) -> ModelDecisionRead:
        return ModelDecisionRead.model_validate(
            {
                "id": row.id,
                "revision": row.revision,
                "action": row.action,
                "status": row.status,
                "reason": row.reason,
                "binding": _binding(row),
                "created_at": ensure_china_timezone(row.created_at),
            }
        )
