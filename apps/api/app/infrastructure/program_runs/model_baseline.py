"""复用宿主 ProgramRun 派发并核对原实验与固定数据的访问权。"""

import json

from sqlalchemy.orm import Session

from app.application.fixed_data import FixedDataCorruptionError
from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.model_experiments import ModelExperiments
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
    submit_execution,
)
from app.application.quant_gateway import QuantGatewayError
from app.application.source_control_contracts import CatalogAccessError, CatalogPrincipal
from app.application.strategy_versions import EDITORS
from app.core.config import get_settings
from app.core.time import now_china
from app.domain.execution_identity import canonical
from app.domain.model_baseline import OPERATION, ModelBaselineInput, ModelBaselineSubmission
from app.domain.model_experiments import ModelExperimentPreview
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.auth import User


def freeze(service: ModelExperiments, identifier: str) -> ModelBaselineInput:
    saved = service.get(identifier)
    preview = ModelExperimentPreview.model_validate(
        saved.model_dump(exclude={"id", "created_at", "reused"})
    )
    binding = service.binding(preview.plan)
    if (
        binding["configuration_hash"] != preview.configuration_hash
        or binding["snapshot"]["source_identity"] != preview.receipt.source_identity
    ):
        raise InputConfigurationConflictError("固定数据绑定或源码身份与实验规格不同。")
    return ModelBaselineInput(
        experiment_id=saved.id, workspace_key=binding["dataset_workspace_key"], experiment=preview
    )


def submit_baseline(
    service: ModelExperiments, identifier: str, expected_hash: str, key: str
) -> tuple[ExecutionRecord, bool]:
    if not service.principal.roles & EDITORS:
        raise ExecutionForbiddenError("当前账号无权派发基线训练。")
    inputs = freeze(service, identifier)
    if inputs.experiment.snapshot_hash != expected_hash:
        raise InputConfigurationConflictError("实验规格摘要不同，请重新回读。")
    settings = get_settings()
    catalog = FixedEnvironmentCatalog()
    profile = next((item for item in catalog.entries() if item["operation"] == OPERATION), None)
    if (
        not settings.program_run_dispatch_enabled
        or profile is None
        or not profile["dispatch_enabled"]
        or profile["execution_environment_id"] != inputs.experiment.receipt.source_identity
    ):
        raise ExecutionEnvironmentError("当前源码环境未准入固定基线派发。")
    return submit_execution(
        SqlExecutionRepository(service.db),
        catalog,
        owner=service.owner,
        active=True,
        command=ModelBaselineSubmission(
            canonical(inputs.model_dump(mode="json")), profile["profile_id"], key
        ),
        now=now_china(),
        queue=settings.celery_research_queue,
        storage_available=settings.program_run_result_root is not None,
    )


def require_baseline_access(db: Session, record: ExecutionRecord, *, execute: bool) -> None:
    if record.run.runner.name != OPERATION:
        return
    try:
        owner = record.run.owner_ref
        user = db.get(User, owner, populate_existing=True)
        if user is None or not user.is_active or not user.roles:
            raise ExecutionForbiddenError("运行所属账号不可用。")
        roles = frozenset(role.code for role in user.roles)
        if execute and not roles & EDITORS:
            raise ExecutionForbiddenError("当前角色不可执行模型训练。")
        gateway = get_quant_gateway()
        service = ModelExperiments(
            db,
            InputConfigurations(lambda: Session(bind=db.get_bind()), gateway),
            gateway,
            CatalogPrincipal(f"user:{owner}", roles),
        )
        inputs = ModelBaselineInput.from_json(record.input_json)
        identifier = str(inputs.experiment_id)
        if (
            record.run.domain_run_ref != identifier
            or freeze(service, identifier) != inputs
            or json.loads(record.environment_json)["execution_environment_id"]
            != inputs.experiment.receipt.source_identity
        ):
            raise ExecutionForbiddenError("基线运行绑定的实验、来源或环境已变化。")
    except (
        ValueError,
        TypeError,
        KeyError,
        CatalogAccessError,
        FixedDataCorruptionError,
        QuantGatewayError,
    ) as error:
        raise ExecutionForbiddenError("基线实验或固定数据的授权与身份已失效。") from error
