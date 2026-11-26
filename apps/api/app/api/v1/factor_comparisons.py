"""本人固定因子运行的比较与筛选视图。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.factor_comparison import FactorComparisonConflict, FactorComparisons
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.core.config import get_settings
from app.db.session import get_db
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
)
from app.models import User
from app.schemas.factor_comparison import (
    FactorComparisonRead,
    FactorComparisonSave,
    FactorComparisonViewRead,
)

router = APIRouter(prefix="/factor-comparisons", tags=["factor-comparisons"])


def comparisons(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> FactorComparisons:
    return FactorComparisons(
        db,
        ManagedResults(get_settings().program_run_result_root),
        owner=user.id,
        active=user.is_active,
    )


Comparisons = Annotated[FactorComparisons, Depends(comparisons)]


@contextmanager
def comparison_errors() -> Iterator[None]:
    try:
        yield
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ExecutionForbiddenError as error:
        raise HTTPException(403, str(error)) from error
    except FactorComparisonConflict as error:
        raise HTTPException(409, str(error)) from error
    except ResultUnavailable as error:
        raise HTTPException(410, str(error)) from error
    except ResultTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except IsolationUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.get("/views", summary="查看本人最近保存的筛选视图")
def recent_views(service: Comparisons) -> list[FactorComparisonViewRead]:
    return [FactorComparisonViewRead.model_validate(row) for row in service.recent()]


@router.get("", summary="核对两条本人固定因子结果的可比性")
def compare(left: UUID, right: UUID, service: Comparisons) -> FactorComparisonRead:
    with comparison_errors():
        return FactorComparisonRead.model_validate(service.compare(str(left), str(right)))


@router.put("/view", summary="保存本人对两条可比运行的筛选与判断")
def save_view(
    left: UUID, right: UUID, payload: FactorComparisonSave, service: Comparisons
) -> FactorComparisonViewRead:
    with comparison_errors():
        return FactorComparisonViewRead.model_validate(
            service.save(str(left), str(right), payload.model_dump())
        )
