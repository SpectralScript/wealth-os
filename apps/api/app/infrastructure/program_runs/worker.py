"""平台执行组合根：短事务认领/续租/接收，计算期间不占用数据库事务。"""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Any, Protocol

from sqlalchemy import case, select, update
from sqlalchemy.orm import Session

from app.application.data_preparation import (
    PreparationAccessConflictError,
    register_preparation_result,
    validate_preparation_source,
)
from app.application.dataset_execution import register_dataset_result, validate_dataset_sources
from app.application.dataset_readiness import accept_check
from app.application.factor_execution import require_factor_access
from app.application.program_run_recovery import retry_failure
from app.application.program_run_worker import LeaseLostError, claim, heartbeat, owned_running
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionRecord,
)
from app.application.source_control_contracts import CatalogAccessError
from app.core.time import now_china
from app.domain.fixed_backtest import OPERATION as BACKTEST_OPERATION
from app.domain.model_baseline import OPERATION as BASELINE_OPERATION
from app.domain.model_validation import OPERATION as VALIDATION_OPERATION
from app.domain.program_run import FailureCategory, ProgramRunConcurrencyError
from app.domain.strategy_runs import OPERATION as STRATEGY_OPERATION
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.isolation import IsolationUnavailable
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.program_runs.recovery import recover_expired
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.infrastructure.program_runs.results import ResultPort, ResultUnavailable, result_projection
from app.infrastructure.program_runs.strategy import require_run_source_access
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord

Sessions = Callable[[], Session]


class Executor(Protocol):
    def execute(self, record: ExecutionRecord, pulse: Callable[[], None]) -> dict[str, Any]: ...


