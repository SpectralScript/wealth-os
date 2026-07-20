from datetime import datetime
from typing import cast

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models import DataJob
from app.schemas.datahub import DataJobRead, DataJobSummaryRead, DataJobWorkbenchRead


def query_data_jobs(
    db: Session,
    *,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    limit: int,
) -> list[DataJobRead]:
    statement = select(DataJob).order_by(DataJob.created_at.desc()).limit(limit)
    if provider_code is not None:
        statement = statement.where(DataJob.provider_code == provider_code)
    if dataset is not None:
        statement = statement.where(DataJob.dataset == dataset)
    if status_filter is not None:
        statement = statement.where(DataJob.status == status_filter)
    return [DataJobRead.model_validate(job) for job in db.scalars(statement)]


def query_data_job_workbench(
    db: Session,
    *,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    job_type: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> DataJobWorkbenchRead:
    conditions = build_data_job_workbench_conditions(
        provider_code=provider_code,
        dataset=dataset,
        status_filter=status_filter,
        job_type=job_type,
        search=search,
    )

    total_statement = select(func.count(DataJob.id))
    items_statement = (
        select(DataJob).order_by(DataJob.created_at.desc()).limit(limit).offset(offset)
    )
    if conditions:
        total_statement = total_statement.where(*conditions)
        items_statement = items_statement.where(*conditions)

    total = db.scalar(total_statement) or 0
    items = list(db.scalars(items_statement))

    summary_statement = select(
        func.coalesce(
            func.sum(case((DataJob.status.in_(("running", "syncing")), 1), else_=0)),
            0,
        ).label("running_count"),
        func.coalesce(
            func.sum(case((DataJob.status == "failed", 1), else_=0)),
            0,
        ).label("failed_count"),
        func.coalesce(
            func.sum(case((DataJob.status.in_(("queued", "pending")), 1), else_=0)),
            0,
        ).label("queued_count"),
        func.coalesce(
            func.sum(case((DataJob.status == "completed", 1), else_=0)),
            0,
        ).label("completed_count"),
        func.max(case((DataJob.status == "completed", DataJob.finished_at), else_=None)).label(
            "latest_success_at"
        ),
    )
    if conditions:
        summary_statement = summary_statement.where(*conditions)
    summary_row = db.execute(summary_statement).one()._mapping

    return DataJobWorkbenchRead(
        items=[DataJobRead.model_validate(item) for item in items],
        total=total,
        summary=DataJobSummaryRead(
            running_count=int(summary_row["running_count"] or 0),
            failed_count=int(summary_row["failed_count"] or 0),
            queued_count=int(summary_row["queued_count"] or 0),
            completed_count=int(summary_row["completed_count"] or 0),
            latest_success_at=cast(datetime | None, summary_row["latest_success_at"]),
        ),
        limit=limit,
        offset=offset,
    )


def build_data_job_workbench_conditions(
    *,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    job_type: str | None,
    search: str | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if provider_code:
        conditions.append(DataJob.provider_code == provider_code)
    if dataset:
        conditions.append(DataJob.dataset == dataset)
    if status_filter:
        conditions.append(DataJob.status == status_filter)
    if job_type:
        conditions.append(DataJob.job_type == job_type)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                DataJob.job_code.ilike(pattern),
                DataJob.dataset.ilike(pattern),
                DataJob.provider_code.ilike(pattern),
                DataJob.error_message.ilike(pattern),
            )
        )
    return conditions
