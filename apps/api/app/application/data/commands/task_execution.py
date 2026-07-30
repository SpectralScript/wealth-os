"""TaskRun 领取、租约、完成、重试、取消与失联接管命令。"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    ContentHash,
    ControlAuditAction,
    ControlAuditEvent,
    ControlAuditResourceType,
    DataExecutionAttempt,
    DataRun,
    DataTaskKind,
    DataTaskRun,
    ExecutionAttemptState,
    ExecutionAttemptStatus,
    RunErrorCode,
    RunPartitionStatus,
    RunState,
    RunStatus,
    TaskState,
    TaskStatus,
    validate_attempt_sequence,
)
from app.domain.data.configuration import freeze_non_secret_json

_STABLE_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_DEFAULT_RETRYABLE_ERRORS = frozenset(
    {
        RunErrorCode.QUOTA_EXHAUSTED,
        RunErrorCode.RATE_LIMITED,
        RunErrorCode.SOURCE_UNAVAILABLE,
        RunErrorCode.PARTIAL_RESPONSE,
        RunErrorCode.RAW_PERSIST_FAILED,
        RunErrorCode.CANONICAL_COMMIT_FAILED,
        RunErrorCode.RELEASE_CONFLICT,
        RunErrorCode.INTERNAL_ERROR,
        RunErrorCode.EXECUTION_TIMED_OUT,
        RunErrorCode.WORKER_LEASE_EXPIRED,
    }
)


class TaskExecutionError(RuntimeError):
    """Task execution control plane 的稳定应用错误。"""


class TaskExecutionNotFoundError(TaskExecutionError):
    """Run、TaskRun 或 ExecutionAttempt 不存在。"""


class TaskExecutionStateError(TaskExecutionError):
    """请求与当前状态机不一致。"""


class TaskExecutionConcurrencyError(TaskExecutionError):
    """Task、Attempt 或 Run 已被其他执行者推进。"""


class TaskLeaseOwnershipError(TaskExecutionError):
    """原始 lease token 不属于目标 Attempt。"""


class TaskLeaseExpiredError(TaskExecutionError):
    """Attempt lease 已过期，Worker 不再拥有完成权。"""


@dataclass(frozen=True, slots=True)
class TaskRetryPolicy:
    """同一 TaskRun 内追加 Attempt 的确定性退避政策。"""

    max_attempts: int = 3
    initial_delay_seconds: int = 30
    backoff_multiplier: float = 2.0
    max_delay_seconds: int = 900
    retryable_error_codes: frozenset[RunErrorCode] = field(
        default_factory=lambda: _DEFAULT_RETRYABLE_ERRORS
    )
    retry_timed_out: bool = True
    retry_lease_expired: bool = True

    def __post_init__(self) -> None:
        if (
            isinstance(self.max_attempts, bool)
            or not isinstance(self.max_attempts, int)
            or not 1 <= self.max_attempts <= 20
        ):
            raise ValueError("max_attempts 必须在 1 到 20 之间。")
        for name, value, maximum in (
            ("initial_delay_seconds", self.initial_delay_seconds, 86_400),
            ("max_delay_seconds", self.max_delay_seconds, 604_800),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
                raise ValueError(f"{name} 必须在 0 到 {maximum} 之间。")
        if self.max_delay_seconds < self.initial_delay_seconds:
            raise ValueError("max_delay_seconds 不能小于 initial_delay_seconds。")
        if (
            isinstance(self.backoff_multiplier, bool)
            or not isinstance(self.backoff_multiplier, (int, float))
            or not 1 <= self.backoff_multiplier <= 10
        ):
            raise ValueError("backoff_multiplier 必须在 1 到 10 之间。")
        codes = frozenset(self.retryable_error_codes)
        if any(not isinstance(code, RunErrorCode) for code in codes):
            raise TypeError("retryable_error_codes 必须由 RunErrorCode 组成。")
        object.__setattr__(self, "retryable_error_codes", codes)
        object.__setattr__(self, "backoff_multiplier", float(self.backoff_multiplier))

    def should_retry(
        self,
        attempt: DataExecutionAttempt,
        *,
        outcome: ExecutionAttemptStatus,
        error_code: RunErrorCode,
    ) -> bool:
        if attempt.attempt_number >= self.max_attempts:
            return False
        if outcome is ExecutionAttemptStatus.TIMED_OUT:
            return self.retry_timed_out
        if outcome is ExecutionAttemptStatus.LEASE_EXPIRED:
            return self.retry_lease_expired
        return error_code in self.retryable_error_codes

    def retry_at(
        self,
        *,
        attempt_number: int,
        occurred_at: datetime,
    ) -> datetime:
        exponent = max(attempt_number - 1, 0)
        delay = min(
            int(self.initial_delay_seconds * (self.backoff_multiplier**exponent)),
            self.max_delay_seconds,
        )
        return occurred_at + timedelta(seconds=delay)


@runtime_checkable
class TaskRetryPolicyProvider(Protocol):
    """按 TaskKind 解析有界 retry policy 的应用端口。"""

    def for_task(self, task: DataTaskRun) -> TaskRetryPolicy: ...


class StaticTaskRetryPolicyProvider(TaskRetryPolicyProvider):
    def __init__(
        self,
        *,
        default: TaskRetryPolicy | None = None,
        overrides: Mapping[DataTaskKind, TaskRetryPolicy] | None = None,
    ) -> None:
        self._default = default or TaskRetryPolicy()
        override_values = dict(overrides or {})
        if any(
            not isinstance(kind, DataTaskKind) or not isinstance(policy, TaskRetryPolicy)
            for kind, policy in override_values.items()
        ):
            raise TypeError("retry policy override 必须使用 DataTaskKind 和 TaskRetryPolicy。")
        self._overrides = MappingProxyType(override_values)

    def for_task(self, task: DataTaskRun) -> TaskRetryPolicy:
        return self._overrides.get(task.task_kind, self._default)


@runtime_checkable
class TaskQueueRouter(Protocol):
    """把 TaskKind 映射到平台队列，不读取数据库或动态执行代码。"""

    def queue_for(self, task: DataTaskRun) -> str: ...


class StaticTaskQueueRouter(TaskQueueRouter):
    def __init__(
        self,
        *,
        default_queue: str = "data.default",
        overrides: Mapping[DataTaskKind, str] | None = None,
    ) -> None:
        _validate_stable_ref(default_queue, field_name="default_queue")
        override_values = dict(overrides or {})
        for kind, queue in override_values.items():
            if not isinstance(kind, DataTaskKind):
                raise TypeError("queue override key 必须是 DataTaskKind。")
            _validate_stable_ref(queue, field_name="queue override")
        self._default_queue = default_queue
        self._overrides = MappingProxyType(override_values)

    def queue_for(self, task: DataTaskRun) -> str:
        return self._overrides.get(task.task_kind, self._default_queue)


@dataclass(frozen=True, slots=True)
class ClaimTaskRequest:
    queue_name: str
    worker_id: str
    lease_seconds: int = 300
    scan_limit: int = 100

    def __post_init__(self) -> None:
        _validate_stable_ref(self.queue_name, field_name="queue_name")
        _validate_stable_ref(self.worker_id, field_name="worker_id")
        _validate_lease_seconds(self.lease_seconds)
        _validate_limit(self.scan_limit, maximum=1000)


@dataclass(frozen=True, slots=True)
class FinishTaskAttemptRequest:
    attempt_id: str
    lease_token: str = field(repr=False)
    outcome: ExecutionAttemptStatus
    exit_code: int | None = None
    exit_reason: str | None = None
    error_code: RunErrorCode | None = None
    error_message: str | None = None
    output_refs: tuple[str, ...] = ()
    resource_usage: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.outcome not in {
            ExecutionAttemptStatus.SUCCEEDED,
            ExecutionAttemptStatus.FAILED,
            ExecutionAttemptStatus.CANCELLED,
            ExecutionAttemptStatus.TIMED_OUT,
        }:
            raise ValueError("Worker 只能报告 succeeded/failed/cancelled/timed_out。")
        if not isinstance(self.lease_token, str) or not self.lease_token:
            raise ValueError("lease_token 不能为空。")
        if self.outcome is ExecutionAttemptStatus.FAILED and self.error_code is None:
            raise ValueError("failed outcome 必须声明 error_code。")
        if self.outcome is ExecutionAttemptStatus.SUCCEEDED and any(
            value is not None
            for value in (
                self.error_code,
                self.error_message,
            )
        ):
            raise ValueError("succeeded outcome 不能携带错误。")
        object.__setattr__(self, "output_refs", tuple(self.output_refs))
        object.__setattr__(
            self,
            "resource_usage",
            freeze_non_secret_json(
                self.resource_usage,
                field="finish_task_attempt.resource_usage",
            ),
        )


@dataclass(frozen=True, slots=True)
class TaskClaim:
    task: DataTaskRun
    attempt: DataExecutionAttempt
    run: DataRun
    lease_token: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class TaskAttemptResult:
    task: DataTaskRun
    attempt: DataExecutionAttempt
    run: DataRun
    changed: bool


@dataclass(frozen=True, slots=True)
class TaskRecoveryResult:
    inspected: int
    retried: int
    failed: int
    concurrent_skips: int


@dataclass(frozen=True, slots=True)
class CancelRunResult:
    run: DataRun
    tasks: tuple[DataTaskRun, ...]
    attempts: tuple[DataExecutionAttempt, ...]
    changed: bool


class TaskExecutionCoordinator:
    """Worker 的唯一执行控制面；Worker 不直接访问 ORM 或 Repository。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        retry_policy_provider: TaskRetryPolicyProvider | None = None,
        queue_router: TaskQueueRouter | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
        lease_token_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._retry_policies = retry_policy_provider or StaticTaskRetryPolicyProvider()
        self._queue_router = queue_router or StaticTaskQueueRouter()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))
        self._lease_token_factory = lease_token_factory or (lambda: secrets.token_urlsafe(32))

    def claim_ready_task(
        self,
        request: ClaimTaskRequest,
        *,
        observed_at: datetime | None = None,
    ) -> TaskClaim | None:
        if not isinstance(request, ClaimTaskRequest):
            raise TypeError("request 必须是 ClaimTaskRequest。")
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        for _ in range(3):
            try:
                claim = self._claim_once(request, observed_at=now)
            except DataConcurrencyError:
                continue
            if claim is not None:
                return claim
            return None
        raise TaskExecutionConcurrencyError("连续三次领取均发生并发冲突。")

    def start_attempt(
        self,
        attempt_id: str,
        lease_token: str,
        *,
        observed_at: datetime | None = None,
    ) -> TaskAttemptResult:
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            task, attempt, run = self._load_attempt_context(
                unit_of_work,
                attempt_id,
                lease_token,
            )
            if attempt.status is ExecutionAttemptStatus.RUNNING:
                return TaskAttemptResult(task, attempt, run, changed=False)
            if attempt.status is not ExecutionAttemptStatus.CLAIMED:
                raise TaskExecutionStateError("只有 claimed Attempt 可以开始执行。")
            self._require_live_lease(attempt, observed_at=now)
            updated = attempt.transition(
                ExecutionAttemptStatus.RUNNING,
                occurred_at=now,
            )
            self._update_attempt(unit_of_work, attempt, updated)
            unit_of_work.commit()
            return TaskAttemptResult(task, updated, run, changed=True)

    def heartbeat_attempt(
        self,
        attempt_id: str,
        lease_token: str,
        *,
        lease_seconds: int = 300,
        observed_at: datetime | None = None,
    ) -> TaskAttemptResult:
        _validate_lease_seconds(lease_seconds)
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            task, attempt, run = self._load_attempt_context(
                unit_of_work,
                attempt_id,
                lease_token,
            )
            self._require_live_lease(attempt, observed_at=now)
            updated = attempt.heartbeat(
                occurred_at=now,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
            )
            self._update_attempt(unit_of_work, attempt, updated)
            unit_of_work.commit()
            return TaskAttemptResult(task, updated, run, changed=True)

    def finish_attempt(
        self,
        request: FinishTaskAttemptRequest,
        *,
        observed_at: datetime | None = None,
    ) -> TaskAttemptResult:
        if not isinstance(request, FinishTaskAttemptRequest):
            raise TypeError("request 必须是 FinishTaskAttemptRequest。")
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        try:
            with self._unit_of_work_factory() as unit_of_work:
                task, attempt, run = self._load_attempt_context(
                    unit_of_work,
                    request.attempt_id,
                    request.lease_token,
                )
                if ExecutionAttemptState(status=attempt.status).terminal:
                    if attempt.status is request.outcome:
                        return TaskAttemptResult(task, attempt, run, changed=False)
                    raise TaskExecutionStateError("ExecutionAttempt 已由不同终态完成。")
                self._require_live_lease(attempt, observed_at=now)
                (
                    exit_code,
                    exit_reason,
                    error_code,
                    error_message,
                ) = self._normalized_finish(request)
                finished_attempt = attempt.transition(
                    request.outcome,
                    occurred_at=now,
                    exit_code=exit_code,
                    exit_reason=exit_reason,
                    error_code=error_code,
                    error_message=error_message,
                    resource_usage=request.resource_usage,
                )
                finished_task = self._task_after_attempt(
                    task,
                    finished_attempt,
                    output_refs=request.output_refs,
                    occurred_at=now,
                )
                self._update_attempt(unit_of_work, attempt, finished_attempt)
                self._update_task(unit_of_work, task, finished_task)
                resulting_run = self._finish_workflow_after_task(
                    unit_of_work,
                    run=run,
                    task=finished_task,
                    occurred_at=now,
                )
                unit_of_work.commit()
                return TaskAttemptResult(
                    finished_task,
                    finished_attempt,
                    resulting_run,
                    changed=True,
                )
        except DataConcurrencyError as exc:
            raise TaskExecutionConcurrencyError("Attempt 完成权已被其他执行者取得。") from exc

    def release_due_retries(
        self,
        *,
        observed_at: datetime | None = None,
        limit: int = 100,
    ) -> int:
        _validate_limit(limit, maximum=1000)
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            task_ids = tuple(
                task.id
                for task in unit_of_work.data_task_runs.list_retry_due(
                    due_at=now,
                    limit=limit,
                )
            )
        released = 0
        for task_id in task_ids:
            try:
                with self._unit_of_work_factory() as unit_of_work:
                    task = unit_of_work.data_task_runs.get(task_id)
                    if (
                        task is None
                        or task.status is not TaskStatus.WAITING_RETRY
                        or task.next_retry_at is None
                        or task.next_retry_at > now
                    ):
                        continue
                    ready = task.transition(TaskStatus.READY, occurred_at=now)
                    self._update_task(unit_of_work, task, ready)
                    unit_of_work.commit()
                    released += 1
            except DataConcurrencyError:
                continue
        return released

    def reclaim_expired(
        self,
        *,
        observed_at: datetime | None = None,
        limit: int = 100,
    ) -> TaskRecoveryResult:
        _validate_limit(limit, maximum=1000)
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        with self._unit_of_work_factory() as unit_of_work:
            attempt_ids = tuple(
                attempt.id
                for attempt in unit_of_work.execution_attempts.list_expired_active(
                    expired_at=now,
                    limit=limit,
                )
            )
        retried = failed = concurrent_skips = 0
        for attempt_id in attempt_ids:
            try:
                retrying = self._reclaim_one(attempt_id, observed_at=now)
            except (DataConcurrencyError, TaskExecutionConcurrencyError):
                concurrent_skips += 1
                continue
            if retrying is None:
                concurrent_skips += 1
            elif retrying:
                retried += 1
            else:
                failed += 1
        return TaskRecoveryResult(
            inspected=len(attempt_ids),
            retried=retried,
            failed=failed,
            concurrent_skips=concurrent_skips,
        )

    def cancel_run(
        self,
        run_id: str,
        *,
        requested_by: str,
        reason: str,
        observed_at: datetime | None = None,
    ) -> CancelRunResult:
        _validate_stable_ref(requested_by, field_name="requested_by")
        _validate_reason(reason)
        now = _aware_utc(observed_at or self._clock(), field_name="observed_at")
        try:
            with self._unit_of_work_factory() as unit_of_work:
                run = unit_of_work.data_runs.get(run_id)
                if run is None:
                    raise TaskExecutionNotFoundError("DataRun 不存在。")
                result = cancel_run_in_unit_of_work(
                    unit_of_work,
                    run,
                    occurred_at=now,
                    requested_by=requested_by,
                    reason=reason,
                )
                if result.changed:
                    unit_of_work.commit()
                return result
        except DataConcurrencyError as exc:
            raise TaskExecutionConcurrencyError("取消 Run 时状态已变化。") from exc

    def _claim_once(
        self,
        request: ClaimTaskRequest,
        *,
        observed_at: datetime,
    ) -> TaskClaim | None:
        with self._unit_of_work_factory() as unit_of_work:
            candidates = unit_of_work.data_task_runs.list_ready(limit=request.scan_limit)
            for candidate in candidates:
                if self._queue_router.queue_for(candidate) != request.queue_name:
                    continue
                task = unit_of_work.data_task_runs.get(candidate.id)
                if task is None or task.status is not TaskStatus.READY:
                    continue
                run = unit_of_work.data_runs.get(task.run_id)
                if run is None:
                    raise TaskExecutionNotFoundError("TaskRun 对应的 DataRun 不存在。")
                if RunState(
                    status=run.status,
                    degraded=run.degraded,
                    degradation_reasons=run.degradation_reasons,
                ).terminal:
                    continue
                if task.run_partition_id is not None:
                    partition = unit_of_work.run_partitions.get(task.run_partition_id)
                    if partition is None:
                        raise TaskExecutionNotFoundError(
                            "TaskRun 对应的 RunPartition 不存在。"
                        )
                    if partition.status is RunPartitionStatus.PENDING:
                        running_partition = partition.transition(
                            RunPartitionStatus.RUNNING,
                            occurred_at=observed_at,
                        )
                        if not unit_of_work.run_partitions.update(
                            running_partition,
                            expected_lock_version=partition.lock_version,
                        ):
                            raise DataConcurrencyError("RunPartition 已被其他任务推进。")
                    elif partition.status is not RunPartitionStatus.RUNNING:
                        continue
                running_task = task.transition(
                    TaskStatus.RUNNING,
                    occurred_at=observed_at,
                )
                if not unit_of_work.data_task_runs.update_state(
                    running_task,
                    expected_lock_version=task.lock_version,
                ):
                    continue
                attempts = tuple(unit_of_work.execution_attempts.list_for_task(task.id))
                validate_attempt_sequence(running_task, attempts)
                if any(not ExecutionAttemptState(status=item.status).terminal for item in attempts):
                    raise TaskExecutionStateError("刚领取的 TaskRun 不能同时存在 active Attempt。")
                resulting_run = run
                if run.status is RunStatus.QUEUED:
                    resulting_run = run.transition(
                        RunStatus.PLANNING,
                        occurred_at=observed_at,
                    )
                    if not unit_of_work.data_runs.update_state(
                        resulting_run,
                        expected_lock_version=run.lock_version,
                    ):
                        raise DataConcurrencyError("Run 已被其他任务推进。")
                lease_token = self._lease_token_factory()
                if not isinstance(lease_token, str) or len(lease_token) < 16:
                    raise TaskExecutionError("lease_token_factory 必须生成至少 16 字符的字符串。")
                attempt = DataExecutionAttempt(
                    id=self._id_factory(),
                    task_run_id=task.id,
                    attempt_number=len(attempts) + 1,
                    status=ExecutionAttemptStatus.CLAIMED,
                    queue_name=request.queue_name,
                    worker_id=request.worker_id,
                    lease_token_hash=_lease_token_hash(lease_token),
                    lease_acquired_at=observed_at,
                    lease_expires_at=observed_at + timedelta(seconds=request.lease_seconds),
                    heartbeat_at=observed_at,
                    started_at=None,
                    finished_at=None,
                    exit_code=None,
                    exit_reason=None,
                    error_code=None,
                    error_message=None,
                    resource_usage={},
                    created_at=observed_at,
                    lock_version=1,
                )
                validate_attempt_sequence(running_task, (*attempts, attempt))
                unit_of_work.execution_attempts.append(attempt)
                unit_of_work.commit()
                return TaskClaim(
                    task=running_task,
                    attempt=attempt,
                    run=resulting_run,
                    lease_token=lease_token,
                )
        return None

    def _load_attempt_context(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        attempt_id: str,
        lease_token: str,
    ) -> tuple[DataTaskRun, DataExecutionAttempt, DataRun]:
        attempt = unit_of_work.execution_attempts.get(attempt_id)
        if attempt is None:
            raise TaskExecutionNotFoundError("ExecutionAttempt 不存在。")
        _verify_lease_token(attempt, lease_token)
        task = unit_of_work.data_task_runs.get(attempt.task_run_id)
        if task is None:
            raise TaskExecutionNotFoundError("ExecutionAttempt 对应的 TaskRun 不存在。")
        run = unit_of_work.data_runs.get(task.run_id)
        if run is None:
            raise TaskExecutionNotFoundError("TaskRun 对应的 DataRun 不存在。")
        return task, attempt, run

    @staticmethod
    def _require_live_lease(
        attempt: DataExecutionAttempt,
        *,
        observed_at: datetime,
    ) -> None:
        if observed_at >= attempt.lease_expires_at:
            raise TaskLeaseExpiredError("lease 已到期，必须由回收命令决定后续状态。")

    @staticmethod
    def _normalized_finish(
        request: FinishTaskAttemptRequest,
    ) -> tuple[int | None, str | None, RunErrorCode | None, str | None]:
        if request.outcome is ExecutionAttemptStatus.SUCCEEDED:
            return 0, request.exit_reason, None, None
        if request.outcome is ExecutionAttemptStatus.CANCELLED:
            return (
                request.exit_code,
                request.exit_reason or "Worker 确认任务已取消。",
                RunErrorCode.CANCELLED,
                request.error_message or "任务已取消。",
            )
        if request.outcome is ExecutionAttemptStatus.TIMED_OUT:
            return (
                request.exit_code,
                request.exit_reason or "执行超过受控时间上限。",
                request.error_code or RunErrorCode.EXECUTION_TIMED_OUT,
                request.error_message or "任务执行超时。",
            )
        return (
            request.exit_code,
            request.exit_reason,
            request.error_code,
            request.error_message,
        )

    def _task_after_attempt(
        self,
        task: DataTaskRun,
        attempt: DataExecutionAttempt,
        *,
        output_refs: tuple[str, ...],
        occurred_at: datetime,
    ) -> DataTaskRun:
        if task.status is not TaskStatus.RUNNING:
            raise TaskExecutionStateError("完成 Attempt 时 TaskRun 必须是 running。")
        if attempt.status is ExecutionAttemptStatus.SUCCEEDED:
            return task.transition(
                TaskStatus.SUCCEEDED,
                occurred_at=occurred_at,
                output_refs=output_refs,
            )
        if attempt.status is ExecutionAttemptStatus.CANCELLED:
            return task.transition(
                TaskStatus.CANCELLED,
                occurred_at=occurred_at,
                error_code=RunErrorCode.CANCELLED,
                error_message=attempt.error_message or "任务已取消。",
            )
        assert attempt.error_code is not None
        policy = self._retry_policies.for_task(task)
        if policy.should_retry(
            attempt,
            outcome=attempt.status,
            error_code=attempt.error_code,
        ):
            return task.transition(
                TaskStatus.WAITING_RETRY,
                occurred_at=occurred_at,
                next_retry_at=policy.retry_at(
                    attempt_number=attempt.attempt_number,
                    occurred_at=occurred_at,
                ),
            )
        return task.transition(
            TaskStatus.FAILED,
            occurred_at=occurred_at,
            error_code=attempt.error_code,
            error_message=attempt.error_message or "任务执行失败且不再重试。",
        )

    def _finish_workflow_after_task(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        task: DataTaskRun,
        occurred_at: datetime,
    ) -> DataRun:
        if task.status is TaskStatus.WAITING_RETRY:
            return run
        if task.status in {TaskStatus.FAILED, TaskStatus.CANCELLED}:
            return self._fail_workflow(
                unit_of_work,
                run=run,
                task=task,
                occurred_at=occurred_at,
            )
        if task.status is not TaskStatus.SUCCEEDED:
            return run
        self._complete_partition_if_ready(
            unit_of_work,
            task=task,
            occurred_at=occurred_at,
        )
        tasks = tuple(unit_of_work.data_task_runs.list_for_run(run.id))
        by_key = {item.task_key: item for item in tasks}
        for candidate in tasks:
            if candidate.status is not TaskStatus.PENDING:
                continue
            dependencies = tuple(by_key.get(key) for key in candidate.dependency_keys)
            if any(item is None for item in dependencies):
                raise TaskExecutionStateError("TaskRun DAG 引用了不存在的依赖。")
            if all(
                item is not None
                and item.status in {TaskStatus.SUCCEEDED, TaskStatus.SKIPPED}
                for item in dependencies
            ):
                ready = candidate.transition(
                    TaskStatus.READY,
                    occurred_at=occurred_at,
                )
                self._update_task(unit_of_work, candidate, ready)
        unit_of_work.flush()
        refreshed_tasks = tuple(unit_of_work.data_task_runs.list_for_run(run.id))
        if not refreshed_tasks or any(
            item.status not in {TaskStatus.SUCCEEDED, TaskStatus.SKIPPED}
            for item in refreshed_tasks
        ):
            return run
        return self._succeed_run(
            unit_of_work,
            run=run,
            tasks=refreshed_tasks,
            occurred_at=occurred_at,
        )

    def _fail_workflow(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        task: DataTaskRun,
        occurred_at: datetime,
    ) -> DataRun:
        target = (
            RunStatus.CANCELLED
            if task.status is TaskStatus.CANCELLED
            else (
                RunStatus.QUALITY_BLOCKED
                if task.error_code is RunErrorCode.QUALITY_BLOCKED
                else RunStatus.FAILED
            )
        )
        error_code = (
            RunErrorCode.CANCELLED
            if target is RunStatus.CANCELLED
            else task.error_code
        )
        state = RunState(
            status=run.status,
            degraded=run.degraded,
            degradation_reasons=run.degradation_reasons,
        )
        if state.terminal:
            if run.status is target:
                return run
            raise TaskExecutionStateError("Task 终态与既有 Run 终态冲突。")
        current = run
        if target is RunStatus.QUALITY_BLOCKED:
            current = self._advance_run_to_validating(
                unit_of_work,
                run=current,
                occurred_at=occurred_at,
            )
        updated = current.transition(
            target,
            occurred_at=occurred_at,
            error_code=error_code,
            error_message=task.error_message,
            summary={"terminal_task_run_id": task.id},
        )
        if not unit_of_work.data_runs.update_state(
            updated,
            expected_lock_version=current.lock_version,
        ):
            raise DataConcurrencyError("Run 终态已被其他 Task 推进。")
        self._stop_remaining_tasks(
            unit_of_work,
            run_id=run.id,
            terminal_task_id=task.id,
            occurred_at=occurred_at,
        )
        self._fail_partition(
            unit_of_work,
            task=task,
            target=target,
            occurred_at=occurred_at,
        )
        return updated

    def _complete_partition_if_ready(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        task: DataTaskRun,
        occurred_at: datetime,
    ) -> None:
        if task.run_partition_id is None:
            return
        partition = unit_of_work.run_partitions.get(task.run_partition_id)
        if partition is None or partition.status is not RunPartitionStatus.RUNNING:
            return
        partition_tasks = tuple(
            item
            for item in unit_of_work.data_task_runs.list_for_run(task.run_id)
            if item.run_partition_id == partition.id
        )
        if not partition_tasks or any(
            item.id != task.id
            and item.status not in {TaskStatus.SUCCEEDED, TaskStatus.SKIPPED}
            for item in partition_tasks
        ):
            return
        succeeded = partition.transition(
            RunPartitionStatus.SUCCEEDED,
            occurred_at=occurred_at,
        )
        if not unit_of_work.run_partitions.update(
            succeeded,
            expected_lock_version=partition.lock_version,
        ):
            raise DataConcurrencyError("完成 RunPartition 时发生并发冲突。")

    def _fail_partition(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        task: DataTaskRun,
        target: RunStatus,
        occurred_at: datetime,
    ) -> None:
        if task.run_partition_id is None:
            return
        partition = unit_of_work.run_partitions.get(task.run_partition_id)
        if partition is None or partition.status is not RunPartitionStatus.RUNNING:
            return
        if target is RunStatus.CANCELLED:
            partition_target = RunPartitionStatus.CANCELLED
            error_code = RunErrorCode.CANCELLED
        elif target is RunStatus.QUALITY_BLOCKED:
            partition_target = RunPartitionStatus.QUALITY_BLOCKED
            error_code = RunErrorCode.QUALITY_BLOCKED
        else:
            partition_target = RunPartitionStatus.FAILED
            error_code = task.error_code or RunErrorCode.INTERNAL_ERROR
        failed = partition.transition(
            partition_target,
            occurred_at=occurred_at,
            error_code=error_code,
            error_message=task.error_message,
        )
        if not unit_of_work.run_partitions.update(
            failed,
            expected_lock_version=partition.lock_version,
        ):
            raise DataConcurrencyError("结束 RunPartition 时发生并发冲突。")

    def _stop_remaining_tasks(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run_id: str,
        terminal_task_id: str,
        occurred_at: datetime,
    ) -> None:
        for candidate in unit_of_work.data_task_runs.list_for_run(run_id):
            if candidate.id == terminal_task_id or TaskState(
                status=candidate.status
            ).terminal:
                continue
            if candidate.status in {TaskStatus.PENDING, TaskStatus.READY}:
                stopped = candidate.transition(
                    TaskStatus.SKIPPED,
                    occurred_at=occurred_at,
                )
            elif candidate.status is TaskStatus.WAITING_RETRY:
                stopped = candidate.transition(
                    TaskStatus.CANCELLED,
                    occurred_at=occurred_at,
                    error_code=RunErrorCode.CANCELLED,
                    error_message="上游任务已结束 Run。",
                )
            else:
                continue
            self._update_task(unit_of_work, candidate, stopped)

    def _succeed_run(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        tasks: tuple[DataTaskRun, ...],
        occurred_at: datetime,
    ) -> DataRun:
        current = self._advance_run_to_validating(
            unit_of_work,
            run=run,
            occurred_at=occurred_at,
        )
        if current.status is RunStatus.VALIDATING:
            publishing = current.transition(
                RunStatus.PUBLISHING,
                occurred_at=occurred_at,
                summary=current.summary,
            )
            if not unit_of_work.data_runs.update_state(
                publishing,
                expected_lock_version=current.lock_version,
            ):
                raise DataConcurrencyError("Run publishing 状态发生并发冲突。")
            unit_of_work.flush()
            current = publishing
        succeeded = current.transition(
            RunStatus.SUCCEEDED,
            occurred_at=occurred_at,
            summary={
                **dict(current.summary),
                "task_count": len(tasks),
                "succeeded_task_count": sum(
                    item.status is TaskStatus.SUCCEEDED for item in tasks
                ),
                "skipped_task_count": sum(
                    item.status is TaskStatus.SKIPPED for item in tasks
                ),
            },
            degraded=current.degraded,
            degradation_reasons=current.degradation_reasons,
        )
        if not unit_of_work.data_runs.update_state(
            succeeded,
            expected_lock_version=current.lock_version,
        ):
            raise DataConcurrencyError("Run succeeded 状态发生并发冲突。")
        return succeeded

    def _advance_run_to_validating(
        self,
        unit_of_work: DataPlatformUnitOfWork,
        *,
        run: DataRun,
        occurred_at: datetime,
    ) -> DataRun:
        current = run
        if current.status is RunStatus.QUEUED:
            planning = current.transition(
                RunStatus.PLANNING,
                occurred_at=occurred_at,
            )
            if not unit_of_work.data_runs.update_state(
                planning,
                expected_lock_version=current.lock_version,
            ):
                raise DataConcurrencyError("Run planning 状态发生并发冲突。")
            unit_of_work.flush()
            current = planning
        if current.status in {RunStatus.PLANNING, RunStatus.WAITING_QUOTA}:
            running = current.transition(
                RunStatus.RUNNING,
                occurred_at=occurred_at,
            )
            if not unit_of_work.data_runs.update_state(
                running,
                expected_lock_version=current.lock_version,
            ):
                raise DataConcurrencyError("Run running 状态发生并发冲突。")
            unit_of_work.flush()
            current = running
        if current.status is RunStatus.RUNNING:
            validating = current.transition(
                RunStatus.VALIDATING,
                occurred_at=occurred_at,
            )
            if not unit_of_work.data_runs.update_state(
                validating,
                expected_lock_version=current.lock_version,
            ):
                raise DataConcurrencyError("Run validating 状态发生并发冲突。")
            unit_of_work.flush()
            current = validating
        return current

    def _reclaim_one(
        self,
        attempt_id: str,
        *,
        observed_at: datetime,
    ) -> bool | None:
        with self._unit_of_work_factory() as unit_of_work:
            attempt = unit_of_work.execution_attempts.get(attempt_id)
            if (
                attempt is None
                or ExecutionAttemptState(status=attempt.status).terminal
                or attempt.lease_expires_at > observed_at
            ):
                return None
            task = unit_of_work.data_task_runs.get(attempt.task_run_id)
            if task is None:
                raise TaskExecutionNotFoundError("过期 Attempt 对应的 TaskRun 不存在。")
            run = unit_of_work.data_runs.get(task.run_id)
            if run is None:
                raise TaskExecutionNotFoundError("过期 TaskRun 对应的 Run 不存在。")
            if task.status is not TaskStatus.RUNNING:
                raise TaskExecutionStateError("active Attempt 对应 TaskRun 必须是 running。")
            expired = attempt.transition(
                ExecutionAttemptStatus.LEASE_EXPIRED,
                occurred_at=observed_at,
                exit_reason="Worker heartbeat 超过 lease 到期时间。",
                error_code=RunErrorCode.WORKER_LEASE_EXPIRED,
                error_message="Worker lease 已过期。",
            )
            recovered_task = self._task_after_attempt(
                task,
                expired,
                output_refs=(),
                occurred_at=observed_at,
            )
            self._update_attempt(unit_of_work, attempt, expired)
            self._update_task(unit_of_work, task, recovered_task)
            self._finish_workflow_after_task(
                unit_of_work,
                run=run,
                task=recovered_task,
                occurred_at=observed_at,
            )
            unit_of_work.commit()
            return recovered_task.status is TaskStatus.WAITING_RETRY

    @staticmethod
    def _update_attempt(
        unit_of_work: DataPlatformUnitOfWork,
        original: DataExecutionAttempt,
        updated: DataExecutionAttempt,
    ) -> None:
        if not unit_of_work.execution_attempts.update_active(
            updated,
            expected_lock_version=original.lock_version,
        ):
            raise DataConcurrencyError("ExecutionAttempt 已被其他执行者推进。")

    @staticmethod
    def _update_task(
        unit_of_work: DataPlatformUnitOfWork,
        original: DataTaskRun,
        updated: DataTaskRun,
    ) -> None:
        if not unit_of_work.data_task_runs.update_state(
            updated,
            expected_lock_version=original.lock_version,
        ):
            raise DataConcurrencyError("TaskRun 已被其他执行者推进。")


