"""模型实验规格预检和固定业务记录入口。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal, get_input_configurations
from app.application.fixed_data import FixedDataCorruptionError
from app.application.input_configuration import InputConfigurationConflictError, InputConfigurations
from app.application.model_experiments import ModelExperiments
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionNotFoundError,
)
from app.application.quant_gateway import (
    QuantGateway,
    QuantGatewayArtifactError,
    QuantGatewayError,
    QuantGatewayInputError,
)
from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
)
from app.core.time import now_china
from app.db.session import get_db
from app.domain.model_baseline import OPERATION, ModelBaselineCreate, ModelBaselineDispatchRead
from app.domain.model_experiments import (
    ExperimentDatasetPage,
    ModelExperimentCreate,
    ModelExperimentPage,
    ModelExperimentPlan,
    ModelExperimentPreview,
    ModelExperimentRead,
)
from app.domain.program_run import IdempotencyConflictError
from app.infrastructure.program_runs.console import list_runs
from app.infrastructure.program_runs.model_baseline import submit_baseline
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.schemas.run_console import RunConsolePage

router = APIRouter(prefix="/model-experiments", tags=["model-experiments"])


def model_experiments(
    db: Annotated[Session, Depends(get_db)],
    configurations: Annotated[InputConfigurations, Depends(get_input_configurations)],
    gateway: Annotated[QuantGateway, Depends(get_quant_gateway)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> ModelExperiments:
    if not principal.roles:
        raise HTTPException(403, "当前账号无权查看模型实验。")
    return ModelExperiments(db, configurations, gateway, principal)


Experiments = Annotated[ModelExperiments, Depends(model_experiments)]


@contextmanager
def experiment_errors() -> Iterator[None]:
    try:
        yield
    except (ExecutionNotFoundError, CatalogNotFoundError) as error:
        raise HTTPException(404, str(error)) from error
    except (ExecutionForbiddenError, CatalogPermissionDeniedError) as error:
        raise HTTPException(403, str(error)) from error
    except (
        InputConfigurationConflictError,
        FixedDataCorruptionError,
        QuantGatewayArtifactError,
        IdempotencyConflictError,
    ) as error:
        raise HTTPException(409, str(error)) from error
    except (ExecutionEnvironmentError, CatalogServiceUnavailableError) as error:
        raise HTTPException(503, str(error)) from error
    except (QuantGatewayInputError, CatalogValidationError, ValueError) as error:
        raise HTTPException(422, str(error)) from error
    except QuantGatewayError as error:
        raise HTTPException(503, str(error)) from error


@router.get("/datasets", summary="分页查看本人可选的固定 Dataset")
def datasets(service: Experiments, cursor: UUID | None = None) -> ExperimentDatasetPage:
    with experiment_errors():
        return service.datasets(str(cursor or ""))


@router.post("/preflight", summary="预检模型与时间切分")
def preflight(plan: ModelExperimentPlan, service: Experiments) -> ModelExperimentPreview:
    with experiment_errors():
        return service.preflight(plan)


@router.post("", summary="登记已确认的固定实验规格")
def submit(payload: ModelExperimentCreate, service: Experiments) -> ModelExperimentRead:
    with experiment_errors():
        return service.submit(payload)


@router.get("", summary="分页查看本人模型实验")
def list_experiments(service: Experiments, cursor: UUID | None = None) -> ModelExperimentPage:
    return service.list(str(cursor or ""))


@router.get("/{experiment_id}", summary="回读本人固定模型实验")
def get_experiment(experiment_id: UUID, service: Experiments) -> ModelExperimentRead:
    with experiment_errors():
        return service.get(str(experiment_id))


@router.post("/{experiment_id}/runs", status_code=202, summary="派发本人固定基线训练与预测")
def start_baseline(
    experiment_id: UUID,
    request: ModelBaselineCreate,
    response: Response,
    service: Experiments,
    key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ],
) -> ModelBaselineDispatchRead:
    with experiment_errors():
        record, reused = submit_baseline(
            service,
            str(experiment_id),
            request.expected_snapshot_hash,
            key,
        )
        response.status_code = 200 if reused else 202
        return ModelBaselineDispatchRead(
            run_id=UUID(record.run.run_id), status=record.run.status, reused=reused
        )


@router.get("/{experiment_id}/runs", summary="查看本人的实验基线运行")
def baseline_runs(
    experiment_id: UUID,
    service: Experiments,
    before: Annotated[str | None, Query(max_length=256)] = None,
) -> RunConsolePage:
    with experiment_errors():
        service.get(str(experiment_id))
        return RunConsolePage.model_validate(
            list_runs(
                service.db,
                owner=service.owner,
                active=True,
                now=now_china(),
                limit=20,
                before=before,
                status=None,
                operation=OPERATION,
                domain_ref=str(experiment_id),
            )
        )
