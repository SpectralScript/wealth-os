from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DataJob,
    DataProviderHealth,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
)


@dataclass(frozen=True)
class DataHubOverviewInputs:
    providers: list[DataProviderRecord]
    provider_by_code: dict[str, DataProviderRecord]
    health_by_provider: dict[str, DataProviderHealth]
    selections: list[DataSourceSelection]
    jobs: list[DataJob]
    open_issues: list[DataQualityIssue]


def load_datahub_overview_inputs(db: Session) -> DataHubOverviewInputs:
    providers = list(db.scalars(select(DataProviderRecord)).all())
    provider_by_code = {provider.code: provider for provider in providers}
    health_by_provider = {
        health.provider_code: health for health in db.scalars(select(DataProviderHealth)).all()
    }
    selections = list(
        db.scalars(
            select(DataSourceSelection).order_by(
                DataSourceSelection.dataset,
                DataSourceSelection.market,
                DataSourceSelection.priority,
            )
        )
    )
    jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at.desc())).all())
    open_issues = list(
        db.scalars(
            select(DataQualityIssue)
            .where(DataQualityIssue.status == "OPEN")
            .order_by(DataQualityIssue.created_at.desc())
        )
    )
    return DataHubOverviewInputs(
        providers=providers,
        provider_by_code=provider_by_code,
        health_by_provider=health_by_provider,
        selections=selections,
        jobs=jobs,
        open_issues=open_issues,
    )
