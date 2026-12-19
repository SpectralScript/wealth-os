"""在现有 ProgramRun 生命周期复核申请、制品及固定来源。"""

import json
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.application.factor_execution import require_factor_access
from app.application.fixed_data import FixedDataCorruptionError
from app.application.input_configuration import InputConfigurations
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
    submit_execution,
)
from app.application.quant_gateway import QuantGatewayError
from app.application.source_control_contracts import CatalogAccessError, CatalogPrincipal
from app.application.strategy_applications import StrategyApplications
from app.application.strategy_versions import StrategyVersions
from app.core.config import get_settings
from app.core.time import now_china
from app.domain.execution_identity import canonical
from app.domain.strategy_applications import StrategyApplicationConflict, StrategyPreflight
from app.domain.strategy_runs import OPERATION, StrategyRunInput, StrategyRunSubmission
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.strategy_packages import StrategyPackages
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.auth import User


def submit_strategy_run(
    service: StrategyApplications, identifier: str, expected_hash: str, key: str
) -> tuple[ExecutionRecord, bool]:
    ready = service.require_current(identifier)
    if expected_hash != ready.snapshot_hash:
        raise StrategyApplicationConflict("申请摘要与已确认输入不同，请重新回读。")
    return enqueue_strategy_run(service, identifier, ready, key, now=now_china())


def enqueue_strategy_run(
    service: StrategyApplications,
    identifier: str,
    ready: StrategyPreflight,
    key: str,
    *,
    now: datetime,
    profile_id: str | None = None,
    automation_plan_ref: str | None = None,
    commit: bool = True,
) -> tuple[ExecutionRecord, bool]:
    settings = get_settings()
    catalog = FixedEnvironmentCatalog()
    candidate = next(
        (
            item
            for item in catalog.entries()
            if item["operation"] == OPERATION
            and (profile_id is None or item["profile_id"] == profile_id)
        ),
        None,
    )
    if (
        candidate is None
        or candidate["execution_environment_id"] != ready.snapshot.receipt.source_identity
        or not candidate["dispatch_enabled"]
        or not settings.program_run_dispatch_enabled
    ):
        raise ExecutionEnvironmentError("当前源码环境没有准入策略派发。")
    values = StrategyRunInput.model_validate(
        {**ready.model_dump(mode="json"), "application_id": identifier}
    )
    submission = StrategyRunSubmission(
        canonical(values.model_dump(mode="json")), candidate["profile_id"], key
    )
    return submit_execution(
        SqlExecutionRepository(service.db),
        catalog,
        owner=service.versions.owner,
        active=True,
        command=submission,
        now=now,
        queue=settings.celery_research_queue,
        storage_available=settings.program_run_result_root is not None,
        automation_plan_ref=automation_plan_ref,
        commit=commit,
    )


def strategy_service_for_owner(db: Session, owner: str) -> StrategyApplications:
    user = db.get(User, owner, populate_existing=True)
    if user is None or not user.is_active or not user.roles:
        raise ExecutionForbiddenError("申请主体已失去执行或读取权限。")
    roles = frozenset(role.code for role in user.roles)
    gateway = get_quant_gateway()
    return StrategyApplications(
        db,
        StrategyVersions(
            db, StrategyPackages(get_settings().strategy_package_root), owner=owner, roles=roles
        ),
        InputConfigurations(lambda: Session(bind=db.get_bind()), gateway),
        gateway,
        CatalogPrincipal(subject=f"user:{owner}", roles=roles),
    )


def require_strategy_access(db: Session, record: ExecutionRecord, *, execute: bool) -> None:
    if record.run.runner.name != OPERATION:
        return
    try:
        inputs = StrategyRunInput.from_json(record.input_json)
        identifier = str(inputs.application_id)
        if identifier != record.run.domain_run_ref:
            raise StrategyApplicationConflict("运行未绑定原策略申请。")
        service = strategy_service_for_owner(db, record.run.owner_ref)
        if execute:
            current = service.require_current(identifier)
            if json.loads(record.environment_json)["execution_environment_id"] != (
                current.snapshot.receipt.source_identity
            ):
                raise StrategyApplicationConflict("策略冻结环境与申请不同。")
        else:
            saved = service.get(identifier)
            current = StrategyPreflight.model_validate(
                {key: saved[key] for key in ("plan", "snapshot", "snapshot_hash")}
            )
            _require_sources(service, current)
            if current.snapshot.model_binding is not None:
                from app.application.model_adoptions import require_model_binding_access

                require_model_binding_access(
                    db, record.run.owner_ref, current.snapshot.model_binding
                )
        if current.snapshot_hash != inputs.snapshot_hash:
            raise StrategyApplicationConflict("运行使用的申请摘要不同。")
    except (
        ValueError,
        KeyError,
        TypeError,
        CatalogAccessError,
        QuantGatewayError,
        FixedDataCorruptionError,
    ) as error:
        raise ExecutionForbiddenError("策略申请、制品或固定来源已失效，不能继续消费。") from error


def _require_sources(service: StrategyApplications, current: StrategyPreflight) -> None:
    for expected in current.snapshot.datasets.values():
        found: dict[str, Any] = service.configurations.get(
            service.principal,
            str(expected.configuration_id),
            include_dataset=False,
            historical_values=True,
        )
        if (
            found["configuration_hash"] != expected.configuration_hash
            or found["dataset_id"] != expected.dataset_id
            or found["dataset_workspace_key"] != expected.workspace_key
        ):
            raise StrategyApplicationConflict("固定 Dataset 绑定已变化。")


def require_run_source_access(db: Session, record: ExecutionRecord, *, execute: bool) -> None:
    from app.infrastructure.program_runs.fixed_backtest import require_backtest_access
    from app.infrastructure.program_runs.model_baseline import require_baseline_access
    from app.infrastructure.program_runs.model_validation import require_model_validation_access

    require_strategy_access(db, record, execute=execute)
    require_backtest_access(db, record, execute=execute)
    require_baseline_access(db, record, execute=execute)
    require_model_validation_access(db, record, execute=execute)


def require_run_result_access(db: Session, record: ExecutionRecord) -> None:
    require_factor_access(db, record)
    require_run_source_access(db, record, execute=False)