def execute_run(
    sessions: Sessions,
    run_id: str,
    executor: Executor,
    *,
    worker: str,
    results: ResultPort | None = None,
) -> None:
    token = secrets.token_hex(32)
    try:
        with sessions() as db:
            record = claim(SqlExecutionRepository(db), run_id, token, worker, now_china())
    except ProgramRunConcurrencyError:
        return
    if record is None:
        return

    def pulse() -> None:
        with sessions() as db:
            heartbeat(SqlExecutionRepository(db), run_id, token, now_china())

    reference = None
    response: dict[str, Any] = {}
    try:
        if record.run.runner.name in {BASELINE_OPERATION, VALIDATION_OPERATION}:
            response = {
                "error": "model_execution_external",
                "isolation": {"exit_confirmed": True},
            }
        elif not json.loads(record.environment_json).get("dispatch_enabled"):
            response = {"error": "environment_mismatch"}
        else:
            if record.run.runner.name in {
                STRATEGY_OPERATION,
                BACKTEST_OPERATION,
            }:
                with sessions() as db:
                    require_run_source_access(db, record, execute=True)
            recovered = (
                results.recover(record, pulse)
                if record.persist_result and results is not None
                else None
            )
            if recovered:
                reference, value = recovered
                response = {
                    "result": value,
                    "isolation": {"exit_confirmed": True, "reclaimed": True},
                }
            else:
                try:
                    current = FixedEnvironmentCatalog().resolve(
                        json.loads(record.environment_json)["profile_id"]
                    )
                    if current != record.environment_json:
                        raise ExecutionEnvironmentError("冻结环境正文与当前目录不一致。")
                except ExecutionEnvironmentError:
                    response = {"error": "environment_mismatch"}
                else:
                    if record.run.runner.name in {
                        "data.prepare",
                        "dataset.create",
                        "dataset.check",
                        "factor.evaluate",
                    }:
                        try:
                            with sessions() as db:
                                if record.run.runner.name == "data.prepare":
                                    validate_preparation_source(db, record)
                                else:
                                    validate_dataset_sources(db, record)
                        except (ValueError, CatalogAccessError):
                            response = {
                                "error": "source_unavailable",
                                "isolation": {"exit_confirmed": True, "reclaimed": True},
                            }
                        else:
                            response = executor.execute(record, pulse)
                    else:
                        response = executor.execute(record, pulse)
            validate_record_response(response, record)
            if record.persist_result and "result" in response and reference is None:
                if results is None:
                    raise ResultUnavailable("长期结果存储未配置。")
                reference = results.save(record, response["result"], pulse)
    except (LeaseLostError, ProgramRunConcurrencyError, IsolationUnavailable):
        return
    except ExecutionForbiddenError:
        response = {
            "error": "source_unavailable",
            "isolation": {"exit_confirmed": True, "reclaimed": True},
        }
    except ResultUnavailable as error:
        response = {
            "error": "artifact_invalid",
            "isolation": error.isolation or response.get("isolation"),
        }
    except Exception:
        response = {"error": "execution_failed"}
    try:
        with sessions() as db:
            repository = SqlExecutionRepository(db)
            now = now_china()
            run = owned_running(repository, run_id, token, now)
            if run.cancel_request is None and "result" in response:
                try:
                    require_factor_access(db, replace(record, run=run))
                    require_run_source_access(db, replace(record, run=run), execute=True)
                except ExecutionForbiddenError:
                    response = {
                        "error": "source_unavailable",
                        "isolation": response.get("isolation"),
                    }
            if (
                run.cancel_request is None
                and "result" in response
                and run.runner.name == "dataset.check"
            ):
                try:
                    accept_check(db, replace(record, run=run))
                except ValueError:
                    response = {
                        "error": "data_access_conflict",
                        "isolation": response.get("isolation"),
                    }
            if (
                run.cancel_request is None
                and "result" in response
                and run.runner.name == "dataset.create"
            ):
                try:
                    register_dataset_result(db, replace(record, run=run), response["result"])
                except ValueError:
                    response = {
                        "error": "data_access_conflict",
                        "isolation": response.get("isolation"),
                    }
            if (
                run.cancel_request is None
                and "result" in response
                and run.runner.name == "data.prepare"
            ):
                try:
                    reference_id = register_preparation_result(
                        db, replace(record, run=run), response["result"]
                    )
                    response["result"] = {**response["result"], "reference_id": reference_id}
                except PreparationAccessConflictError:
                    response = {
                        "error": "data_access_conflict",
                        "isolation": response.get("isolation"),
                    }
                except (ValueError, CatalogAccessError):
                    response = {
                        "error": "source_unavailable",
                        "isolation": response.get("isolation"),
                    }
            if run.cancel_request is not None:
                if not (response.get("isolation") or {}).get("exit_confirmed"):
                    return
                updated = run.cancel(occurred_at=now, expected_version=run.lock_version)
                repository.save_state(updated, expected_version=run.lock_version)
            elif "error" in response:
                code = response["error"]
                category = {
                    "input_invalid": FailureCategory.INPUT,
                    "input_not_ready": FailureCategory.INPUT,
                    "factor_no_samples": FailureCategory.INPUT,
                    "data_archive_missing": FailureCategory.INPUT,
                    "source_unavailable": FailureCategory.INPUT,
                    "data_access_conflict": FailureCategory.INPUT,
                    "model_execution_external": FailureCategory.INPUT,
                    "environment_mismatch": FailureCategory.INFRASTRUCTURE,
                    "execution_timeout": FailureCategory.TIMEOUT,
                    "memory_limit": FailureCategory.INFRASTRUCTURE,
                    "resource_limit": FailureCategory.INFRASTRUCTURE,
                    "output_limit": FailureCategory.INFRASTRUCTURE,
                    "capacity_unavailable": FailureCategory.INFRASTRUCTURE,
                    "artifact_invalid": FailureCategory.INFRASTRUCTURE,
                }.get(code, FailureCategory.PROGRAM)
                retry_failure(
                    repository,
                    replace(record, run=run),
                    now=now,
                    category=category,
                    code=code,
                    exit_confirmed=bool((response.get("isolation") or {}).get("exit_confirmed")),
                )
            else:
                updated = run.succeed(occurred_at=now, expected_version=run.lock_version)
                repository.save_state(updated, expected_version=run.lock_version)
                # 仅保存 Gateway DTO 的有界展示投影，不冒充库技术制品或完整结果存储。
                db.execute(
                    update(ProgramRunRecord)
                    .where(ProgramRunRecord.id == run_id)
                    .values(
                        result_projection=result_projection(record, response["result"]),
                        result_reference=reference,
                        projection_version=ProgramRunRecord.projection_version + 1,
                    )
                )
            db.add(
                AuditLog(
                    user_id=run.owner_ref,
                    action="program_run.received",
                    entity_type="ProgramRun",
                    entity_id=run_id,
                    message="已接收宿主运行结果。",
                    details={
                        "attempt": run.current_attempt.number,
                        "queue_delay_ms": int(
                            ((run.started_at or now) - run.created_at).total_seconds() * 1000
                        ),
                        "duration_ms": int((now - (run.started_at or now)).total_seconds() * 1000),
                        "worker_ref": worker,
                        "outcome": "cancelled"
                        if run.cancel_request
                        else ("failed" if "error" in response else "succeeded"),
                        "runtime": response.get("runtime"),
                        "isolation": response.get("isolation"),
                    },
                )
            )
            db.commit()
    except (LeaseLostError, ProgramRunConcurrencyError, IsolationUnavailable):
        return


