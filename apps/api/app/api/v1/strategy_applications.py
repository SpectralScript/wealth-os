"""策略申请的预检、提交与本人回读。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal, get_input_configurations
from app.api.schemas.strategy_applications import (
    StrategyApplicationCreate,
    StrategyApplicationPage,
    StrategyApplicationRead,
    StrategyDatasetOptions,
    StrategyDispatchCreate,
    StrategyDispatchRead,
)
from app.api.v1.auth import get_current_user
from app.api.v1.strategy_versions import Directory, version_errors
from app.application.fixed_data import FixedDataCorruptionError
from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.program_runs import ExecutionEnvironmentError
from app.application.quant_gateway import QuantGateway, QuantGatewayError
from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogServiceUnavailableError,
    CatalogValidationError,
)
from app.application.strategy_applications import StrategyApplications
from app.core.time import now_china
from app.db.session import get_db
from app.domain.program_run import IdempotencyConflictError
from app.domain.strategy_applications import (
    StrategyApplicationConflict,
    StrategyExecutionPlan,
    StrategyInputError,
    StrategyPreflight,
)
from app.domain.strategy_runs import OPERATION
from app.infrastructure.program_runs.console import list_runs
from app.infrastructure.program_runs.strategy import submit_strategy_run
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.auth import User
from app.schemas.run_console import RunConsolePage

router = APIRouter(prefix="/strategy-applications", tags=["strategy-applications"])


def strategy_applications(
    db: Annotated[Session, Depends(get_db)],
    versions: Directory,
    configurations: Annotated[InputConfigurations, Depends(get_input_configurations)],
    gateway: Annotated[QuantGateway, Depends(get_quant_gateway)],
    user: Annotated[User, Depends(get_current_user)],
) -> StrategyApplications:
    if not user.roles:
        raise HTTPException(403, "当前账号没有策略访问权限。")
    principal = get_data_platform_principal(user)
    return StrategyApplications(db, versions, configurations, gateway, principal)


Applications = Annotated[StrategyApplications, Depends(strategy_applications)]


@contextmanager
def application_errors() -> Iterator[None]:
    with version_errors():
        try:
            yield
        except CatalogNotFoundError as error:
            raise HTTPException(404, str(error)) from error
        except CatalogPermissionDeniedError as error:
            raise HTTPException(403, str(error)) from error
        except (
            StrategyApplicationConflict,
            IdempotencyConflictError,
            InputConfigurationConflictError,
            FixedDataCorruptionError,
        ) as error:
            raise HTTPException(409, str(error)) from error
        except (StrategyInputError, CatalogValidationError) as error:
            raise HTTPException(422, str(error)) from error
        except (
            QuantGatewayError,
            CatalogServiceUnavailableError,
            ExecutionEnvironmentError,
        ) as error:
            raise HTTPException(503, str(error)) from error


@router.get("/datasets", summary="分页选择本人已保存的 Dataset")
def dataset_options(service: Applications, cursor: UUID | None = None) -> StrategyDatasetOptions:
    with application_errors():
        return StrategyDatasetOptions.model_validate(service.dataset_options(str(cursor or "")))


@router.post("/preflight", summary="预检策略计划并组装本次实际固定输入")
def preflight(plan: StrategyExecutionPlan, service: Applications) -> StrategyPreflight:
    with application_errors():
        return service.preflight(plan)


@router.post("", summary="登记已经确认的固定策略执行申请")
def submit(payload: StrategyApplicationCreate, service: Applications) -> StrategyApplicationRead:
    with application_errors():
        return StrategyApplicationRead.model_validate(
            service.submit(payload.plan, payload.expected_snapshot_hash)
        )


@router.get("", summary="分页查看本人已登记的策略执行申请")
def list_applications(service: Applications, cursor: UUID | None = None) -> StrategyApplicationPage:
    with application_errors():
        return StrategyApplicationPage.model_validate(service.list(str(cursor or "")))


@router.get("/{application_id}", summary="核验并回读本人申请的固定输入")
def get_application(application_id: UUID, service: Applications) -> StrategyApplicationRead:
    with application_errors():
        return StrategyApplicationRead.model_validate(service.get(str(application_id)))


@router.post("/{application_id}/runs", status_code=202, summary="派发本人固定策略申请")
def start_run(
    application_id: UUID,
    request: StrategyDispatchCreate,
    service: Applications,
    key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> StrategyDispatchRead:
    with application_errors():
        record, reused = submit_strategy_run(
            service, str(application_id), request.expected_snapshot_hash, key
        )
    return StrategyDispatchRead(
        run_id=UUID(record.run.run_id), status=record.run.status, reused=reused
    )


@router.get("/{application_id}/runs", summary="查看本人策略申请的宿主运行")
def application_runs(
    application_id: UUID,
    service: Applications,
    before: Annotated[str | None, Query(max_length=256)] = None,
) -> RunConsolePage:
    with application_errors():
        service.get(str(application_id))
        try:
            return RunConsolePage.model_validate(
                list_runs(
                    service.db,
                    owner=service.versions.owner,
                    active=True,
                    now=now_china(),
                    limit=20,
                    before=before,
                    status=None,
                    operation=OPERATION,
                    domain_ref=str(application_id),
                )
            )
        except ValueError as error:
            raise CatalogValidationError(str(error)) from error
