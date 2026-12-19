"""通过同一 ProgramRun 派发验证并继承基线的数据授权。"""

import json
from uuid import UUID

from sqlalchemy.orm import Session

from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
    submit_execution,
)
from app.core.config import get_settings
from app.core.time import now_china
from app.domain.execution_identity import canonical
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_baseline import ModelBaselineInput
from app.domain.model_validation import OPERATION, ModelValidationInput, ModelValidationSubmission
from app.domain.program_run import ProgramRunStatus, ProgramRunTransitionError
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.model_baseline import require_baseline_access
from app.infrastructure.program_runs.repository import SqlExecutionRepository


def submit_model_validation(
    db: Session, source: ExecutionRecord, expected_artifact_hash: str, key: str
) -> tuple[ExecutionRecord, bool]:
    if (
        source.run.runner.name != BASELINE_OPERATION
        or source.run.status != ProgramRunStatus.SUCCEEDED
        or source.result_reference is None
        or source.result_reference["artifact_hash"] != expected_artifact_hash
    ):
        raise ProgramRunTransitionError("请先确认本人已成功保存的基线结果引用。")
    require_baseline_access(db, source, execute=True)
    baseline = ModelBaselineInput.from_json(source.input_json)
    settings = get_settings()
    catalog = FixedEnvironmentCatalog()
    profile = next((item for item in catalog.entries() if item["operation"] == OPERATION), None)
    if (
        not settings.program_run_dispatch_enabled
        or profile is None
        or not profile["dispatch_enabled"]
        or profile["execution_environment_id"] != baseline.experiment.receipt.source_identity
    ):
        raise ExecutionEnvironmentError("当前源码环境未准入开发验证。")
    inputs = ModelValidationInput(
        baseline_run_id=UUID(source.run.run_id),
        baseline_reference=source.result_reference,
        baseline=baseline,
    )
    return submit_execution(
        SqlExecutionRepository(db),
        catalog,
        owner=source.run.owner_ref,
        active=True,
        command=ModelValidationSubmission(
            canonical(inputs.model_dump(mode="json")), profile["profile_id"], key
        ),
        now=now_china(),
        queue=settings.celery_research_queue,
        storage_available=settings.program_run_result_root is not None,
        check_access=lambda record: require_model_validation_access(db, record, execute=True),
    )


def require_model_validation_access(db: Session, record: ExecutionRecord, *, execute: bool) -> None:
    if record.run.runner.name != OPERATION:
        return
    try:
        inputs = ModelValidationInput.from_json(record.input_json)
        source_id = str(inputs.baseline_run_id)
        source = SqlExecutionRepository(db).owned(record.run.owner_ref, source_id)
        if (
            source is None
            or source_id != record.run.domain_run_ref
            or source.run.runner.name != BASELINE_OPERATION
            or source.run.status != ProgramRunStatus.SUCCEEDED
            or source.result_reference != inputs.baseline_reference
            or ModelBaselineInput.from_json(source.input_json) != inputs.baseline
            or json.loads(record.environment_json)["execution_environment_id"]
            != inputs.baseline.experiment.receipt.source_identity
        ):
            raise ValueError("验证与原基线输入、制品或环境不同。")
        require_baseline_access(db, source, execute=execute)
    except (ValueError, TypeError, KeyError) as error:
        raise ExecutionForbiddenError("验证所需的原基线或固定数据已失效。") from error
