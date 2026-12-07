import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.quant_authority import (
    QuantAuthorityBlockedError,
    QuantCapability,
    require_quant_authority,
)
from app.application.quant_gateway import QuantGateway
from app.core.config import get_settings
from app.jobs.types import NATIVE_QUANT_JOB_TYPES, TERMINAL_JOB_STATUSES, JobStatus, JobType
from app.models.job import JobRun
from app.schemas.job import JobRunRead
from app.services.jobs import (
    cancel_job,
    create_job,
    fail_job,
    get_job_for_user,
    list_jobs_for_user,
    mark_job_dispatched,
    recover_stale_jobs,
)
from app.services.quant_jobs import execute_quant_job, validate_quant_job_payload
from app.workers.dispatcher import JobDispatcher

logger = logging.getLogger(__name__)
NATIVE_QUANT_JOB_TYPE_VALUES = {item.value for item in NATIVE_QUANT_JOB_TYPES}
WORKER_JOB_TYPES = NATIVE_QUANT_JOB_TYPE_VALUES


class JobRunNotFoundError(LookupError):
    """异步任务不存在或不属于当前用户。"""


class QuantJobDispatchError(RuntimeError):
    def __init__(self, job_id: str) -> None:
        super().__init__("WealthQuant 任务已保存，但暂时无法提交到执行队列。")
        self.job_id = job_id


QUANT_JOB_CAPABILITIES = {
    JobType.QUANT_DATA_BUILD: QuantCapability.DATA_SNAPSHOT_BUILD,
    JobType.QUANT_MODEL_TRAIN: QuantCapability.MODEL_TRAINING,
    JobType.QUANT_QLIB_WORKFLOW: QuantCapability.QLIB_WORKFLOW,
    JobType.QUANT_BACKTEST: QuantCapability.EVENT_BACKTEST,
}


def submit_quant_job_use_case(
    db: Session,
    *,
    user_id: str,
    job_type: JobType,
    payload: dict[str, object],
    idempotency_key: str | None,
    dispatcher: JobDispatcher,
    quant_gateway: QuantGateway,
) -> JobRunRead:
    if job_type in {JobType.QUANT_MODEL_TRAIN, JobType.QUANT_QLIB_WORKFLOW}:
        raise ValueError("模型训练由外部研究运行发布。")
    if job_type not in NATIVE_QUANT_JOB_TYPES:
        raise ValueError("只允许提交 WealthQuant 原生任务类型。")
    settings = get_settings()
    require_quant_authority(settings, quant_gateway, QUANT_JOB_CAPABILITIES[job_type])
    validate_quant_job_payload(job_type, payload)
    creation = create_job(
        db,
        owner_user_id=user_id,
        job_type=job_type,
        payload=payload,
        queue=settings.celery_research_queue,
        idempotency_key=idempotency_key,
        max_attempts=settings.research_job_max_attempts,
    )
    db.commit()
    job = creation.job
    db.refresh(job)
    should_dispatch = creation.created or (
        job.status == JobStatus.QUEUED.value and job.celery_task_id is None
    )
    if should_dispatch:
        try:
            task_id = dispatcher.dispatch(job.id, job_type)
        except Exception as error:
            db.refresh(job)
            fail_job(
                db,
                job,
                error_code="quant_queue_unavailable",
                error_message="WealthQuant 任务已保存，但暂时无法提交到执行队列。",
            )
            db.commit()
            raise QuantJobDispatchError(job.id) from error
        db.refresh(job)
        mark_job_dispatched(db, job, task_id)
        db.commit()
    persisted = get_job_for_user(db, job.id, user_id)
    if persisted is None:
        raise RuntimeError("WealthQuant 任务创建后无法读取。")
    return JobRunRead.model_validate(persisted)


def query_job_runs(
    db: Session,
    *,
    user_id: str,
    job_type: JobType | None,
    job_status: JobStatus | None,
    limit: int,
    offset: int,
) -> list[JobRunRead]:
    jobs = list_jobs_for_user(
        db,
        owner_user_id=user_id,
        job_type=job_type.value if job_type is not None else None,
        status=job_status.value if job_status is not None else None,
        limit=limit,
        offset=offset,
    )
    return [JobRunRead.model_validate(job) for job in jobs]


def query_job_run(db: Session, *, user_id: str, job_id: str) -> JobRunRead:
    job = get_job_for_user(db, job_id, user_id)
    if job is None:
        raise JobRunNotFoundError(job_id)
    return JobRunRead.model_validate(job)


def cancel_job_run_use_case(
    db: Session,
    *,
    user_id: str,
    job_id: str,
    dispatcher: JobDispatcher,
) -> JobRunRead:
    job = get_job_for_user(db, job_id, user_id)
    if job is None:
        raise JobRunNotFoundError(job_id)

    should_revoke = JobStatus(job.status) not in TERMINAL_JOB_STATUSES
    celery_task_id = job.celery_task_id
    cancel_job(db, job)
    db.commit()
    db.refresh(job)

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


def execute_quant_job_use_case(
    db: Session,
    *,
    job_id: str,
    quant_gateway: QuantGateway | None = None,
) -> None:
    job = db.get(JobRun, job_id)
    if job is None:
        return
    if job.job_type not in NATIVE_QUANT_JOB_TYPE_VALUES:
        raise RuntimeError("旧 Python 研究任务已退役，Worker 只执行 WealthQuant 原生任务。")
    if quant_gateway is None:
        raise RuntimeError("WealthQuant 原生任务必须注入 QuantGateway。")
    execute_quant_job(db, job_id, gateway=quant_gateway)


def mark_quant_job_timeout_use_case(db: Session, *, job_id: str) -> None:
    job = db.get(JobRun, job_id)
    if job is None:
        return
    fail_job(
        db,
        job,
        error_code="quant_timeout",
        error_message="WealthQuant 任务超过允许的执行时间，已终止。",
        status=JobStatus.TIMED_OUT,
    )
    db.commit()


def recover_stale_quant_jobs_use_case(
    db: Session,
    *,
    stale_before: datetime,
    dispatcher: JobDispatcher,
) -> None:
    recover_stale_jobs(db, stale_before=stale_before)
    db.commit()
    jobs = db.scalars(
        select(JobRun)
        .where(
            JobRun.status == JobStatus.QUEUED.value,
            JobRun.celery_task_id.is_(None),
            JobRun.job_type.in_(sorted(WORKER_JOB_TYPES)),
        )
        .order_by(JobRun.queued_at)
        .limit(100)
    )
    for job in jobs:
        try:
            task_id = dispatcher.dispatch(job.id, JobType(job.job_type))
        except QuantAuthorityBlockedError:
            fail_job(
                db,
                job,
                error_code="quant_operation_unavailable",
                error_message="该旧量化操作尚未在当前源码环境准入，请按消费清单重新提交。",
            )
            continue
        mark_job_dispatched(db, job, task_id)
    db.commit()
