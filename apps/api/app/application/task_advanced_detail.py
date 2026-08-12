"""Task/ProgramRun 高级运行诊断的无持久化读模型。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Literal

from app.application.task_detail import TaskDetailIntegrityError, TaskDetailNotFoundError
from app.domain.program_run import (
    ProgramAttempt,
    ProgramAttemptStatus,
    ProgramRun,
    ProgramRunStatus,
    QueueSpec,
    RunnerType,
)
from app.domain.task import Task, TaskPermission, TaskStatus

type TaskAdvancedReferenceState = Literal[
    "not_configured",
    "complete",
    "missing",
    "restricted",
]

_REFERENCE_STATES: frozenset[str] = frozenset({"complete", "missing", "restricted"})


def _required_text(value: str, *, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label}不能为空。")
    return normalized


def _aware(value: datetime, *, label: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label}必须包含时区。")
    return value


@dataclass(frozen=True, slots=True)
class TaskAdvancedDetailQuery:
    actor_ref: str
    task_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "actor_ref", _required_text(self.actor_ref, label="actor_ref"))
        object.__setattr__(self, "task_id", _required_text(self.task_id, label="task_id"))


@dataclass(frozen=True, slots=True)
class TaskAdvancedReferenceAccess:
    """内部关联解析结果；未登记的 AutomationPlan 默认视为缺失。"""

    automation_plan_states: Mapping[str, TaskAdvancedReferenceState]

    def __post_init__(self) -> None:
        normalized: dict[str, TaskAdvancedReferenceState] = {}
        for raw_key, state in self.automation_plan_states.items():
            key = _required_text(raw_key, label="automation_plan_ref")
            if state not in _REFERENCE_STATES:
                raise ValueError(f"AutomationPlan 包含未知证据状态：{state}。")
            normalized[key] = state
        object.__setattr__(
            self,
            "automation_plan_states",
            MappingProxyType(normalized),
        )

    @classmethod
    def fail_closed(cls) -> TaskAdvancedReferenceAccess:
        return cls(automation_plan_states={})

    def automation_plan_state(self, reference: str) -> TaskAdvancedReferenceState:
        return self.automation_plan_states.get(reference, "missing")


@dataclass(frozen=True, slots=True)
class TaskAdvancedRunner:
    runner_type: RunnerType
    name: str
    version: str


@dataclass(frozen=True, slots=True)
class TaskAdvancedQueue:
    name: str
    priority: int
    scheduled_at: datetime

    def __post_init__(self) -> None:
        _aware(self.scheduled_at, label="queue scheduled_at")


@dataclass(frozen=True, slots=True)
class TaskAdvancedAttemptFailure:
    category: str
    code: str
    retryable: bool
    occurred_at: datetime

    def __post_init__(self) -> None:
        _aware(self.occurred_at, label="attempt failure occurred_at")


@dataclass(frozen=True, slots=True)
class TaskAdvancedAttempt:
    number: int
    status: ProgramAttemptStatus
    queue: TaskAdvancedQueue
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lease_recorded: bool
    failure: TaskAdvancedAttemptFailure | None

    def __post_init__(self) -> None:
        for field_name in ("queued_at", "started_at", "finished_at"):
            value = getattr(self, field_name)
            if value is not None:
                _aware(value, label=f"attempt {field_name}")


@dataclass(frozen=True, slots=True)
class TaskAdvancedCheckpoint:
    sequence: int
    content_hash: str
    previous_hash: str | None
    committed_at: datetime

    def __post_init__(self) -> None:
        _aware(self.committed_at, label="checkpoint committed_at")


@dataclass(frozen=True, slots=True)
class TaskAdvancedAutomationPlan:
    reference: str | None
    state: TaskAdvancedReferenceState
    summary: str

    def __post_init__(self) -> None:
        if self.state in {"not_configured", "restricted"} and self.reference is not None:
            raise ValueError("未配置或受限 AutomationPlan 不得暴露引用。")
        if self.state in {"complete", "missing"} and self.reference is None:
            raise ValueError("可见或缺失 AutomationPlan 必须保留稳定引用。")


@dataclass(frozen=True, slots=True)
class TaskAdvancedProgramRun:
    run_id: str
    program_run_status: ProgramRunStatus
    runner: TaskAdvancedRunner
    domain_run_ref: str | None
    automation_plan: TaskAdvancedAutomationPlan
    queue: TaskAdvancedQueue
    attempts: tuple[TaskAdvancedAttempt, ...]
    configuration_hash: str
    environment_hash: str
    fingerprint: str
    idempotency_namespace: str
    idempotency_key: str
    correlation_id: str
    retry_of_run_id: str | None
    checkpoint: TaskAdvancedCheckpoint | None
    input_snapshot_count: int
    required_artifact_kinds: tuple[str, ...]
    lock_version: int
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _aware(self.created_at, label="run created_at")
        _aware(self.updated_at, label="run updated_at")
        if tuple(item.number for item in self.attempts) != tuple(
            range(1, len(self.attempts) + 1)
        ):
            raise ValueError("高级详情 attempt 必须按 number 连续升序排列。")


@dataclass(frozen=True, slots=True)
class TaskAdvancedDetail:
    task_id: str
    task_status: TaskStatus
    program_runs: tuple[TaskAdvancedProgramRun, ...]
    generated_from_updated_at: datetime

    def __post_init__(self) -> None:
        _aware(self.generated_from_updated_at, label="generated_from_updated_at")


def _queue(queue: QueueSpec) -> TaskAdvancedQueue:
    return TaskAdvancedQueue(
        name=queue.name,
        priority=queue.priority,
        scheduled_at=queue.scheduled_at,
    )


def _attempt(item: ProgramAttempt) -> TaskAdvancedAttempt:
    failure = (
        TaskAdvancedAttemptFailure(
            category=item.failure.category.value,
            code=item.failure.code,
            retryable=item.failure.retryable,
            occurred_at=item.failure.occurred_at,
        )
        if item.failure is not None
        else None
    )
    return TaskAdvancedAttempt(
        number=item.number,
        status=item.status,
        queue=_queue(item.queue),
        queued_at=item.queued_at,
        started_at=item.started_at,
        finished_at=item.finished_at,
        lease_recorded=item.lease is not None,
        failure=failure,
    )


def _automation_plan(
    run: ProgramRun,
    *,
    access: TaskAdvancedReferenceAccess,
) -> TaskAdvancedAutomationPlan:
    if run.automation_plan_ref is None:
        return TaskAdvancedAutomationPlan(
            reference=None,
            state="not_configured",
            summary="本次运行未关联 AutomationPlan。",
        )
    state = access.automation_plan_state(run.automation_plan_ref)
    if state == "restricted":
        return TaskAdvancedAutomationPlan(
            reference=None,
            state=state,
            summary="关联 AutomationPlan 存在，但当前 actor 无权读取。",
        )
    return TaskAdvancedAutomationPlan(
        reference=run.automation_plan_ref,
        state=state,
        summary=(
            "AutomationPlan 引用已解析且可读。"
            if state == "complete"
            else "AutomationPlan 引用无法解析。"
        ),
    )


def _checkpoint(run: ProgramRun) -> TaskAdvancedCheckpoint | None:
    if run.checkpoint is None:
        return None
    return TaskAdvancedCheckpoint(
        sequence=run.checkpoint.sequence,
        content_hash=run.checkpoint.content_hash,
        previous_hash=run.checkpoint.previous_hash,
        committed_at=run.checkpoint.committed_at,
    )


def _program_run(
    run: ProgramRun,
    *,
    access: TaskAdvancedReferenceAccess,
) -> TaskAdvancedProgramRun:
    return TaskAdvancedProgramRun(
        run_id=run.run_id,
        program_run_status=run.status,
        runner=TaskAdvancedRunner(
            runner_type=run.runner.runner_type,
            name=run.runner.name,
            version=run.runner.version,
        ),
        domain_run_ref=run.domain_run_ref,
        automation_plan=_automation_plan(run, access=access),
        queue=_queue(run.queue),
        attempts=tuple(_attempt(item) for item in run.attempts),
        configuration_hash=run.configuration_hash,
        environment_hash=run.environment_hash,
        fingerprint=run.fingerprint,
        idempotency_namespace=run.idempotency_namespace,
        idempotency_key=run.idempotency_key,
        correlation_id=run.correlation_id,
        retry_of_run_id=run.retry_of_run_id,
        checkpoint=_checkpoint(run),
        input_snapshot_count=len(run.input_snapshots),
        required_artifact_kinds=tuple(sorted(run.required_artifact_kinds)),
        lock_version=run.lock_version,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def build_task_advanced_detail(
    *,
    task: Task | None,
    program_runs: Iterable[ProgramRun],
    query: TaskAdvancedDetailQuery,
    reference_access: TaskAdvancedReferenceAccess | None = None,
) -> TaskAdvancedDetail:
    """构建独立高级详情；普通 VIEW 或 run owner 均不能替代高级权限。"""

    if (
        task is None
        or task.task_id != query.task_id
        or not task.access_policy.allows(query.actor_ref, TaskPermission.VIEW)
        or not task.access_policy.allows(query.actor_ref, TaskPermission.VIEW_ADVANCED)
    ):
        raise TaskDetailNotFoundError("任务不存在或高级详情不可见。")

    runs = tuple(program_runs)
    run_ids = [item.run_id for item in runs]
    if len(run_ids) != len(set(run_ids)):
        raise TaskDetailIntegrityError("ProgramRun ID 重复，无法生成可信高级详情。")
    related_runs = sorted(
        (item for item in runs if item.task_id == task.task_id),
        key=lambda item: (-item.updated_at.timestamp(), item.run_id),
    )
    access = reference_access or TaskAdvancedReferenceAccess.fail_closed()
    return TaskAdvancedDetail(
        task_id=task.task_id,
        task_status=task.status,
        program_runs=tuple(_program_run(item, access=access) for item in related_runs),
        generated_from_updated_at=max(
            (task.updated_at, *(item.updated_at for item in related_runs))
        ),
    )


__all__ = (
    "TaskAdvancedAttempt",
    "TaskAdvancedAttemptFailure",
    "TaskAdvancedAutomationPlan",
    "TaskAdvancedCheckpoint",
    "TaskAdvancedDetail",
    "TaskAdvancedDetailQuery",
    "TaskAdvancedProgramRun",
    "TaskAdvancedQueue",
    "TaskAdvancedReferenceAccess",
    "TaskAdvancedReferenceState",
    "TaskAdvancedRunner",
    "build_task_advanced_detail",
)
