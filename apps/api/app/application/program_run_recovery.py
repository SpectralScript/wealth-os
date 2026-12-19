"""运行恢复政策与本人终态重试用例；不执行算法或改写终态。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from uuid import uuid4

from app.application.program_runs import (
    EnvironmentCatalog,
    ExecutionEnvironmentError,
    ExecutionRecord,
    ExecutionRepository,
    query_execution,
)
from app.domain.execution_identity import content_hash
from app.domain.program_run import (
    FailureCategory,
    IdempotencyConflictError,
    ProgramRunConcurrencyError,
    ProgramRunStatus,
    ProgramRunTransitionError,
    RunFailure,
)

TRANSIENT_CODES = frozenset(
    {"worker_lease_expired", "execution_timeout", "capacity_unavailable", "recovery_unavailable"}
)
RECOVERY_LIMIT = 2
BACKOFF_SECONDS = 5


def retry_failure(
    repository: ExecutionRepository,
    record: ExecutionRecord,
    *,
    now: datetime,
    category: FailureCategory,
    code: str,
    exit_confirmed: bool,
) -> None:
    run = record.run
    policy = json.loads(record.environment_json).get("execution_policy", {})
    retryable = code in TRANSIENT_CODES
    retry = (
        exit_confirmed
        and retryable
        and code in policy.get("retry_codes", [])
        and len(run.attempts) < run.max_attempts
    )
    failure = RunFailure(category, code, "执行未完成，请核对错误码及重试政策。", retryable, now)
    updated = run.fail_current_attempt(
        failure,
        retry=retry,
        expected_version=run.lock_version,
        retry_not_before=now + timedelta(seconds=policy.get("backoff_seconds", BACKOFF_SECONDS))
        if retry
        else None,
    )
    repository.save_state(updated, expected_version=run.lock_version)


def request_retry(
    repository: ExecutionRepository,
    catalog: EnvironmentCatalog,
    *,
    owner: str,
    active: bool,
    run_id: str,
    key: str,
    expected_version: int,
    now: datetime,
    storage_available: bool = True,
) -> tuple[ExecutionRecord, bool]:
    parent = query_execution(repository, owner=owner, active=active, run_id=run_id)
    digest = content_hash(
        {
            "retry_of_run_id": run_id,
            "request_hash": parent.request_hash,
            "expected_version": expected_version,
        }
    )
    existing = repository.by_key(owner, key)
    if existing:
        if existing.request_hash != digest:
            raise IdempotencyConflictError("重试幂等键对应了不同运行或命令。")
        return existing, True
    if parent.run.lock_version != expected_version:
        raise ProgramRunConcurrencyError("运行版本已变化，请重新读取。")
    if parent.persist_result and not storage_available:
        raise ExecutionEnvironmentError("长期结果存储未配置。")
    if (
        parent.run.status == ProgramRunStatus.FAILED
        and parent.run.failures[-1].code not in TRANSIENT_CODES
    ):
        raise ProgramRunTransitionError("该失败不可按原输入重试，请修复原因并提交新请求。")
    catalog.resolve(json.loads(parent.environment_json)["profile_id"])
    new_run = parent.run.create_recovery_run(
        run_id=str(uuid4()), idempotency_key=key, created_at=now
    )
    requested = ExecutionRecord(
        new_run,
        parent.input_json,
        parent.environment_json,
        digest,
        persist_result=parent.persist_result,
    )
    stored = repository.insert(requested)
    if stored.request_hash != digest:
        raise IdempotencyConflictError("重试幂等键已被并发使用。")
    repository.commit()
    return stored, stored.run.run_id != new_run.run_id
