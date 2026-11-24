"""本人策略版本与受管制品目录。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.schemas.strategy_versions import (
    StrategyAvailabilityUpdate,
    StrategyDirectoryRead,
    StrategyRegistration,
    StrategyVersionRead,
)
from app.api.v1.auth import get_current_user
from app.api.v1.model_comparisons import comparison_errors
from app.application.model_adoptions import ModelAdoptions
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.source_control_contracts import CatalogPrincipal
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.model_adoption import ModelDecisionCommand, ModelDecisionPage, ModelDecisionRead
from app.domain.strategy_applications import StrategyApplicationConflict
from app.domain.strategy_versions import StrategyPackageError, StrategyPackageMissing
from app.infrastructure.program_runs.results import ManagedResults
from app.infrastructure.strategy_packages import StrategyPackages
from app.models import User

router = APIRouter(prefix="/strategy-versions", tags=["strategy-versions"])


def directory(
    user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]
) -> StrategyVersions:
    return StrategyVersions(
        db,
        StrategyPackages(get_settings().strategy_package_root),
        owner=user.id,
        roles=frozenset(role.code for role in user.roles),
    )


Directory = Annotated[StrategyVersions, Depends(directory)]


@contextmanager
def version_errors() -> Iterator[None]:
    try:
        yield
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except (ExecutionNotFoundError, StrategyPackageMissing) as error:
        raise HTTPException(404, str(error)) from error
    except StrategyVersionConflict as error:
        raise HTTPException(409, str(error)) from error
    except StrategyPackageError as error:
        raise HTTPException(503, str(error)) from error


@router.get("", summary="查看本人策略版本和已验真的受管制品")
def list_versions(
    service: Directory, offset: Annotated[int, Query(ge=0, le=2_147_483_647)] = 0
) -> StrategyDirectoryRead:
    return StrategyDirectoryRead.model_validate(service.list(offset))


@router.post("", summary="登记本人固定策略版本")
def register(payload: StrategyRegistration, service: Directory) -> StrategyVersionRead:
    with version_errors():
        return StrategyVersionRead.model_validate(service.register(payload.artifact_id))


@router.put("/{version_id}/availability", summary="启用或禁用本人策略版本")
def set_availability(
    version_id: UUID, payload: StrategyAvailabilityUpdate, service: Directory
) -> StrategyVersionRead:
    with version_errors():
        return StrategyVersionRead.model_validate(
            service.set_enabled(
                str(version_id),
                enabled=payload.enabled,
                revision=payload.revision,
            )
        )


def model_adoptions(
    service: Directory,
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> ModelAdoptions:
    if not principal.roles:
        raise HTTPException(403, "当前账号无权查看策略模型决定。")
    return ModelAdoptions(
        service, principal, ManagedResults(get_settings().program_run_result_root)
    )


Adoptions = Annotated[ModelAdoptions, Depends(model_adoptions)]


@router.get("/{version_id}/model-decisions", summary="查看策略版本的模型采用与回滚记录")
def model_decisions(
    version_id: UUID, service: Adoptions, before: Annotated[int | None, Query(ge=1)] = None
) -> ModelDecisionPage:
    with comparison_errors():
        try:
            return service.list(version_id, before)
        except StrategyApplicationConflict as error:
            raise HTTPException(409, str(error)) from error


@router.post("/{version_id}/model-decisions", status_code=201, summary="保存策略版本的人工模型决定")
def decide_model(
    version_id: UUID, command: ModelDecisionCommand, service: Adoptions
) -> ModelDecisionRead:
    with comparison_errors():
        try:
            return service.decide(version_id, command)
        except StrategyApplicationConflict as error:
            raise HTTPException(409, str(error)) from error
