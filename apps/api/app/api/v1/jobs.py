from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.jobs import (
    JobRunNotFoundError,
    cancel_job_run_use_case,
    query_job_run,
    query_job_runs,
)
from app.db.session import get_db
from app.jobs.types import JobStatus, JobType
from app.models import User
from app.schemas.job import JobRunRead
from app.workers.dispatcher import JobDispatcher, get_job_dispatcher

router = APIRouter(tags=["jobs"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Dispatcher = Annotated[JobDispatcher, Depends(get_job_dispatcher)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
JobStatusFilter = Annotated[JobStatus | None, Query(alias="status")]


@router.get(
    "/jobs",
    response_model=list[JobRunRead],
    summary="列出当前用户的异步任务",
)
def get_jobs(
    current_user: CurrentUser,
    db: DbSession,
    job_type: JobType | None = None,
    job_status: JobStatusFilter = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[JobRunRead]:
    return query_job_runs(
        db,
        user_id=current_user.id,
        job_type=job_type,
        job_status=job_status,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/jobs/{job_id}",
    response_model=JobRunRead,
    summary="获取异步任务状态和结果",
)
def get_job_detail(
    job_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> JobRunRead:
    try:
        return query_job_run(db, user_id=current_user.id, job_id=job_id)
    except JobRunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该任务。") from exc


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=JobRunRead,
    summary="取消异步任务",
)
def cancel_job_run(
    job_id: str,
    current_user: CurrentUser,
    db: DbSession,
    dispatcher: Dispatcher,
) -> JobRunRead:
    try:
        return cancel_job_run_use_case(
            db,
            user_id=current_user.id,
            job_id=job_id,
            dispatcher=dispatcher,
        )
    except JobRunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该任务。") from exc
