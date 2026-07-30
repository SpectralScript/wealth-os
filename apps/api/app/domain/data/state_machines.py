"""数据平台定义与运行事实的纯领域状态机。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType


class StateTransitionError(ValueError):
    """请求了状态机未声明的状态转移。"""


class DefinitionValidationMode(StrEnum):
    """定义进入 active 前采用结构验证还是受限测试。"""

    VALIDATE = "validate"
    TEST = "test"


class DefinitionStatus(StrEnum):
    DRAFT = "draft"
    VALIDATING = "validating"
    TESTING = "testing"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


class RunStatus(StrEnum):
    QUEUED = "queued"
    PLANNING = "planning"
    WAITING_QUOTA = "waiting_quota"
    RUNNING = "running"
    VALIDATING = "validating"
    PUBLISHING = "publishing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    QUALITY_BLOCKED = "quality_blocked"


class TaskStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    WAITING_RETRY = "waiting_retry"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


class ExecutionAttemptStatus(StrEnum):
    CLAIMED = "claimed"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    LEASE_EXPIRED = "lease_expired"


class AssetMaterializationStatus(StrEnum):
    PENDING = "pending"
    WRITING = "writing"
    VALIDATING = "validating"
    COMMITTED = "committed"
    QUARANTINED = "quarantined"
    FAILED = "failed"
    CANCELLED = "cancelled"


def _frozen_table[StatusT: StrEnum](
    table: dict[StatusT, set[StatusT]],
) -> Mapping[StatusT, frozenset[StatusT]]:
    return MappingProxyType({status: frozenset(targets) for status, targets in table.items()})


def _transition[StatusT: StrEnum](
    current: StatusT,
    target: StatusT,
    table: Mapping[StatusT, frozenset[StatusT]],
    *,
    label: str,
) -> None:
    if not isinstance(target, type(current)):
        raise TypeError(f"{label} target 必须与当前状态属于同一枚举。")
    if target not in table[current]:
        raise StateTransitionError(f"{label} 不允许从 {current.value} 转移到 {target.value}。")


def definition_transition_table(
    mode: DefinitionValidationMode,
) -> Mapping[DefinitionStatus, frozenset[DefinitionStatus]]:
    if not isinstance(mode, DefinitionValidationMode):
        raise TypeError("definition mode 必须是 DefinitionValidationMode。")
    preflight = (
        DefinitionStatus.VALIDATING
        if mode is DefinitionValidationMode.VALIDATE
        else DefinitionStatus.TESTING
    )
    return _frozen_table(
        {
            DefinitionStatus.DRAFT: {preflight},
            DefinitionStatus.VALIDATING: (
                {DefinitionStatus.DRAFT, DefinitionStatus.ACTIVE}
                if preflight is DefinitionStatus.VALIDATING
                else set()
            ),
            DefinitionStatus.TESTING: (
                {DefinitionStatus.DRAFT, DefinitionStatus.ACTIVE}
                if preflight is DefinitionStatus.TESTING
                else set()
            ),
            DefinitionStatus.ACTIVE: {DefinitionStatus.DEPRECATED},
            DefinitionStatus.DEPRECATED: {DefinitionStatus.RETIRED},
            DefinitionStatus.RETIRED: set(),
        }
    )


RUN_TRANSITIONS: Mapping[RunStatus, frozenset[RunStatus]] = _frozen_table(
    {
        RunStatus.QUEUED: {
            RunStatus.PLANNING,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        },
        RunStatus.PLANNING: {
            RunStatus.WAITING_QUOTA,
            RunStatus.RUNNING,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        },
        RunStatus.WAITING_QUOTA: {
            RunStatus.RUNNING,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        },
        RunStatus.RUNNING: {
            RunStatus.VALIDATING,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        },
        RunStatus.VALIDATING: {
            RunStatus.PUBLISHING,
            RunStatus.QUALITY_BLOCKED,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        },
        RunStatus.PUBLISHING: {
            RunStatus.SUCCEEDED,
            RunStatus.FAILED,
            RunStatus.CANCELLED,
        },
        RunStatus.SUCCEEDED: set(),
        RunStatus.FAILED: set(),
        RunStatus.CANCELLED: set(),
        RunStatus.QUALITY_BLOCKED: set(),
    }
)

TASK_TRANSITIONS: Mapping[TaskStatus, frozenset[TaskStatus]] = _frozen_table(
    {
        TaskStatus.PENDING: {
            TaskStatus.READY,
            TaskStatus.CANCELLED,
            TaskStatus.SKIPPED,
        },
        TaskStatus.READY: {
            TaskStatus.RUNNING,
            TaskStatus.CANCELLED,
            TaskStatus.SKIPPED,
        },
        TaskStatus.RUNNING: {
            TaskStatus.WAITING_RETRY,
            TaskStatus.SUCCEEDED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        },
        TaskStatus.WAITING_RETRY: {
            TaskStatus.READY,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        },
        TaskStatus.SUCCEEDED: set(),
        TaskStatus.FAILED: set(),
        TaskStatus.CANCELLED: set(),
        TaskStatus.SKIPPED: set(),
    }
)

EXECUTION_ATTEMPT_TRANSITIONS: Mapping[
    ExecutionAttemptStatus,
    frozenset[ExecutionAttemptStatus],
] = _frozen_table(
    {
        ExecutionAttemptStatus.CLAIMED: {
            ExecutionAttemptStatus.RUNNING,
            ExecutionAttemptStatus.CANCELLED,
            ExecutionAttemptStatus.LEASE_EXPIRED,
        },
        ExecutionAttemptStatus.RUNNING: {
            ExecutionAttemptStatus.SUCCEEDED,
            ExecutionAttemptStatus.FAILED,
            ExecutionAttemptStatus.CANCELLED,
            ExecutionAttemptStatus.TIMED_OUT,
            ExecutionAttemptStatus.LEASE_EXPIRED,
        },
        ExecutionAttemptStatus.SUCCEEDED: set(),
        ExecutionAttemptStatus.FAILED: set(),
        ExecutionAttemptStatus.CANCELLED: set(),
        ExecutionAttemptStatus.TIMED_OUT: set(),
        ExecutionAttemptStatus.LEASE_EXPIRED: set(),
    }
)

ASSET_MATERIALIZATION_TRANSITIONS: Mapping[
    AssetMaterializationStatus,
    frozenset[AssetMaterializationStatus],
] = _frozen_table(
    {
        AssetMaterializationStatus.PENDING: {
            AssetMaterializationStatus.WRITING,
            AssetMaterializationStatus.FAILED,
            AssetMaterializationStatus.CANCELLED,
        },
        AssetMaterializationStatus.WRITING: {
            AssetMaterializationStatus.VALIDATING,
            AssetMaterializationStatus.FAILED,
            AssetMaterializationStatus.CANCELLED,
        },
        AssetMaterializationStatus.VALIDATING: {
            AssetMaterializationStatus.COMMITTED,
            AssetMaterializationStatus.QUARANTINED,
            AssetMaterializationStatus.FAILED,
            AssetMaterializationStatus.CANCELLED,
        },
        AssetMaterializationStatus.COMMITTED: set(),
        AssetMaterializationStatus.QUARANTINED: set(),
        AssetMaterializationStatus.FAILED: set(),
        AssetMaterializationStatus.CANCELLED: set(),
    }
)


@dataclass(frozen=True, slots=True)
class DefinitionLifecycle:
    mode: DefinitionValidationMode
    status: DefinitionStatus = DefinitionStatus.DRAFT

    def __post_init__(self) -> None:
        if not isinstance(self.mode, DefinitionValidationMode):
            raise TypeError("definition mode 必须是 DefinitionValidationMode。")
        if not isinstance(self.status, DefinitionStatus):
            raise TypeError("definition status 必须是 DefinitionStatus。")
        table = definition_transition_table(self.mode)
        wrong_preflight = (
            DefinitionStatus.TESTING
            if self.mode is DefinitionValidationMode.VALIDATE
            else DefinitionStatus.VALIDATING
        )
        if self.status is wrong_preflight:
            raise ValueError(f"{self.mode.value} 定义不能处于 {self.status.value}。")
        if set(table) != set(DefinitionStatus):
            raise AssertionError("definition transition table 未覆盖全部状态。")

    @property
    def terminal(self) -> bool:
        return self.status is DefinitionStatus.RETIRED

    @property
    def editable(self) -> bool:
        return self.status is DefinitionStatus.DRAFT

    def transition(self, target: DefinitionStatus) -> DefinitionLifecycle:
        _transition(
            self.status,
            target,
            definition_transition_table(self.mode),
            label="definition",
        )
        return DefinitionLifecycle(mode=self.mode, status=target)


@dataclass(frozen=True, slots=True)
class RunState:
    status: RunStatus = RunStatus.QUEUED
    degraded: bool = False
    degradation_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.status, RunStatus):
            raise TypeError("run status 必须是 RunStatus。")
        if not isinstance(self.degraded, bool):
            raise TypeError("run degraded 必须是 boolean。")
        reasons = tuple(dict.fromkeys(self.degradation_reasons))
        if any(
            not isinstance(reason, str)
            or not reason.strip()
            or reason != reason.strip()
            or len(reason) > 500
            for reason in reasons
        ):
            raise ValueError("degradation reason 必须是非空、无首尾空白且不超过 500 字符。")
        if self.degraded:
            if self.status is not RunStatus.SUCCEEDED or not reasons:
                raise ValueError("degraded 只能表示为 succeeded 且必须冻结原因。")
        elif reasons:
            raise ValueError("非 degraded Run 不能保存 degradation reasons。")
        object.__setattr__(self, "degradation_reasons", reasons)

    @property
    def terminal(self) -> bool:
        return not RUN_TRANSITIONS[self.status]

    @property
    def can_cancel(self) -> bool:
        return RunStatus.CANCELLED in RUN_TRANSITIONS[self.status]

    @property
    def can_rerun(self) -> bool:
        return self.status in {
            RunStatus.FAILED,
            RunStatus.CANCELLED,
            RunStatus.QUALITY_BLOCKED,
        }

    def transition(
        self,
        target: RunStatus,
        *,
        degraded: bool = False,
        degradation_reasons: tuple[str, ...] = (),
    ) -> RunState:
        _transition(self.status, target, RUN_TRANSITIONS, label="run")
        return RunState(
            status=target,
            degraded=degraded,
            degradation_reasons=degradation_reasons,
        )

    def create_rerun(self) -> RunState:
        if not self.can_rerun:
            raise StateTransitionError(f"{self.status.value} Run 不允许按失败重跑。")
        return RunState()


@dataclass(frozen=True, slots=True)
class TaskState:
    status: TaskStatus = TaskStatus.PENDING

    def __post_init__(self) -> None:
        if not isinstance(self.status, TaskStatus):
            raise TypeError("task status 必须是 TaskStatus。")

    @property
    def terminal(self) -> bool:
        return not TASK_TRANSITIONS[self.status]

    def transition(self, target: TaskStatus) -> TaskState:
        _transition(self.status, target, TASK_TRANSITIONS, label="task")
        return TaskState(status=target)


@dataclass(frozen=True, slots=True)
class ExecutionAttemptState:
    status: ExecutionAttemptStatus = ExecutionAttemptStatus.CLAIMED

    def __post_init__(self) -> None:
        if not isinstance(self.status, ExecutionAttemptStatus):
            raise TypeError("execution attempt status 必须是 ExecutionAttemptStatus。")

    @property
    def terminal(self) -> bool:
        return not EXECUTION_ATTEMPT_TRANSITIONS[self.status]

    def transition(self, target: ExecutionAttemptStatus) -> ExecutionAttemptState:
        _transition(
            self.status,
            target,
            EXECUTION_ATTEMPT_TRANSITIONS,
            label="execution attempt",
        )
        return ExecutionAttemptState(status=target)


@dataclass(frozen=True, slots=True)
class AssetMaterializationState:
    status: AssetMaterializationStatus = AssetMaterializationStatus.PENDING

    def __post_init__(self) -> None:
        if not isinstance(self.status, AssetMaterializationStatus):
            raise TypeError("asset materialization status 必须是 AssetMaterializationStatus。")

    @property
    def terminal(self) -> bool:
        return not ASSET_MATERIALIZATION_TRANSITIONS[self.status]

    def transition(
        self,
        target: AssetMaterializationStatus,
    ) -> AssetMaterializationState:
        _transition(
            self.status,
            target,
            ASSET_MATERIALIZATION_TRANSITIONS,
            label="asset materialization",
        )
        return AssetMaterializationState(status=target)
