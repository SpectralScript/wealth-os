from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.time import now_china
from app.jobs.types import TERMINAL_JOB_STATUSES, JobStatus, JobType
from app.models.job import JobRun, JobStep


class JobError(ValueError):
    pass


class JobNotFoundError(JobError):
    pass


class JobIdempotencyConflictError(JobError):
    pass


class JobTransitionError(JobError):
    pass


@dataclass(frozen=True)
class JobCreation:
    job: JobRun
    created: bool


@dataclass(frozen=True)
class StaleJobRecovery:
    requeued: list[JobRun]
    timed_out: list[JobRun]


def canonical_payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def create_job(
    db: Session,
    *,
    owner_user_id: str,
    job_type: JobType,
    payload: dict[str, Any],
    queue: str,
    idempotency_key: str | None = None,
    max_attempts: int = 1,
) -> JobCreation:
    normalized_key = idempotency_key.strip() if idempotency_key else None
    input_hash = canonical_payload_hash(payload)
    if normalized_key:
        existing = db.scalar(
            select(JobRun).where(
                JobRun.owner_user_id == owner_user_id,
                JobRun.job_type == job_type.value,
                JobRun.idempotency_key == normalized_key,
            )
        )
        if existing is not None:
            if existing.input_hash != input_hash:
                raise JobIdempotencyConflictError("相同 Idempotency-Key 已用于不同的任务输入。")
            return JobCreation(job=existing, created=False)

    job = JobRun(
        owner_user_id=owner_user_id,
        job_type=job_type.value,
        queue=queue,
        status=JobStatus.QUEUED.value,
        progress=0,
        idempotency_key=normalized_key,
        input_hash=input_hash,
        payload=payload,
        max_attempts=max_attempts,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        if normalized_key is None:
            raise
        existing = db.scalar(
            select(JobRun).where(
                JobRun.owner_user_id == owner_user_id,
                JobRun.job_type == job_type.value,
                JobRun.idempotency_key == normalized_key,
            )
        )
        if existing is None:
            raise
        if existing.input_hash != input_hash:
            raise JobIdempotencyConflictError(
                "相同 Idempotency-Key 已用于不同的任务输入。"
            ) from None
        return JobCreation(job=existing, created=False)
    return JobCreation(job=job, created=True)


def mark_job_dispatched(db: Session, job: JobRun, celery_task_id: str) -> JobRun:
    if job.celery_task_id is not None and job.celery_task_id != celery_task_id:
        raise JobTransitionError("任务已登记其它队列任务标识。")
    job.celery_task_id = celery_task_id
    db.flush()
    return job


def claim_job(db: Session, job_id: str, *, step_name: str = "execute") -> JobRun | None:
    job = db.scalar(select(JobRun).where(JobRun.id == job_id).with_for_update())
    if job is None:
        raise JobNotFoundError("未找到该任务。")
    if JobStatus(job.status) in TERMINAL_JOB_STATUSES:
        return None
    if job.status != JobStatus.QUEUED.value:
        raise JobTransitionError(f"任务当前状态 {job.status} 不允许开始执行。")

    timestamp = now_china()
    job.status = JobStatus.RUNNING.value
    job.progress = 1
    job.current_step = step_name
    job.attempt += 1
    job.started_at = timestamp
    job.heartbeat_at = timestamp
    step = JobStep(
        job_run=job,
        name=step_name,
        sequence=len(job.steps) + 1,
        status=JobStatus.RUNNING.value,
        progress=1,
        attempt=job.attempt,
        started_at=timestamp,
    )
    db.add(step)
    db.flush()
    return job


def update_job_progress(
    db: Session,
    job: JobRun,
    *,
    progress: int,
    current_step: str | None = None,
) -> JobRun:
    if job.status != JobStatus.RUNNING.value:
        raise JobTransitionError("只有运行中的任务可以更新进度。")
    bounded_progress = max(1, min(progress, 99))
    job.progress = bounded_progress
    job.heartbeat_at = now_china()
    if current_step is not None:
        job.current_step = current_step
    if job.steps:
        job.steps[-1].progress = bounded_progress
    db.flush()
    return job


def complete_job(
    db: Session,
    job: JobRun,
    *,
    result: dict[str, Any],
    domain_run_id: str | None = None,
) -> JobRun:
    if job.status == JobStatus.CANCELLED.value:
        return job
    if job.status != JobStatus.RUNNING.value:
        raise JobTransitionError("只有运行中的任务可以标记成功。")
    timestamp = now_china()
    job.status = JobStatus.SUCCEEDED.value
    job.progress = 100
    job.result = result
    job.domain_run_id = domain_run_id
    job.error_code = None
    job.error_message = None
    job.heartbeat_at = timestamp
    job.finished_at = timestamp
    if job.steps:
        step = job.steps[-1]
        step.status = JobStatus.SUCCEEDED.value
        step.progress = 100
        step.finished_at = timestamp
    db.flush()
    return job


def fail_job(
    db: Session,
    job: JobRun,
    *,
    error_code: str,
    error_message: str,
    status: JobStatus = JobStatus.FAILED,
) -> JobRun:
    if job.status == JobStatus.CANCELLED.value:
        return job
    if job.status not in {JobStatus.QUEUED.value, JobStatus.RUNNING.value}:
        raise JobTransitionError("当前任务状态不能标记失败。")
    timestamp = now_china()
    job.status = status.value
    job.error_code = error_code
    job.error_message = error_message[:4000]
    job.heartbeat_at = timestamp
    job.finished_at = timestamp
    if job.steps:
        step = job.steps[-1]
        step.status = status.value
        step.error_message = error_message[:4000]
        step.finished_at = timestamp
    db.flush()
    return job


def cancel_job(db: Session, job: JobRun) -> JobRun:
    if JobStatus(job.status) in TERMINAL_JOB_STATUSES:
        return job
    timestamp = now_china()
    job.status = JobStatus.CANCELLED.value
    job.cancel_requested_at = timestamp
    job.finished_at = timestamp
    if job.steps:
        step = job.steps[-1]
        step.status = JobStatus.CANCELLED.value
        step.finished_at = timestamp
    db.flush()
    return job


def get_job_for_user(db: Session, job_id: str, owner_user_id: str) -> JobRun | None:
    return db.scalar(
        select(JobRun)
        .options(selectinload(JobRun.steps))
        .where(JobRun.id == job_id, JobRun.owner_user_id == owner_user_id)
    )


def list_jobs_for_user(
    db: Session,
    *,
    owner_user_id: str,
    job_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[JobRun]:
    statement: Select[tuple[JobRun]] = (
        select(JobRun)
        .options(selectinload(JobRun.steps))
        .where(JobRun.owner_user_id == owner_user_id)
        .order_by(JobRun.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if job_type is not None:
        statement = statement.where(JobRun.job_type == job_type)
    if status is not None:
        statement = statement.where(JobRun.status == status)
    return list(db.scalars(statement).all())


def recover_stale_jobs(
    db: Session,
    *,
    stale_before: datetime,
    limit: int = 100,
) -> StaleJobRecovery:
    jobs = list(
        db.scalars(
            select(JobRun)
            .options(selectinload(JobRun.steps))
            .where(
                JobRun.status == JobStatus.RUNNING.value,
                JobRun.heartbeat_at.is_not(None),
                JobRun.heartbeat_at < stale_before,
            )
            .order_by(JobRun.heartbeat_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    requeued: list[JobRun] = []
    timed_out: list[JobRun] = []
    timestamp = now_china()
    for job in jobs:
        if job.steps:
            step = job.steps[-1]
            step.status = JobStatus.TIMED_OUT.value
            step.error_message = "执行进程失去心跳，当前尝试已回收。"
            step.finished_at = timestamp
        if job.attempt < job.max_attempts:
            job.status = JobStatus.QUEUED.value
            job.progress = 0
            job.current_step = "waiting_retry"
            job.celery_task_id = None
            job.error_code = None
            job.error_message = None
            job.queued_at = timestamp
            job.started_at = None
            job.heartbeat_at = None
            job.finished_at = None
            requeued.append(job)
        else:
            job.status = JobStatus.TIMED_OUT.value
            job.error_code = "stale_worker_timeout"
            job.error_message = "研究任务多次失去执行心跳，已停止自动重试。"
            job.heartbeat_at = timestamp
            job.finished_at = timestamp
            timed_out.append(job)
    db.flush()
    return StaleJobRecovery(requeued=requeued, timed_out=timed_out)
