import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.jobs.types import TERMINAL_JOB_STATUSES, JobStatus, JobType
from app.models import User
from app.sandbox.executor import SandboxExecutionError, cancel_gateway_execution
from app.schemas.job import JobRunRead
from app.services.jobs import cancel_job, get_job_for_user, list_jobs_for_user
from app.workers.dispatcher import JobDispatcher, get_job_dispatcher

router = APIRouter(tags=["jobs"])
logger = logging.getLogger(__name__)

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
    jobs = list_jobs_for_user(
        db,
        owner_user_id=current_user.id,
        job_type=job_type.value if job_type is not None else None,
        status=job_status.value if job_status is not None else None,
        limit=limit,
        offset=offset,
    )
    return [JobRunRead.model_validate(job) for job in jobs]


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
    job = get_job_for_user(db, job_id, current_user.id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该任务。")
    return JobRunRead.model_validate(job)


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
    job = get_job_for_user(db, job_id, current_user.id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该任务。")
    should_revoke = JobStatus(job.status) not in TERMINAL_JOB_STATUSES
    celery_task_id = job.celery_task_id
    cancel_job(db, job)
    db.commit()
    db.refresh(job)
    settings = get_settings()
    if (
        should_revoke
        and settings.research_sandbox_backend == "gateway"
        and settings.research_sandbox_gateway_url
        and settings.research_sandbox_gateway_token
        and job.job_type
        in {
            JobType.PYTHON_BACKTEST.value,
            JobType.PYTHON_PARAMETER_SCAN.value,
            JobType.PYTHON_VECTORIZED_SCAN.value,
            JobType.PYTHON_STRATEGY_VALIDATION.value,
            JobType.QLIB_WORKFLOW.value,
        }
    ):
        try:
            cancel_gateway_execution(
                execution_id=job.id,
                gateway_url=settings.research_sandbox_gateway_url,
                gateway_token=settings.research_sandbox_gateway_token,
            )
        except SandboxExecutionError:
            logger.warning(
                "任务已标记取消，但强隔离容器终止命令发送失败。",
                extra={"job_id": job.id},
                exc_info=True,
            )
    if should_revoke and celery_task_id:
        try:
            dispatcher.cancel(celery_task_id)
        except Exception:
            logger.warning(
                "任务已标记取消，但队列撤销命令发送失败。",
                extra={"job_id": job.id, "celery_task_id": celery_task_id},
                exc_info=True,
            )
    return JobRunRead.model_validate(job)
