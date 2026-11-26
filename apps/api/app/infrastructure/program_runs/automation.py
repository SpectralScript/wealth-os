"""组合周期计划和既有策略运行提交、队列发件箱。"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.application.automation_plans import AutomationPlans
from app.application.automation_scheduler import AutomationScheduler
from app.application.fixed_data import FixedDataBrowser
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.domain.automation_plans import AutomationPlanRead
from app.domain.strategy_applications import StrategyPreflight
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.strategy import (
    enqueue_strategy_run,
    strategy_service_for_owner,
)


def plans_for_owner(db: Session, owner: str) -> AutomationPlans:
    service = strategy_service_for_owner(db, owner)
    settings = get_settings()
    secret = (
        settings.data_query_receipt_signing_secret.get_secret_value()
        if settings.data_query_receipt_signing_secret
        else settings.jwt_secret_key
    )
    return AutomationPlans(
        service,
        FixedDataBrowser(lambda: Session(bind=db.get_bind()), service.gateway, secret),
        FixedEnvironmentCatalog().entries,
    )


def enqueue_occurrence(
    plans: AutomationPlans,
    plan: AutomationPlanRead,
    checked: StrategyPreflight,
    occurrence_id: str,
    at: datetime,
) -> str:
    service = plans.applications
    application = service.stage(checked)
    run, _ = enqueue_strategy_run(
        service,
        application["id"],
        checked,
        f"automation:{occurrence_id}",
        now=at,
        profile_id=plan.spec.profile_id,
        automation_plan_ref=str(plan.id),
        commit=False,
    )
    return run.run.run_id


def automation_scheduler() -> AutomationScheduler:
    return AutomationScheduler(SessionLocal, plans_for_owner, enqueue_occurrence)
