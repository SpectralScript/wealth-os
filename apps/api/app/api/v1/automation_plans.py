"""本人策略运行计划的配置、人工启停和只读预检。"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.data_platform import get_fixed_data_browser
from app.api.v1.strategy_applications import Applications, application_errors
from app.application.automation_plans import AutomationPlans
from app.application.fixed_data import FixedDataBrowser
from app.core.config import get_settings
from app.core.time import now_china
from app.domain.automation_plans import (
    AutomationAvailability,
    AutomationNotices,
    AutomationOccurrencePage,
    AutomationOccurrenceRead,
    AutomationPlanPage,
    AutomationPlanRead,
    AutomationPlanSpec,
    AutomationPreview,
    AutomationPreviewRequest,
)
from app.infrastructure.program_runs.automation import automation_scheduler
from app.infrastructure.program_runs.automation_notices import notices
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.results import ManagedResults

router = APIRouter(prefix="/automation-plans", tags=["automation-plans"])


def automation_plans(
    applications: Applications,
    browser: Annotated[FixedDataBrowser, Depends(get_fixed_data_browser)],
) -> AutomationPlans:
    return AutomationPlans(applications, browser, FixedEnvironmentCatalog().entries)


Plans = Annotated[AutomationPlans, Depends(automation_plans)]


@router.get("", summary="查看本人运行计划")
def list_plans(
    service: Plans,
    cursor: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
    enabled: bool | None = None,
) -> AutomationPlanPage:
    with application_errors():
        return service.list(cursor, limit=limit, enabled=enabled)


@router.get("/{plan_id}", summary="回读本人固定运行计划")
def get_plan(plan_id: UUID, service: Plans) -> AutomationPlanRead:
    with application_errors():
        return service.get(plan_id)


@router.post("", summary="登记默认停用的研究计算计划")
def create_plan(payload: AutomationPlanSpec, service: Plans) -> AutomationPlanRead:
    with application_errors():
        return service.create(payload)


@router.put("/{plan_id}/availability", summary="人工启用或停用运行计划")
def set_availability(
    plan_id: UUID, payload: AutomationAvailability, service: Plans
) -> AutomationPlanRead:
    with application_errors():
        return service.set_availability(plan_id, payload)


@router.post("/{plan_id}/preview", summary="预检运行计划的计算请求")
def preview(plan_id: UUID, payload: AutomationPreviewRequest, service: Plans) -> AutomationPreview:
    with application_errors():
        return service.preview(plan_id, payload.at)


@router.get("/{plan_id}/occurrences", summary="分页查看本人计划的触发记录")
def occurrences(
    plan_id: UUID, service: Plans, before: date | None = None
) -> AutomationOccurrencePage:
    with application_errors():
        return automation_scheduler().list_occurrences(service, plan_id, before)


@router.get("/{plan_id}/notices", summary="核对本人计划的周期异常与站内通知")
def plan_notices(plan_id: UUID, service: Plans) -> AutomationNotices:
    with application_errors():
        return notices(
            service, plan_id, ManagedResults(get_settings().program_run_result_root), now_china()
        )


@router.post(
    "/{plan_id}/occurrences/{occurrence_id}/backfill", summary="人工补跑一次错过的计划触发"
)
def backfill(plan_id: UUID, occurrence_id: UUID, service: Plans) -> AutomationOccurrenceRead:
    with application_errors():
        return automation_scheduler().backfill(service, plan_id, occurrence_id)
