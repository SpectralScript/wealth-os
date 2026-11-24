"""固定评估的提交与授权，复用冻结配置和运行登记。"""

from typing import Any

from sqlalchemy.orm import Session

from app.application.dataset_execution import validate_dataset_sources
from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.program_runs import (
    EnvironmentCatalog,
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
    ExecutionRepository,
    submit_execution,
)
from app.application.source_control_contracts import (
    CatalogAccessError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
)
from app.core.time import now_china
from app.domain.dataset_readiness import freeze_check_input
from app.domain.factor_execution import OPERATION, FactorEvaluationSubmission, freeze_factor_input
from app.domain.program_run import IdempotencyConflictError


def require_factor_access(db: Session, record: ExecutionRecord) -> None:
    if record.run.runner.name == OPERATION:
        try:
            validate_dataset_sources(db, record)
        except (ValueError, CatalogAccessError) as error:
            raise ExecutionForbiddenError("固定评估的来源授权或冻结绑定已变化。") from error


def submit_factor_evaluation(
    service: InputConfigurations,
    principal: CatalogPrincipal,
    identifier: str,
    *,
    factor: str,
    horizon: int,
    direction: int,
    key: str,
    profiles: list[dict[str, Any]],
    catalog: EnvironmentCatalog,
    repository: ExecutionRepository,
    db: Session,
    queue: str,
    storage_available: bool,
) -> dict[str, Any]:
    service._require(principal, write=True)
    frozen = service.get(principal, identifier)
    if not frozen["dataset"] or frozen["snapshot"]["missing_inputs"]:
        raise InputConfigurationConflictError("请先保存包含所选因子和收益标签的固定 Dataset。")
    profile = next((item for item in profiles if item["operation"] == OPERATION), None)
    if profile is None:
        raise CatalogServiceUnavailableError("当前环境未准入固定因子评估。")
    if profile["execution_environment_id"] != frozen["snapshot"]["source_identity"]:
        raise InputConfigurationConflictError("当前源码环境与冻结输入不同，请另冻新配置。")
    try:
        check = freeze_check_input(
            frozen["id"],
            frozen["configuration_hash"],
            frozen["snapshot"],
            frozen["dataset_id"],
            frozen["dataset_workspace_key"],
        )
        command = FactorEvaluationSubmission(
            freeze_factor_input(
                check,
                snapshot_id=frozen["dataset"]["snapshot_id"],
                factor=factor,
                horizon=horizon,
                direction=direction,
            ),
            profile["profile_id"],
            key,
        )
        record, reused = submit_execution(
            repository,
            catalog,
            owner=principal.subject.removeprefix("user:"),
            active=True,
            command=command,
            now=now_china(),
            queue=queue,
            storage_available=storage_available,
            check_access=lambda value: require_factor_access(db, value),
        )
    except IdempotencyConflictError as error:
        raise InputConfigurationConflictError(str(error)) from error
    except ExecutionEnvironmentError as error:
        raise CatalogServiceUnavailableError(str(error)) from error
    except ExecutionForbiddenError as error:
        raise InputConfigurationConflictError(str(error)) from error
    except ValueError as error:
        raise CatalogValidationError(str(error)) from error
    return {"run_id": record.run.run_id, "reused": reused, "status": record.run.status.value}
