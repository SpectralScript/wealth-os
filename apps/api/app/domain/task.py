"""面向用户工作事项的 Task 纯领域契约。

Task 只描述用户需要理解和推进的事项。业务结论由所引用的业务对象持有，
程序执行状态与证据由 ProgramRun 持有，二者均不得写入本聚合。
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType


class TaskTransitionError(ValueError):
    """请求了 Task 状态机未声明的转换或修改。"""


class TaskStatus(StrEnum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    WAITING_HUMAN = "WAITING_HUMAN"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TaskPriority(StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class TaskTriggerType(StrEnum):
    MANUAL = "MANUAL"
    BUSINESS_EVENT = "BUSINESS_EVENT"
    SCHEDULE = "SCHEDULE"
    PROGRAM_RUN = "PROGRAM_RUN"


class WaitingReasonKind(StrEnum):
    HUMAN_INPUT = "HUMAN_INPUT"
    EXTERNAL_HANDOFF = "EXTERNAL_HANDOFF"
    DATA_DEPENDENCY = "DATA_DEPENDENCY"
    BUSINESS_DEPENDENCY = "BUSINESS_DEPENDENCY"
    PROGRAM_FAILURE = "PROGRAM_FAILURE"
    PERMISSION = "PERMISSION"


class TaskActionKind(StrEnum):
    NAVIGATE = "NAVIGATE"
    COMMAND = "COMMAND"
    CONFIRMATION_REQUEST = "CONFIRMATION_REQUEST"
    EXTERNAL_HANDOFF = "EXTERNAL_HANDOFF"


class TaskPermission(StrEnum):
    VIEW = "VIEW"
    VIEW_ADVANCED = "VIEW_ADVANCED"
    EDIT = "EDIT"
    TRANSITION = "TRANSITION"
    CANCEL = "CANCEL"


class TaskRelationType(StrEnum):
    CHILD_OF = "CHILD_OF"
    BLOCKED_BY = "BLOCKED_BY"
    RELATED_TO = "RELATED_TO"
    FOLLOWS = "FOLLOWS"


class TaskTimelineEventType(StrEnum):
    CREATED = "CREATED"
    STATUS_CHANGED = "STATUS_CHANGED"
    PLAN_REVISED = "PLAN_REVISED"


def _frozen_transition_table(
    table: dict[TaskStatus, set[TaskStatus]],
) -> Mapping[TaskStatus, frozenset[TaskStatus]]:
    return MappingProxyType({status: frozenset(targets) for status, targets in table.items()})


TASK_TRANSITIONS: Mapping[TaskStatus, frozenset[TaskStatus]] = _frozen_transition_table(
    {
        TaskStatus.OPEN: {
            TaskStatus.IN_REVIEW,
            TaskStatus.WAITING_HUMAN,
            TaskStatus.BLOCKED,
            TaskStatus.COMPLETED,
            TaskStatus.CANCELLED,
        },
        TaskStatus.IN_REVIEW: {
            TaskStatus.OPEN,
            TaskStatus.WAITING_HUMAN,
            TaskStatus.BLOCKED,
            TaskStatus.COMPLETED,
            TaskStatus.CANCELLED,
        },
        TaskStatus.WAITING_HUMAN: {TaskStatus.OPEN, TaskStatus.CANCELLED},
        TaskStatus.BLOCKED: {TaskStatus.OPEN, TaskStatus.CANCELLED},
        TaskStatus.COMPLETED: set(),
        TaskStatus.CANCELLED: set(),
    }
)

TERMINAL_TASK_STATUSES = frozenset({TaskStatus.COMPLETED, TaskStatus.CANCELLED})
WAITING_TASK_STATUSES = frozenset({TaskStatus.WAITING_HUMAN, TaskStatus.BLOCKED})


def _require_text(value: str, *, label: str, maximum: int = 500) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label}不能为空。")
    if len(normalized) > maximum:
        raise ValueError(f"{label}不能超过 {maximum} 个字符。")
    return normalized


def _require_aware(value: datetime, *, label: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label}必须包含时区。")
    return value


@dataclass(frozen=True, slots=True)
class TaskTrigger:
    kind: TaskTriggerType
    source_ref: str
    reason: str
    occurred_at: datetime
    correlation_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, TaskTriggerType):
            raise TypeError("trigger kind 必须是 TaskTriggerType。")
        object.__setattr__(
            self,
            "source_ref",
            _require_text(self.source_ref, label="trigger source_ref", maximum=200),
        )
        object.__setattr__(self, "reason", _require_text(self.reason, label="trigger reason"))
        _require_aware(self.occurred_at, label="trigger occurred_at")
        object.__setattr__(
            self,
            "correlation_id",
            _require_text(self.correlation_id, label="trigger correlation_id", maximum=200),
        )


@dataclass(frozen=True, slots=True)
class BusinessObjectRef:
    """业务对象稳定引用；刻意不复制业务状态或结论。"""

    owner: str
    object_type: str
    object_id: str
    href: str
    version: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "owner",
            _require_text(self.owner, label="business owner", maximum=80),
        )
        object.__setattr__(
            self,
            "object_type",
            _require_text(self.object_type, label="business object_type", maximum=100),
        )
        object.__setattr__(
            self,
            "object_id",
            _require_text(self.object_id, label="business object_id", maximum=200),
        )
        if self.version is not None:
            object.__setattr__(
                self,
                "version",
                _require_text(self.version, label="business version", maximum=100),
            )
        href = _require_text(self.href, label="business href", maximum=500)
        if not href.startswith("/") or href.startswith("//"):
            raise ValueError("business href 必须是站内绝对路径。")
        object.__setattr__(self, "href", href)


@dataclass(frozen=True, slots=True)
class TaskAccessPolicy:
    """Task 聚合上的显式 actor 权限；owner 始终拥有全部权限。"""

    owner_ref: str
    grants: Mapping[str, Collection[TaskPermission]]

    def __post_init__(self) -> None:
        owner_ref = _require_text(self.owner_ref, label="owner_ref", maximum=200)
        normalized: dict[str, frozenset[TaskPermission]] = {}
        for actor_ref, permissions in self.grants.items():
            actor = _require_text(actor_ref, label="grant actor_ref", maximum=200)
            frozen_permissions = frozenset(permissions)
            if not frozen_permissions:
                raise ValueError("actor grant 至少需要一项权限。")
            if any(not isinstance(item, TaskPermission) for item in frozen_permissions):
                raise TypeError("actor grant 只能包含 TaskPermission。")
            normalized[actor] = frozen_permissions
        object.__setattr__(self, "owner_ref", owner_ref)
        object.__setattr__(self, "grants", MappingProxyType(normalized))

    def allows(self, actor_ref: str, permission: TaskPermission) -> bool:
        actor = _require_text(actor_ref, label="actor_ref", maximum=200)
        if actor == self.owner_ref:
            return True
        return permission in self.grants.get(actor, frozenset())


@dataclass(frozen=True, slots=True)
class TaskAction:
    key: str
    label: str
    kind: TaskActionKind
    target: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "key", _require_text(self.key, label="action key", maximum=100))
        object.__setattr__(
            self,
            "label",
            _require_text(self.label, label="action label", maximum=120),
        )
        if not isinstance(self.kind, TaskActionKind):
            raise TypeError("action kind 必须是 TaskActionKind。")
        object.__setattr__(
            self, "target", _require_text(self.target, label="action target", maximum=500)
        )


@dataclass(frozen=True, slots=True)
class WaitingReason:
    kind: WaitingReasonKind
    code: str
    summary: str
    owner_ref: str
    since: datetime
    expected_resume_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, WaitingReasonKind):
            raise TypeError("waiting reason kind 必须是 WaitingReasonKind。")
        object.__setattr__(
            self,
            "code",
            _require_text(self.code, label="waiting code", maximum=100),
        )
        object.__setattr__(self, "summary", _require_text(self.summary, label="waiting summary"))
        object.__setattr__(
            self, "owner_ref", _require_text(self.owner_ref, label="waiting owner_ref", maximum=200)
        )
        _require_aware(self.since, label="waiting since")
        if self.expected_resume_at is not None:
            _require_aware(self.expected_resume_at, label="expected_resume_at")
            if self.expected_resume_at < self.since:
                raise ValueError("预计恢复时间不能早于等待开始时间。")


@dataclass(frozen=True, slots=True)
class TaskRelation:
    related_task_id: str
    relation_type: TaskRelationType

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "related_task_id",
            _require_text(self.related_task_id, label="related_task_id", maximum=200),
        )
        if not isinstance(self.relation_type, TaskRelationType):
            raise TypeError("relation_type 必须是 TaskRelationType。")


@dataclass(frozen=True, slots=True)
class TaskTimelineEvent:
    event_id: str
    event_type: TaskTimelineEventType
    actor_ref: str
    message: str
    occurred_at: datetime
    from_status: TaskStatus | None
    to_status: TaskStatus

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "event_id", _require_text(self.event_id, label="timeline event_id", maximum=200)
        )
        if not isinstance(self.event_type, TaskTimelineEventType):
            raise TypeError("event_type 必须是 TaskTimelineEventType。")
        object.__setattr__(
            self,
            "actor_ref",
            _require_text(self.actor_ref, label="timeline actor_ref", maximum=200),
        )
        object.__setattr__(self, "message", _require_text(self.message, label="timeline message"))
        _require_aware(self.occurred_at, label="timeline occurred_at")
        if self.from_status is not None and not isinstance(self.from_status, TaskStatus):
            raise TypeError("from_status 必须是 TaskStatus 或 None。")
        if not isinstance(self.to_status, TaskStatus):
            raise TypeError("to_status 必须是 TaskStatus。")
        if self.event_type is TaskTimelineEventType.CREATED:
            if self.from_status is not None or self.to_status is not TaskStatus.OPEN:
                raise ValueError("Task 创建事件必须从空状态进入 OPEN。")
        elif self.from_status is None:
            raise ValueError("非创建事件必须记录 from_status。")
        elif self.event_type is TaskTimelineEventType.STATUS_CHANGED:
            if self.to_status not in TASK_TRANSITIONS[self.from_status]:
                raise ValueError("Task 状态事件不符合转换表。")
        elif self.from_status is not self.to_status:
            raise ValueError("Task 计划修改事件不能改变状态。")


def _validate_state_context(
    *,
    status: TaskStatus,
    next_action: TaskAction | None,
    waiting_reason: WaitingReason | None,
    recovery_actions: tuple[TaskAction, ...],
) -> None:
    if status in TERMINAL_TASK_STATUSES:
        if next_action is not None or waiting_reason is not None or recovery_actions:
            raise ValueError("终态 Task 不能保留下一动作、等待原因或恢复动作。")
        return
    if next_action is None:
        raise ValueError("非终态 Task 必须声明唯一下一动作。")
    keys = [action.key for action in recovery_actions]
    if len(keys) != len(set(keys)):
        raise ValueError("恢复动作 key 不能重复。")
    if status in WAITING_TASK_STATUSES:
        if waiting_reason is None:
            raise ValueError("等待或阻塞 Task 必须声明等待原因。")
        if not recovery_actions:
            raise ValueError("等待或阻塞 Task 必须声明恢复动作。")
        if next_action.key not in keys:
            raise ValueError("唯一下一动作必须来自恢复动作。")
        if status is TaskStatus.WAITING_HUMAN and waiting_reason.kind not in {
            WaitingReasonKind.HUMAN_INPUT,
            WaitingReasonKind.EXTERNAL_HANDOFF,
        }:
            raise ValueError("WAITING_HUMAN 只能使用人工输入或外部交接等待原因。")
        if status is TaskStatus.BLOCKED and waiting_reason.kind in {
            WaitingReasonKind.HUMAN_INPUT,
            WaitingReasonKind.EXTERNAL_HANDOFF,
        }:
            raise ValueError("BLOCKED 必须使用非人工阻断原因。")
        return
    if waiting_reason is not None or recovery_actions:
        raise ValueError("OPEN 或 IN_REVIEW 不能保留等待原因或恢复动作。")


@dataclass(frozen=True, slots=True)
class Task:
    task_id: str
    title: str
    description: str
    trigger: TaskTrigger
    business_object: BusinessObjectRef
    owner_ref: str
    access_policy: TaskAccessPolicy
    priority: TaskPriority
    status: TaskStatus
    next_action: TaskAction | None
    waiting_reason: WaitingReason | None
    recovery_actions: tuple[TaskAction, ...]
    relations: tuple[TaskRelation, ...]
    timeline: tuple[TaskTimelineEvent, ...]
    due_at: datetime | None
    remind_at: datetime | None
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "task_id",
            _require_text(self.task_id, label="task_id", maximum=200),
        )
        object.__setattr__(self, "title", _require_text(self.title, label="title", maximum=160))
        object.__setattr__(
            self, "description", _require_text(self.description, label="description", maximum=2000)
        )
        object.__setattr__(
            self, "owner_ref", _require_text(self.owner_ref, label="owner_ref", maximum=200)
        )
        if self.access_policy.owner_ref != self.owner_ref:
            raise ValueError("access_policy owner 必须与 Task owner 一致。")
        if not isinstance(self.priority, TaskPriority):
            raise TypeError("priority 必须是 TaskPriority。")
        if not isinstance(self.status, TaskStatus):
            raise TypeError("status 必须是 TaskStatus。")
        object.__setattr__(self, "recovery_actions", tuple(self.recovery_actions))
        object.__setattr__(self, "relations", tuple(self.relations))
        object.__setattr__(self, "timeline", tuple(self.timeline))
        _require_aware(self.created_at, label="created_at")
        _require_aware(self.updated_at, label="updated_at")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at 不能早于 created_at。")
        if self.trigger.occurred_at > self.created_at:
            raise ValueError("trigger occurred_at 不能晚于 created_at。")
        if self.due_at is not None:
            _require_aware(self.due_at, label="due_at")
            if self.due_at < self.created_at:
                raise ValueError("截止时间不能早于 Task 创建时间。")
        if self.remind_at is not None:
            _require_aware(self.remind_at, label="remind_at")
            if self.remind_at < self.created_at:
                raise ValueError("提醒时间不能早于 Task 创建时间。")
            if self.due_at is None or self.remind_at > self.due_at:
                raise ValueError("提醒时间不能晚于截止时间。")
        if not self.timeline:
            raise ValueError("Task 必须至少包含创建时间线事件。")
        if self.timeline[0].event_type is not TaskTimelineEventType.CREATED:
            raise ValueError("Task 时间线必须以创建事件开始。")
        if self.timeline[0].occurred_at != self.created_at:
            raise ValueError("created_at 必须等于 Task 创建事件时间。")
        if any(
            previous.occurred_at > current.occurred_at
            for previous, current in zip(self.timeline, self.timeline[1:], strict=False)
        ):
            raise ValueError("Task 时间线必须按时间升序排列。")
        if any(
            current.from_status is not previous.to_status
            for previous, current in zip(self.timeline, self.timeline[1:], strict=False)
        ):
            raise ValueError("Task 时间线状态必须前后连续。")
        event_ids = [event.event_id for event in self.timeline]
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("Task 时间线 event_id 不能重复。")
        if self.timeline[-1].to_status is not self.status:
            raise ValueError("Task 当前状态必须与最后一条时间线事件一致。")
        if self.timeline[-1].occurred_at != self.updated_at:
            raise ValueError("updated_at 必须等于最后一条时间线事件时间。")
        relation_keys = {
            (relation.related_task_id, relation.relation_type) for relation in self.relations
        }
        if len(relation_keys) != len(self.relations):
            raise ValueError("Task 关系不能重复。")
        if any(relation.related_task_id == self.task_id for relation in self.relations):
            raise ValueError("Task 不能关联自身。")
        if self.waiting_reason is not None:
            if not self.created_at <= self.waiting_reason.since <= self.updated_at:
                raise ValueError("等待开始时间必须位于 Task 生命周期内。")
        _validate_state_context(
            status=self.status,
            next_action=self.next_action,
            waiting_reason=self.waiting_reason,
            recovery_actions=self.recovery_actions,
        )

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL_TASK_STATUSES

    def _require_permission(self, actor_ref: str, permission: TaskPermission) -> None:
        if not self.access_policy.allows(actor_ref, permission):
            raise PermissionError(f"actor {actor_ref} 缺少 Task {permission.value} 权限。")

    def transition(
        self,
        target: TaskStatus,
        *,
        actor_ref: str,
        event_id: str,
        occurred_at: datetime,
        message: str,
        next_action: TaskAction | None = None,
        waiting_reason: WaitingReason | None = None,
        recovery_actions: tuple[TaskAction, ...] = (),
    ) -> Task:
        if not isinstance(target, TaskStatus):
            raise TypeError("target 必须是 TaskStatus。")
        if target not in TASK_TRANSITIONS[self.status]:
            raise TaskTransitionError(
                f"Task 不允许从 {self.status.value} 转移到 {target.value}。"
            )
        permission = (
            TaskPermission.CANCEL if target is TaskStatus.CANCELLED else TaskPermission.TRANSITION
        )
        self._require_permission(actor_ref, permission)
        _require_aware(occurred_at, label="occurred_at")
        if occurred_at < self.updated_at:
            raise ValueError("状态事件时间不能早于 Task 更新时间。")
        if target in TERMINAL_TASK_STATUSES:
            if next_action is not None or waiting_reason is not None or recovery_actions:
                raise ValueError("终态转换不能提交下一动作、等待原因或恢复动作。")
            target_next_action = None
            target_waiting_reason = None
            target_recovery_actions: tuple[TaskAction, ...] = ()
        else:
            if target not in WAITING_TASK_STATUSES and (
                waiting_reason is not None or recovery_actions
            ):
                raise ValueError("非等待转换不能提交等待原因或恢复动作。")
            target_next_action = next_action
            target_waiting_reason = waiting_reason if target in WAITING_TASK_STATUSES else None
            target_recovery_actions = (
                tuple(recovery_actions) if target in WAITING_TASK_STATUSES else ()
            )
        _validate_state_context(
            status=target,
            next_action=target_next_action,
            waiting_reason=target_waiting_reason,
            recovery_actions=target_recovery_actions,
        )
        event = TaskTimelineEvent(
            event_id=event_id,
            event_type=TaskTimelineEventType.STATUS_CHANGED,
            actor_ref=actor_ref,
            message=message,
            occurred_at=occurred_at,
            from_status=self.status,
            to_status=target,
        )
        return replace(
            self,
            status=target,
            next_action=target_next_action,
            waiting_reason=target_waiting_reason,
            recovery_actions=target_recovery_actions,
            timeline=(*self.timeline, event),
            updated_at=occurred_at,
        )

    def revise_plan(
        self,
        *,
        actor_ref: str,
        event_id: str,
        occurred_at: datetime,
        message: str,
        next_action: TaskAction,
        due_at: datetime | None,
        remind_at: datetime | None,
    ) -> Task:
        if self.terminal:
            raise TaskTransitionError("终态 Task 不允许修改计划。")
        self._require_permission(actor_ref, TaskPermission.EDIT)
        if self.status in WAITING_TASK_STATUSES:
            raise TaskTransitionError("等待或阻塞 Task 必须先通过恢复动作回到 OPEN。")
        _require_aware(occurred_at, label="occurred_at")
        if occurred_at < self.updated_at:
            raise ValueError("计划事件时间不能早于 Task 更新时间。")
        event = TaskTimelineEvent(
            event_id=event_id,
            event_type=TaskTimelineEventType.PLAN_REVISED,
            actor_ref=actor_ref,
            message=message,
            occurred_at=occurred_at,
            from_status=self.status,
            to_status=self.status,
        )
        return replace(
            self,
            next_action=next_action,
            due_at=due_at,
            remind_at=remind_at,
            timeline=(*self.timeline, event),
            updated_at=occurred_at,
        )


__all__ = (
    "TASK_TRANSITIONS",
    "TERMINAL_TASK_STATUSES",
    "WAITING_TASK_STATUSES",
    "BusinessObjectRef",
    "Task",
    "TaskAccessPolicy",
    "TaskAction",
    "TaskActionKind",
    "TaskPermission",
    "TaskPriority",
    "TaskRelation",
    "TaskRelationType",
    "TaskStatus",
    "TaskTimelineEvent",
    "TaskTimelineEventType",
    "TaskTransitionError",
    "TaskTrigger",
    "TaskTriggerType",
    "WaitingReason",
    "WaitingReasonKind",
)
