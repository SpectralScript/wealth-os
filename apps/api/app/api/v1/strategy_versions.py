"""本人策略版本与受管制品目录。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.schemas.strategy_versions import (
    StrategyAvailabilityUpdate,
    StrategyDirectoryRead,
    StrategyRegistration,
    StrategyVersionRead,
)
from app.api.v1.auth import get_current_user
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.strategy_versions import StrategyPackageError, StrategyPackageMissing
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
