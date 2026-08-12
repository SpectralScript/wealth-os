"""Task 领域契约的无持久化 API schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.domain.task import (
    Task,
    TaskAction,
    TaskActionKind,
    TaskPermission,
    TaskPriority,
    TaskRelationType,
    TaskStatus,
    TaskTimelineEventType,
    TaskTriggerType,
    WaitingReason,
    WaitingReasonKind,
)


class TaskContractModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class TaskTriggerRead(TaskContractModel):
    kind: TaskTriggerType
    source_ref: str
    reason: str
    occurred_at: datetime
    correlation_id: str


class BusinessObjectRefRead(TaskContractModel):
    owner: str
    object_type: str
    object_id: str
    href: str
    version: str | None = None


class TaskAccessPolicyRead(TaskContractModel):
    owner_ref: str
    grants: dict[str, frozenset[TaskPermission]]


class TaskActionRead(TaskContractModel):
    key: str
    label: str
    kind: TaskActionKind
    target: str

    def to_domain(self) -> TaskAction:
        return TaskAction(**self.model_dump())


class WaitingReasonRead(TaskContractModel):
    kind: WaitingReasonKind
    code: str
    summary: str
    owner_ref: str
    since: datetime
    expected_resume_at: datetime | None = None

    def to_domain(self) -> WaitingReason:
        return WaitingReason(**self.model_dump())


class TaskRelationRead(TaskContractModel):
    related_task_id: str
    relation_type: TaskRelationType


class TaskTimelineEventRead(TaskContractModel):
    event_id: str
    event_type: TaskTimelineEventType
    actor_ref: str
    message: str
    occurred_at: datetime
    from_status: TaskStatus | None
    to_status: TaskStatus


class TaskRead(TaskContractModel):
    task_id: str
    title: str
    description: str
    trigger: TaskTriggerRead
    business_object: BusinessObjectRefRead
    owner_ref: str
    access_policy: TaskAccessPolicyRead
    priority: TaskPriority
    status: TaskStatus
    next_action: TaskActionRead | None
    waiting_reason: WaitingReasonRead | None
    recovery_actions: tuple[TaskActionRead, ...]
    relations: tuple[TaskRelationRead, ...]
    timeline: tuple[TaskTimelineEventRead, ...]
    due_at: datetime | None
    remind_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskTransitionCommand(TaskContractModel):
    """状态命令 schema；身份认证后由应用层提交给领域对象。"""

    target_status: TaskStatus
    event_id: str
    actor_ref: str
    occurred_at: datetime
    message: str
    next_action: TaskActionRead | None = None
    waiting_reason: WaitingReasonRead | None = None
    recovery_actions: tuple[TaskActionRead, ...] = ()

    @model_validator(mode="after")
    def validate_state_context(self) -> TaskTransitionCommand:
        if self.target_status in {TaskStatus.WAITING_HUMAN, TaskStatus.BLOCKED}:
            if self.waiting_reason is None:
                raise ValueError("等待或阻塞状态必须提供等待原因。")
            if self.next_action is None or not self.recovery_actions:
                raise ValueError("等待或阻塞状态必须提供下一动作和恢复动作。")
        elif self.target_status not in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}:
            if self.next_action is None:
                raise ValueError("非终态状态必须提供唯一下一动作。")
            if self.waiting_reason is not None or self.recovery_actions:
                raise ValueError("非等待状态不能提供等待原因或恢复动作。")
        elif (
            self.next_action is not None or self.waiting_reason is not None or self.recovery_actions
        ):
            raise ValueError("终态状态不能提供下一动作、等待原因或恢复动作。")
        return self

    def apply_to(self, task: Task) -> Task:
        return task.transition(
            self.target_status,
            actor_ref=self.actor_ref,
            event_id=self.event_id,
            occurred_at=self.occurred_at,
            message=self.message,
            next_action=(self.next_action.to_domain() if self.next_action is not None else None),
            waiting_reason=(
                self.waiting_reason.to_domain() if self.waiting_reason is not None else None
            ),
            recovery_actions=tuple(action.to_domain() for action in self.recovery_actions),
        )


__all__ = (
    "BusinessObjectRefRead",
    "TaskAccessPolicyRead",
    "TaskActionRead",
    "TaskRead",
    "TaskRelationRead",
    "TaskTimelineEventRead",
    "TaskTransitionCommand",
    "TaskTriggerRead",
    "WaitingReasonRead",
)