def relay(sessions: Sessions, publish: Callable[[str, str], None], *, limit: int = 100) -> int:
    now = now_china()
    with sessions() as db:
        ids = list(
            db.scalars(
                select(ProgramRunRecord.id)
                .where(
                    ProgramRunRecord.status.in_(["QUEUED", "RUNNING"]),
                    ProgramRunRecord.lease_expires_at.is_(None),
                    ProgramRunRecord.delivery_due_at <= now,
                )
                .order_by(ProgramRunRecord.delivery_due_at)
                .limit(limit)
            )
        )
    sent = 0
    for run_id in ids:
        with sessions() as db:
            row = db.get(ProgramRunRecord, run_id)
            if (
                row is None
                or row.status not in {"QUEUED", "RUNNING"}
                or row.lease_expires_at is not None
            ):
                continue
            record = SqlExecutionRepository(db).get(run_id)
            assert record is not None
            if (
                record.run.current_attempt.retry_not_before is not None
                and record.run.current_attempt.retry_not_before > now
            ):
                continue
            try:
                current = FixedEnvironmentCatalog().resolve(
                    json.loads(record.environment_json)["profile_id"]
                )
                if current != record.environment_json:
                    raise ExecutionEnvironmentError("冻结环境正文与当前目录不一致。")
                require_run_source_access(db, record, execute=True)
            except (ExecutionEnvironmentError, ExecutionForbiddenError) as error:
                access_revoked = isinstance(error, ExecutionForbiddenError)
                repository = SqlExecutionRepository(db)
                try:
                    rejected = claim(repository, run_id, secrets.token_hex(32), "admission", now)
                except ProgramRunConcurrencyError:
                    continue
                if rejected is not None:
                    retry_failure(
                        repository,
                        rejected,
                        now=now,
                        category=FailureCategory.INPUT
                        if access_revoked
                        else FailureCategory.INFRASTRUCTURE,
                        code="source_unavailable" if access_revoked else "environment_mismatch",
                        exit_confirmed=True,
                    )
                    db.add(
                        AuditLog(
                            user_id=rejected.run.owner_ref,
                            action="program_run.strategy_access_rejected"
                            if access_revoked
                            else "program_run.environment_rejected",
                            entity_type="ProgramRun",
                            entity_id=run_id,
                            message="派发前固定输入授权已失效，已拒绝本次运行。"
                            if access_revoked
                            else "派发前源码或调用环境已变化，已拒绝本次运行。",
                            details={"attempt": rejected.run.current_attempt.number},
                        )
                    )
                    db.commit()
                continue
            # 发送成功后才记账；发送与记账间崩溃允许重复投递，由认领 CAS 消除重复执行。
            try:
                publish(run_id, record.run.queue.name)
            except Exception:
                continue
            db.execute(
                update(ProgramRunRecord)
                .where(
                    ProgramRunRecord.id == run_id,
                    ProgramRunRecord.attempt_number == record.run.current_attempt.number,
                )
                .values(
                    published_at=now,
                    delivery_due_at=case(
                        (
                            ProgramRunRecord.status.in_(["QUEUED", "RUNNING"])
                            & ProgramRunRecord.lease_expires_at.is_(None),
                            now + timedelta(seconds=30),
                        ),
                        else_=None,
                    ),
                    delivery_count=ProgramRunRecord.delivery_count + 1,
                )
            )
            db.add(
                AuditLog(
                    user_id=record.run.owner_ref,
                    action="program_run.published",
                    entity_type="ProgramRun",
                    entity_id=run_id,
                    message="宿主运行消息已交付 broker。",
                    details={
                        "queue": record.run.queue.name,
                        "attempt": record.run.current_attempt.number,
                    },
                )
            )
            db.commit()
            sent += 1
    return sent


def reap_expired(
    sessions: Sessions,
    *,
    limit: int = 100,
    cleanup: Callable[[str], bool] | None = None,
    results: ResultPort | None = None,
) -> int:
    with sessions() as db:
        ids = list(
            db.scalars(
                select(ProgramRunRecord.id)
                .where(
                    ProgramRunRecord.status == "RUNNING",
                    ProgramRunRecord.lease_expires_at <= now_china(),
                )
                .order_by(ProgramRunRecord.id)
                .limit(limit)
            )
        )
    count = 0
    for run_id in ids:
        try:
            with sessions() as db:
                record = SqlExecutionRepository(db).get(run_id)
                if (
                    record
                    and cleanup is not None
                    and not json.loads(record.environment_json).get("isolation")
                ):
                    continue
            count += int(
                recover_expired(sessions, run_id, cleanup=cleanup, results=results, clock=now_china)
            )
        except (ProgramRunConcurrencyError, LeaseLostError, IsolationUnavailable):
            continue
    return count
