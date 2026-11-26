"""本人开发验证对照的预览、保存与回读。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1.model_experiments import experiment_errors
from app.application.model_comparisons import ModelComparisons
from app.application.source_control_contracts import CatalogPrincipal
from app.core.config import get_settings
from app.db.session import get_db
from app.domain.model_comparison import (
    ModelComparisonCreate,
    ModelComparisonPage,
    ModelComparisonPair,
    ModelComparisonPreview,
    ModelComparisonRead,
    ModelComparisonRunPage,
)
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.results import (
    ManagedResults,
    ResultTooLarge,
    ResultUnavailable,
)

router = APIRouter(prefix="/model-comparisons", tags=["model-comparisons"])


def model_comparisons(
    db: Annotated[Session, Depends(get_db)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> ModelComparisons:
    if not principal.roles:
        raise HTTPException(403, "当前账号无权查看模型比较。")
    return ModelComparisons(db, ManagedResults(get_settings().program_run_result_root), principal)


Comparisons = Annotated[ModelComparisons, Depends(model_comparisons)]


@contextmanager
def comparison_errors() -> Iterator[None]:
    with experiment_errors():
        try:
            yield
        except ResultTooLarge as error:
            raise HTTPException(413, str(error)) from error
        except ResultUnavailable as error:
            raise HTTPException(410, str(error)) from error
        except IsolationUnavailable as error:
            raise HTTPException(503, str(error)) from error


@router.get("/runs", summary="查看本人可选的开发验证运行")
def runs(service: Comparisons, cursor: UUID | None = None) -> ModelComparisonRunPage:
    return service.runs(str(cursor or ""))


@router.post("/preview", summary="核对两条固定开发验证的比较口径")
def preview(payload: ModelComparisonPair, service: Comparisons) -> ModelComparisonPreview:
    with comparison_errors():
        return service.preview(payload)


@router.post("", summary="保存已核对的固定验证对照")
def save(payload: ModelComparisonCreate, service: Comparisons) -> ModelComparisonRead:
    with comparison_errors():
        return service.save(payload)


@router.get("", summary="查看本人模型比较记录")
def history(service: Comparisons, cursor: UUID | None = None) -> ModelComparisonPage:
    return service.list(str(cursor or ""))


@router.get("/{comparison_id}", summary="验真并回读本人固定验证对照")
def detail(comparison_id: UUID, service: Comparisons) -> ModelComparisonRead:
    with comparison_errors():
        return service.get(comparison_id)
