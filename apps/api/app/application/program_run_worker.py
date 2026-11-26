"""宿主认领、续租与结果接收；状态只通过既有 ProgramRun 聚合改变。"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Protocol

from app.application.program_runs import ExecutionRecord
from app.domain.program_run import (
    FailureCategory,
    Lease,
    ProgramAttemptStatus,
    ProgramRun,
    ProgramRunStatus,
    RunFailure,
)

LEASE_SECONDS = 30


class RunRepository(Protocol):
    def get(self, run_id: str) -> ExecutionRecord | None: ...
    def save_state(self, run: ProgramRun, *, expected_version: int) -> None: ...
    def commit(self) -> None: ...


class LeaseLostError(RuntimeError):
    """续租或结果接收的执行身份已经失效。"""


def claim(
    repository: RunRepository, run_id: str, token: str, worker: str, now: datetime
) -> ExecutionRecord | None:
    record = repository.get(run_id)
    if (
        record is None
        or record.run.terminal
        or record.run.current_attempt.status != ProgramAttemptStatus.QUEUED
    ):
        return None
    if (
        record.run.current_attempt.retry_not_before
        and now < record.run.current_attempt.retry_not_before
    ):
        return None
    run = record.run
    lease = Lease(
        worker,
        hashlib.sha256(token.encode()).hexdigest(),
        now,
        now + timedelta(seconds=LEASE_SECONDS),
        now,
    )
    claimed = run.claim_current_attempt(
        lease=lease, occurred_at=now, expected_version=run.lock_version
    )
    repository.save_state(claimed, expected_version=run.lock_version)
    repository.commit()
    return repository.get(run_id)


def owned_running(repository: RunRepository, run_id: str, token: str, now: datetime) -> ProgramRun:
    record = repository.get(run_id)
    if record is None:
        raise LeaseLostError("运行不存在。")
    run = record.run
    lease = run.current_attempt.lease
    if (
        run.status != ProgramRunStatus.RUNNING
        or lease is None
        or lease.expires_at <= now
        or not hmac.compare_digest(lease.token_hash, hashlib.sha256(token.encode()).hexdigest())
    ):
        raise LeaseLostError("执行租约已失效，拒绝续租或接收结果。")
    return run


def heartbeat(repository: RunRepository, run_id: str, token: str, now: datetime) -> None:
    run = owned_running(repository, run_id, token, now)
    if run.cancel_request is not None:
        raise CancellationRequested("运行已请求取消。")
    updated = run.heartbeat(
        occurred_at=now,
        expires_at=now + timedelta(seconds=LEASE_SECONDS),
        expected_version=run.lock_version,
    )
    repository.save_state(updated, expected_version=run.lock_version)
    repository.commit()


def fail(
    repository: RunRepository, run: ProgramRun, now: datetime, category: FailureCategory, code: str
) -> None:
    failure = RunFailure(category, code, "执行未完成，请根据错误码核对输入或宿主环境。", False, now)
    updated = run.fail_current_attempt(failure, retry=False, expected_version=run.lock_version)
    repository.save_state(updated, expected_version=run.lock_version)


class CancellationRequested(RuntimeError):
    """已记录取消请求，执行器必须先终止和回收进程。"""
