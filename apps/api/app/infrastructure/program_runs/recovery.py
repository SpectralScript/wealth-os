"""失联接管与投影修复的组合根；执行和结果事实继续写入同一个运行仓储。"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.application.program_run_recovery import RECOVERY_LIMIT, retry_failure
from app.application.program_run_worker import (
    LEASE_SECONDS,
    CancellationRequested,
    LeaseLostError,
    heartbeat,
    owned_running,
)
from app.application.program_runs import ExecutionForbiddenError, ExecutionRecord, query_execution
from app.core.time import now_china
from app.domain.program_run import (
    FailureCategory,
    Lease,
    ProgramRunConcurrencyError,
    ProgramRunStatus,
    ProgramRunTransitionError,
)
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import (
    ResultPort,
    ResultTooLarge,
    ResultUnavailable,
    result_projection,
)
from app.infrastructure.program_runs.strategy import (
    require_run_result_access,
    require_strategy_consumer_access,
)
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord


def recover_expired(
    sessions: Callable[[], Session],
    run_id: str,
    *,
    cleanup: Callable[[str], bool] | None,
    results: ResultPort | None,
    clock: Callable[[], datetime] = now_china,
) -> bool:
    token = secrets.token_hex(32)
    with sessions() as db:
        repository = SqlExecutionRepository(db)
        record = repository.get(run_id)
        now = clock()
        if (
            record is None
            or record.run.terminal
            or record.run.current_attempt.lease is None
            or record.run.current_attempt.lease.expires_at > now
        ):
            return False
        fenced = db.execute(
            update(ProgramRunRecord)
            .where(
                ProgramRunRecord.id == run_id,
                ProgramRunRecord.status == "RUNNING",
                ProgramRunRecord.lock_version == record.run.lock_version,
                ProgramRunRecord.lease_expires_at <= now,
            )
            .values(lock_version=ProgramRunRecord.lock_version)
        )
        if fenced.rowcount != 1:  # type: ignore[attr-defined]
            return False
        if cleanup is not None and not cleanup(run_id):
            return False
        if record.run.cancel_request is not None:
            if cleanup is None:
                return False
            repository.save_state(
                record.run.cancel(occurred_at=now, expected_version=record.run.lock_version),
                expected_version=record.run.lock_version,
            )
            db.add(
                AuditLog(
                    user_id=record.run.owner_ref,
                    action="program_run.process_reaped",
                    entity_type="ProgramRun",
                    entity_id=run_id,
                    message="已确认失联运行回收并完成取消。",
                    details={"exit_confirmed": True, "attempt": record.run.current_attempt.number},
                )
            )
            db.commit()
            return True
        if record.persist_result and results is not None and cleanup is not None:
            recovery_limit = (
                json.loads(record.environment_json)
                .get("execution_policy", {})
                .get("recovery_reads", RECOVERY_LIMIT)
            )
            if record.recovery_attempts >= recovery_limit:
                retry_failure(
                    repository,
                    record,
                    now=now,
                    category=FailureCategory.INFRASTRUCTURE,
                    code="recovery_unavailable",
                    exit_confirmed=True,
                )
                db.commit()
                return True
            lease = Lease(
                "program-run-recovery",
                hashlib.sha256(token.encode()).hexdigest(),
                now,
                now + timedelta(seconds=LEASE_SECONDS),
                now,
            )
            updated = record.run.reclaim_expired_attempt(
                lease=lease, occurred_at=now, expected_version=record.run.lock_version
            )
            repository.save_state(updated, expected_version=record.run.lock_version)
            db.execute(
                update(ProgramRunRecord)
                .where(ProgramRunRecord.id == run_id)
                .values(recovery_attempts=ProgramRunRecord.recovery_attempts + 1)
            )
            db.add(
                AuditLog(
                    user_id=record.run.owner_ref,
                    action="program_run.recovery_claimed",
                    entity_type="ProgramRun",
                    entity_id=run_id,
                    message="已接管过期租约，准备验证已保存结果。",
                    details={
                        "previous_worker": record.run.current_attempt.lease.worker_ref,
                        "attempt": record.run.current_attempt.number,
                    },
                )
            )
            db.commit()
            record = repository.get(run_id)
            assert record is not None
        else:
            retry_failure(
                repository,
                record,
                now=now,
                category=FailureCategory.INFRASTRUCTURE,
                code="recovery_unavailable" if record.persist_result else "worker_lease_expired",
                exit_confirmed=cleanup is not None,
            )
            db.add(
                AuditLog(
                    user_id=record.run.owner_ref,
                    action="program_run.process_reaped",
                    entity_type="ProgramRun",
                    entity_id=run_id,
                    message="已处置失联运行。",
                    details={
                        "exit_confirmed": cleanup is not None,
                        "attempt": record.run.current_attempt.number,
                    },
                )
            )
            db.commit()
            return True

    def pulse() -> None:
        with sessions() as db:
            heartbeat(SqlExecutionRepository(db), run_id, token, clock())

    rejected = False
    try:
        assert results is not None
        recovered = results.recover(record, pulse)
    except (LeaseLostError, ProgramRunConcurrencyError):
        return False
    except CancellationRequested:
        recovered = None
    except IsolationUnavailable:
        with sessions() as db:
            db.add(
                AuditLog(
                    user_id=record.run.owner_ref,
                    action="program_run.recovery_deferred",
                    entity_type="ProgramRun",
                    entity_id=run_id,
                    message="恢复读取暂不可用，保留运行等待有界重试。",
                    details={
                        "attempt": record.run.current_attempt.number,
                        "recovery_attempt": record.recovery_attempts,
                    },
                )
            )
            db.commit()
        return False
    except (ResultUnavailable, ResultTooLarge):
        recovered = None
        rejected = True
    else:
        rejected = False
    # 取消在读取开始前可直接抛出，仍须再次确认该运行没有残留 I/O 容器。
    with sessions() as db:
        repository = SqlExecutionRepository(db)
        run = owned_running(repository, run_id, token, clock())
        now = clock()
        if recovered is not None:
            try:
                require_run_result_access(db, record)
                require_strategy_consumer_access(db, record, execute=True)
            except ExecutionForbiddenError:
                recovered = None
                rejected = True
        if run.cancel_request is not None:
            if cleanup is None or not cleanup(run_id):
                return False
            repository.save_state(
                run.cancel(occurred_at=now, expected_version=run.lock_version),
                expected_version=run.lock_version,
            )
        elif recovered is not None:
            reference, value = recovered
            validate_record_response({"result": value}, record)
            repository.save_state(
                run.succeed(occurred_at=now, expected_version=run.lock_version),
                expected_version=run.lock_version,
            )
            db.execute(
                update(ProgramRunRecord)
                .where(ProgramRunRecord.id == run_id)
                .values(
                    result_reference=reference,
                    result_projection=result_projection(record, value),
                    projection_version=ProgramRunRecord.projection_version + 1,
                )
            )
        else:
            retry_failure(
                repository,
                replace(record, run=run),
                now=now,
                category=FailureCategory.INFRASTRUCTURE,
                code="artifact_invalid" if rejected else "worker_lease_expired",
                exit_confirmed=True,
            )
        db.add(
            AuditLog(
                user_id=run.owner_ref,
                action="program_run.recovery_received",
                entity_type="ProgramRun",
                entity_id=run_id,
                message="已完成失联运行结果处置。",
                details={
                    "outcome": "cancelled"
                    if run.cancel_request
                    else "restored"
                    if recovered
                    else "rejected"
                    if rejected
                    else "retry_or_failed",
                    "attempt": run.current_attempt.number,
                },
            )
        )
        db.commit()
        return True


def restore_projection(
    sessions: Callable[[], Session],
    results: ResultPort,
    *,
    owner: str,
    active: bool,
    run_id: str,
    expected_version: int,
) -> tuple[ExecutionRecord, bool]:
    with sessions() as db:
        record = query_execution(
            SqlExecutionRepository(db), owner=owner, active=active, run_id=run_id
        )
        require_run_result_access(db, record)
    if record.run.status != ProgramRunStatus.SUCCEEDED or record.result_reference is None:
        raise ProgramRunTransitionError("只有已成功保存结果的运行可修复展示投影。")
    if record.run.lock_version != expected_version:
        raise ProgramRunConcurrencyError("运行版本已变化，请重新读取。")
    value = results.read(record, max_bytes=32768)
    validate_record_response({"result": value}, record)
    projection = result_projection(record, value)
    with sessions() as db:
        repository = SqlExecutionRepository(db)
        current = repository.owned(owner, run_id)
        assert current is not None
        require_run_result_access(db, current)
        if (
            current.result_reference != record.result_reference
            or current.run.lock_version != expected_version
        ):
            raise ProgramRunConcurrencyError("结果引用或运行版本已变化。")
        if current.result_projection == projection:
            return current, True
        result = db.execute(
            update(ProgramRunRecord)
            .where(
                ProgramRunRecord.id == run_id,
                ProgramRunRecord.owner_user_id == owner,
                ProgramRunRecord.status == "SUCCEEDED",
                ProgramRunRecord.lock_version == expected_version,
                ProgramRunRecord.projection_version == record.projection_version,
            )
            .values(
                result_projection=projection,
                projection_version=ProgramRunRecord.projection_version + 1,
            )
        )
        if result.rowcount != 1:  # type: ignore[attr-defined]
            raise ProgramRunConcurrencyError("投影已被并发修复，请重新读取。")
        db.add(
            AuditLog(
                user_id=owner,
                action="program_run.projection_restored",
                entity_type="ProgramRun",
                entity_id=run_id,
                message="已通过公共 reader 修复展示投影。",
                details={
                    "artifact_hash": record.result_reference["artifact_hash"],
                    "attempt": record.run.current_attempt.number,
                },
            )
        )
        db.commit()
        restored = repository.get(run_id)
        assert restored is not None
        return restored, False
