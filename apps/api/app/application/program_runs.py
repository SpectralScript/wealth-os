"""固定风险运行的提交、本人查询、取消与结果读取用例。"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol
from uuid import uuid4

from app.domain.adjustment_proposals import AdjustmentSubmission
from app.domain.data_preparation import DataPreparationSubmission
from app.domain.dataset_execution import DatasetSubmission
from app.domain.dataset_readiness import DatasetCheckSubmission
from app.domain.execution_identity import content_hash
from app.domain.factor_execution import FactorEvaluationSubmission
from app.domain.fixed_backtest import FixedBacktestSubmission
from app.domain.model_baseline import ModelBaselineSubmission
from app.domain.model_validation import ModelValidationSubmission
from app.domain.program_run import (
    IdempotencyConflictError,
    InputSnapshotRef,
    ProgramRun,
    ProgramRunCreateSpec,
    QueueSpec,
    RunnerRef,
    RunnerType,
    create_or_reuse_program_run,
)
from app.domain.risk_execution import OPERATION, ExecutionSubmission
from app.domain.strategy_runs import StrategyRunSubmission


class ExecutionForbiddenError(ValueError):
    """用户不可提交或查询运行。"""


class ExecutionNotFoundError(ValueError):
    """运行不存在或不属于当前用户。"""


class ExecutionEnvironmentError(ValueError):
    """服务端未允许该环境配置或证据已经漂移。"""


@dataclass(frozen=True)
class ExecutionRecord:
    run: ProgramRun
    input_json: str
    environment_json: str
    request_hash: str
    dispatch_status: str = "not_dispatched"
    result_projection: dict[str, object] | None = None
    persist_result: bool = False
    result_reference: dict[str, object] | None = None
    recovery_attempts: int = 0
    projection_version: int = 0


class EnvironmentCatalog(Protocol):
    def resolve(self, profile_id: str) -> str: ...


class ExecutionRepository(Protocol):
    def by_key(self, owner: str, key: str) -> ExecutionRecord | None: ...
    def owned(self, owner: str, run_id: str) -> ExecutionRecord | None: ...
    def insert(self, record: ExecutionRecord) -> ExecutionRecord: ...
    def commit(self) -> None: ...
    def save_state(self, run: ProgramRun, *, expected_version: int) -> None: ...


def submit_execution(
    repository: ExecutionRepository,
    catalog: EnvironmentCatalog,
    *,
    owner: str,
    active: bool,
    command: ExecutionSubmission
    | DataPreparationSubmission
    | DatasetSubmission
    | DatasetCheckSubmission
    | FactorEvaluationSubmission
    | StrategyRunSubmission
    | FixedBacktestSubmission
    | ModelBaselineSubmission
    | ModelValidationSubmission
    | AdjustmentSubmission,
    now: datetime,
    queue: str,
    storage_available: bool = True,
    check_access: Callable[[ExecutionRecord], None] | None = None,
    automation_plan_ref: str | None = None,
    commit: bool = True,
) -> tuple[ExecutionRecord, bool]:
    if not active:
        raise ExecutionForbiddenError("当前用户不可提交执行请求。")
    existing = repository.by_key(owner, command.idempotency_key)
    if existing:
        if (
            existing.request_hash != command.request_hash
            or existing.run.automation_plan_ref != automation_plan_ref
        ):
            raise IdempotencyConflictError("同一幂等键对应了不同输入或环境，请使用新键。")
        if check_access is not None:
            check_access(existing)
        return existing, True
    if command.persist_result and not storage_available:
        raise ExecutionEnvironmentError("长期结果存储未配置。")
    environment_json = catalog.resolve(command.environment_profile_id)
    environment = json.loads(environment_json)
    operation = OPERATION if isinstance(command, ExecutionSubmission) else command.operation
    if environment.get("operation", OPERATION) != operation:
        raise ExecutionEnvironmentError("执行环境与请求操作不匹配。")
    input_hash = content_hash(json.loads(command.input_json))
    max_attempts = environment.get("execution_policy", {}).get("max_attempts", 1)
    spec = ProgramRunCreateSpec(
        owner_ref=owner,
        task_id=None,
        domain_run_ref=json.loads(command.input_json)["source_run_id"]
        if isinstance(command, FixedBacktestSubmission)
        else json.loads(command.input_json)["application_id"]
        if isinstance(command, StrategyRunSubmission)
        else json.loads(command.input_json)["experiment_id"]
        if isinstance(command, ModelBaselineSubmission)
        else json.loads(command.input_json)["baseline_run_id"]
        if isinstance(command, ModelValidationSubmission)
        else json.loads(command.input_json)["configuration_id"]
        if isinstance(
            command, (DatasetSubmission, DatasetCheckSubmission, FactorEvaluationSubmission)
        )
        else None,
        runner=RunnerRef(RunnerType.PROGRAM, operation, environment["adapter_hash"]),
        input_snapshots=(
            InputSnapshotRef(
                "wealth-os",
                "fixed_backtest_input"
                if isinstance(command, FixedBacktestSubmission)
                else "model_validation_input"
                if isinstance(command, ModelValidationSubmission)
                else "model_baseline_input"
                if isinstance(command, ModelBaselineSubmission)
                else "strategy_run_input"
                if isinstance(command, StrategyRunSubmission)
                else "factor_evaluation_input"
                if operation == "factor.evaluate"
                else "dataset_input"
                if operation in {"dataset.create", "dataset.check"}
                else "data_preparation_input"
                if operation == "data.prepare"
                else "adjustment_input"
                if isinstance(command, AdjustmentSubmission)
                else "risk_input",
                input_hash,
                "v1",
                input_hash,
            ),
        ),
        configuration_hash=content_hash(
            {
                "operation": operation,
                "max_attempts": max_attempts,
                "queue": queue,
                **({"persist_result": True} if command.persist_result else {}),
            }
        ),
        environment_hash=content_hash(environment),
        queue=QueueSpec(queue, 50, now),
        idempotency_namespace=f"{operation}:{owner}",
        idempotency_key=command.idempotency_key,
        correlation_id=str(uuid4()),
        automation_plan_ref=automation_plan_ref,
        max_attempts=max_attempts,
        required_artifact_kinds=frozenset(),
    )
    run = create_or_reuse_program_run(spec, existing=None, run_id=str(uuid4()), created_at=now)
    run = replace(run, progress=replace(run.progress, message="请求已登记，等待宿主派发。"))
    requested = ExecutionRecord(
        run,
        command.input_json,
        environment_json,
        command.request_hash,
        persist_result=command.persist_result,
    )
    if check_access is not None:
        check_access(requested)
    stored = repository.insert(requested)
    if (
        stored.request_hash != command.request_hash
        or stored.run.automation_plan_ref != automation_plan_ref
    ):
        raise IdempotencyConflictError("同一幂等键对应了不同输入或环境，请使用新键。")
    if commit:
        repository.commit()
    return stored, stored.run.run_id != run.run_id


def query_execution(
    repository: ExecutionRepository, *, owner: str, active: bool, run_id: str
) -> ExecutionRecord:
    if not active:
        raise ExecutionForbiddenError("当前用户不可查询执行请求。")
    record = repository.owned(owner, run_id)
    if record is None:
        raise ExecutionNotFoundError("未找到该运行。")
    return record


def request_cancellation(
    repository: ExecutionRepository,
    *,
    owner: str,
    active: bool,
    run_id: str,
    request_id: str,
    reason: str,
    expected_version: int,
    now: datetime,
) -> ExecutionRecord:
    from app.domain.program_run import CancelRequest, ProgramAttemptStatus

    record = query_execution(repository, owner=owner, active=active, run_id=run_id)
    run = record.run
    request = CancelRequest(
        request_id,
        owner,
        reason,
        run.cancel_request.requested_at
        if run.cancel_request and run.cancel_request.request_id == request_id
        else now,
    )
    updated = run.request_cancel(request, expected_version=expected_version)
    if updated is run:
        return record
    repository.save_state(updated, expected_version=run.lock_version)
    if run.current_attempt.status == ProgramAttemptStatus.QUEUED:
        cancelled = updated.cancel(occurred_at=now, expected_version=updated.lock_version)
        repository.save_state(cancelled, expected_version=updated.lock_version)
    repository.commit()
    return query_execution(repository, owner=owner, active=active, run_id=run_id)


class ResultReader(Protocol):
    def read(self, record: ExecutionRecord, *, max_bytes: int) -> dict[str, object]: ...


def query_result(
    repository: ExecutionRepository,
    reader: ResultReader,
    *,
    owner: str,
    active: bool,
    run_id: str,
    max_bytes: int,
    check_access: Callable[[ExecutionRecord], None] | None = None,
) -> tuple[ExecutionRecord, dict[str, object]]:
    record = query_execution(repository, owner=owner, active=active, run_id=run_id)
    if record.run.status.value != "SUCCEEDED" or record.result_reference is None:
        raise ExecutionNotFoundError("该运行没有已登记的长期结果。")
    if check_access is not None:
        check_access(record)
    return record, reader.read(record, max_bytes=max_bytes)