def cancel_run_in_unit_of_work(
    unit_of_work: DataPlatformUnitOfWork,
    run: DataRun,
    *,
    occurred_at: datetime,
    requested_by: str,
    reason: str,
) -> CancelRunResult:
    """在调用方事务中原子取消 Run、活动 TaskRun 与活动 Attempt。"""

    _validate_stable_ref(requested_by, field_name="requested_by")
    _validate_reason(reason)
    occurred_at = _aware_utc(occurred_at, field_name="occurred_at")
    if run.status is RunStatus.CANCELLED:
        return CancelRunResult(run, (), (), changed=False)
    if RunState(
        status=run.status,
        degraded=run.degraded,
        degradation_reasons=run.degradation_reasons,
    ).terminal:
        raise TaskExecutionStateError("终态 Run 不允许取消。")
    message = f"{reason}（操作主体：{requested_by}）"
    changed_tasks: list[DataTaskRun] = []
    changed_attempts: list[DataExecutionAttempt] = []
    for task in unit_of_work.data_task_runs.list_for_run(run.id):
        if TaskState(status=task.status).terminal:
            continue
        attempt = unit_of_work.execution_attempts.get_active_for_task(task.id)
        if attempt is not None:
            cancelled_attempt = attempt.transition(
                ExecutionAttemptStatus.CANCELLED,
                occurred_at=occurred_at,
                exit_reason=message,
                error_code=RunErrorCode.CANCELLED,
                error_message=reason,
            )
            if not unit_of_work.execution_attempts.update_active(
                cancelled_attempt,
                expected_lock_version=attempt.lock_version,
            ):
                raise DataConcurrencyError("取消 Attempt 时状态已变化。")
            changed_attempts.append(cancelled_attempt)
        cancelled_task = task.transition(
            TaskStatus.CANCELLED,
            occurred_at=occurred_at,
            error_code=RunErrorCode.CANCELLED,
            error_message=reason,
        )
        if not unit_of_work.data_task_runs.update_state(
            cancelled_task,
            expected_lock_version=task.lock_version,
        ):
            raise DataConcurrencyError("取消 TaskRun 时状态已变化。")
        changed_tasks.append(cancelled_task)
    cancelled_run = run.transition(
        RunStatus.CANCELLED,
        occurred_at=occurred_at,
        error_code=RunErrorCode.CANCELLED,
        error_message=reason,
        summary={
            "cancelled_by": requested_by,
            "cancelled_task_count": len(changed_tasks),
            "cancelled_attempt_count": len(changed_attempts),
        },
    )
    if not unit_of_work.data_runs.update_state(
        cancelled_run,
        expected_lock_version=run.lock_version,
    ):
        raise DataConcurrencyError("取消 Run 时状态已变化。")
    unit_of_work.control_audits.append(
        ControlAuditEvent(
            id=str(uuid5(NAMESPACE_URL, f"data-run:{run.id}:cancelled")),
            resource_type=ControlAuditResourceType.DATA_RUN,
            resource_id=run.id,
            action=ControlAuditAction.RUN_CANCELLED,
            actor=requested_by,
            reason=reason,
            changes={
                "from_status": run.status.value,
                "to_status": cancelled_run.status.value,
                "cancelled_task_count": len(changed_tasks),
                "cancelled_attempt_count": len(changed_attempts),
            },
            occurred_at=occurred_at,
        )
    )
    return CancelRunResult(
        run=cancelled_run,
        tasks=tuple(changed_tasks),
        attempts=tuple(changed_attempts),
        changed=True,
    )


def _lease_token_hash(lease_token: str) -> ContentHash:
    return ContentHash("sha256:" + hashlib.sha256(lease_token.encode("utf-8")).hexdigest())


def _verify_lease_token(
    attempt: DataExecutionAttempt,
    lease_token: str,
) -> None:
    if not isinstance(lease_token, str) or not lease_token:
        raise TaskLeaseOwnershipError("lease token 无效。")
    supplied = _lease_token_hash(lease_token)
    if not hmac.compare_digest(
        supplied.value,
        attempt.lease_token_hash.value,
    ):
        raise TaskLeaseOwnershipError("lease token 无效。")


def _aware_utc(value: datetime, *, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
    return value.astimezone(UTC)


def _validate_stable_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _STABLE_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定引用。")


def _validate_lease_seconds(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 15 <= value <= 3600:
        raise ValueError("lease_seconds 必须在 15 到 3600 之间。")


def _validate_limit(value: int, *, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"limit 必须在 1 到 {maximum} 之间。")


def _validate_reason(value: str) -> None:
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 500:
        raise ValueError("reason 必须非空、无首尾空白且不超过 500 字符。")
