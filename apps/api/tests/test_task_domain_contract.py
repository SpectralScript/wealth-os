from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.domain.task import (
    TASK_TRANSITIONS,
    BusinessObjectRef,
    Task,
    TaskAccessPolicy,
    TaskAction,
    TaskActionKind,
    TaskPermission,
    TaskPriority,
    TaskRelation,
    TaskRelationType,
    TaskStatus,
    TaskTimelineEvent,
    TaskTimelineEventType,
    TaskTransitionError,
    TaskTrigger,
    TaskTriggerType,
    WaitingReason,
    WaitingReasonKind,
)
from app.schemas.task import (
    TaskActionRead,
    TaskRead,
    TaskTransitionCommand,
    WaitingReasonRead,
)

NOW = datetime(2026, 8, 12, 9, tzinfo=UTC)
OWNER = "user:owner"
REVIEWER = "user:reviewer"


def _action(
    key: str = "review-decision",
    *,
    kind: TaskActionKind = TaskActionKind.NAVIGATE,
) -> TaskAction:
    return TaskAction(
        key=key,
        label="审阅投资决定",
        kind=kind,
        target="/decisions/investment-decision-001",
    )


def _created_event() -> TaskTimelineEvent:
    return TaskTimelineEvent(
        event_id="event-created-001",
        event_type=TaskTimelineEventType.CREATED,
        actor_ref=OWNER,
        message="投资决定已进入待处理队列。",
        occurred_at=NOW,
        from_status=None,
        to_status=TaskStatus.OPEN,
    )


def _task(**overrides: object) -> Task:
    values: dict[str, object] = {
        "task_id": "task-decision-approval-001",
        "title": "审阅投资决定",
        "description": "检查证据、风险和建议项后给出人工决定。",
        "trigger": TaskTrigger(
            kind=TaskTriggerType.BUSINESS_EVENT,
            source_ref="proposal:proposal-001",
            reason="投资建议已准备完毕。",
            occurred_at=NOW,
            correlation_id="correlation-decision-001",
        ),
        "business_object": BusinessObjectRef(
            owner="decisions",
            object_type="investment_decision",
            object_id="investment-decision-001",
            version="1",
            href="/decisions/investment-decision-001",
        ),
        "owner_ref": OWNER,
        "access_policy": TaskAccessPolicy(
            owner_ref=OWNER,
            grants={
                REVIEWER: frozenset(
                    {
                        TaskPermission.VIEW,
                        TaskPermission.EDIT,
                        TaskPermission.TRANSITION,
                    }
                )
            },
        ),
        "priority": TaskPriority.HIGH,
        "status": TaskStatus.OPEN,
        "next_action": _action(),
        "waiting_reason": None,
        "recovery_actions": (),
        "relations": (
            TaskRelation(
                related_task_id="task-parent-001",
                relation_type=TaskRelationType.CHILD_OF,
            ),
        ),
        "timeline": (_created_event(),),
        "due_at": NOW + timedelta(days=2),
        "remind_at": NOW + timedelta(days=1),
        "created_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return Task(**values)  # type: ignore[arg-type]


def test_task_contract_owns_user_work_but_not_business_or_program_results() -> None:
    task = _task()
    field_names = {field.name for field in fields(Task)}

    assert task.status is TaskStatus.OPEN
    assert task.business_object.owner == "decisions"
    assert task.business_object.href == "/decisions/investment-decision-001"
    assert "result" not in field_names
    assert "business_status" not in field_names
    assert "progress" not in field_names
    assert "program_status" not in field_names
    assert {status.value for status in TaskStatus}.isdisjoint(
        {"queued", "running", "succeeded", "failed", "timed_out"}
    )


def test_transition_table_covers_every_task_status_and_declares_terminal_states() -> None:
    assert set(TASK_TRANSITIONS) == set(TaskStatus)
    assert TASK_TRANSITIONS[TaskStatus.COMPLETED] == frozenset()
    assert TASK_TRANSITIONS[TaskStatus.CANCELLED] == frozenset()
    assert TASK_TRANSITIONS[TaskStatus.WAITING_HUMAN] == frozenset(
        {TaskStatus.OPEN, TaskStatus.CANCELLED}
    )
    assert TASK_TRANSITIONS[TaskStatus.BLOCKED] == frozenset(
        {TaskStatus.OPEN, TaskStatus.CANCELLED}
    )


def test_normal_transition_appends_timeline_and_preserves_business_reference() -> None:
    task = _task()

    reviewing = task.transition(
        TaskStatus.IN_REVIEW,
        actor_ref=REVIEWER,
        event_id="event-review-001",
        occurred_at=NOW + timedelta(minutes=5),
        message="开始审阅证据。",
        next_action=_action("submit-decision", kind=TaskActionKind.COMMAND),
    )

    assert task.status is TaskStatus.OPEN
    assert reviewing.status is TaskStatus.IN_REVIEW
    assert reviewing.business_object == task.business_object
    assert reviewing.timeline[-1].from_status is TaskStatus.OPEN
    assert reviewing.timeline[-1].to_status is TaskStatus.IN_REVIEW
    assert reviewing.updated_at == NOW + timedelta(minutes=5)


@pytest.mark.parametrize(
    ("target", "reason_kind"),
    [
        (TaskStatus.WAITING_HUMAN, WaitingReasonKind.HUMAN_INPUT),
        (TaskStatus.BLOCKED, WaitingReasonKind.DATA_DEPENDENCY),
    ],
)
def test_waiting_and_blocked_states_require_reason_and_recovery_action(
    target: TaskStatus,
    reason_kind: WaitingReasonKind,
) -> None:
    task = _task()
    recovery = _action("resolve-blocker", kind=TaskActionKind.COMMAND)

    waiting = task.transition(
        target,
        actor_ref=OWNER,
        event_id=f"event-{target.value.lower()}-001",
        occurred_at=NOW + timedelta(minutes=5),
        message="当前需要先解决前置条件。",
        waiting_reason=WaitingReason(
            kind=reason_kind,
            code="missing-confirmation",
            summary="等待用户确认现金缓冲。",
            owner_ref=OWNER,
            since=NOW + timedelta(minutes=5),
        ),
        next_action=recovery,
        recovery_actions=(recovery,),
    )

    assert waiting.waiting_reason is not None
    assert waiting.next_action == recovery
    assert waiting.recovery_actions == (recovery,)

    with pytest.raises(ValueError, match="等待原因"):
        task.transition(
            target,
            actor_ref=OWNER,
            event_id="event-invalid-wait-001",
            occurred_at=NOW + timedelta(minutes=6),
            message="缺少等待原因。",
            next_action=recovery,
            recovery_actions=(recovery,),
        )


def test_waiting_task_can_resume_without_leaking_waiting_context() -> None:
    recovery = _action(
        "provide-confirmation",
        kind=TaskActionKind.CONFIRMATION_REQUEST,
    )
    waiting = _task().transition(
        TaskStatus.WAITING_HUMAN,
        actor_ref=OWNER,
        event_id="event-waiting-001",
        occurred_at=NOW + timedelta(minutes=5),
        message="等待确认。",
        waiting_reason=WaitingReason(
            kind=WaitingReasonKind.HUMAN_INPUT,
            code="confirmation-required",
            summary="需要确认是否接受建议。",
            owner_ref=OWNER,
            since=NOW + timedelta(minutes=5),
        ),
        next_action=recovery,
        recovery_actions=(recovery,),
    )

    resumed = waiting.transition(
        TaskStatus.OPEN,
        actor_ref=OWNER,
        event_id="event-resumed-001",
        occurred_at=NOW + timedelta(minutes=10),
        message="确认已收到，恢复任务。",
        next_action=_action("review-after-confirmation"),
    )

    assert resumed.status is TaskStatus.OPEN
    assert resumed.waiting_reason is None
    assert resumed.recovery_actions == ()
    assert resumed.next_action is not None


def test_external_handoff_is_a_user_action_not_a_program_run_status() -> None:
    handoff = _action("open-broker", kind=TaskActionKind.EXTERNAL_HANDOFF)
    waiting = _task().transition(
        TaskStatus.WAITING_HUMAN,
        actor_ref=OWNER,
        event_id="event-external-handoff-001",
        occurred_at=NOW + timedelta(minutes=5),
        message="等待用户在外部系统手工完成操作。",
        waiting_reason=WaitingReason(
            kind=WaitingReasonKind.EXTERNAL_HANDOFF,
            code="external-manual-action",
            summary="需要在券商终端手工执行。",
            owner_ref=OWNER,
            since=NOW + timedelta(minutes=5),
        ),
        next_action=handoff,
        recovery_actions=(handoff,),
    )

    assert waiting.next_action is not None
    assert waiting.next_action.kind is TaskActionKind.EXTERNAL_HANDOFF
    assert waiting.status is TaskStatus.WAITING_HUMAN


def test_cancel_requires_cancel_permission_and_clears_actions() -> None:
    task = _task()

    with pytest.raises(PermissionError, match="CANCEL"):
        task.transition(
            TaskStatus.CANCELLED,
            actor_ref=REVIEWER,
            event_id="event-cancel-denied-001",
            occurred_at=NOW + timedelta(minutes=5),
            message="尝试取消。",
        )

    cancelled = task.transition(
        TaskStatus.CANCELLED,
        actor_ref=OWNER,
        event_id="event-cancelled-001",
        occurred_at=NOW + timedelta(minutes=5),
        message="该事项已不再需要。",
    )

    assert cancelled.status is TaskStatus.CANCELLED
    assert cancelled.next_action is None
    assert cancelled.recovery_actions == ()


def test_terminal_task_rejects_transition_and_plan_modification() -> None:
    completed = _task().transition(
        TaskStatus.COMPLETED,
        actor_ref=OWNER,
        event_id="event-completed-001",
        occurred_at=NOW + timedelta(minutes=5),
        message="用户事项已完成；业务结论仍由 Decision 持有。",
    )

    assert completed.next_action is None
    with pytest.raises(TaskTransitionError, match="COMPLETED"):
        completed.transition(
            TaskStatus.OPEN,
            actor_ref=OWNER,
            event_id="event-reopen-001",
            occurred_at=NOW + timedelta(minutes=10),
            message="不允许重开终态任务。",
            next_action=_action(),
        )
    with pytest.raises(TaskTransitionError, match="终态"):
        completed.revise_plan(
            actor_ref=OWNER,
            event_id="event-edit-001",
            occurred_at=NOW + timedelta(minutes=10),
            message="尝试修改。",
            next_action=_action(),
            due_at=NOW + timedelta(days=3),
            remind_at=None,
        )
    with pytest.raises(FrozenInstanceError):
        completed.title = "绕过领域命令修改"  # type: ignore[misc]


def test_permission_policy_is_explicit_and_immutable() -> None:
    raw_grants = {REVIEWER: {TaskPermission.VIEW}}
    policy = TaskAccessPolicy(owner_ref=OWNER, grants=raw_grants)
    raw_grants[REVIEWER].add(TaskPermission.CANCEL)

    assert policy.allows(OWNER, TaskPermission.CANCEL)
    assert policy.allows(REVIEWER, TaskPermission.VIEW)
    assert not policy.allows(REVIEWER, TaskPermission.CANCEL)
    with pytest.raises(TypeError):
        policy.grants[REVIEWER] = frozenset({TaskPermission.CANCEL})  # type: ignore[index]


def test_invalid_relation_and_schedule_are_rejected() -> None:
    with pytest.raises(ValueError, match="不能关联自身"):
        _task(
            relations=(
                TaskRelation(
                    related_task_id="task-decision-approval-001",
                    relation_type=TaskRelationType.RELATED_TO,
                ),
            )
        )
    with pytest.raises(ValueError, match="提醒时间"):
        _task(remind_at=NOW + timedelta(days=3))


def test_task_read_schema_round_trips_domain_contract_and_forbids_extra_state() -> None:
    document = TaskRead.model_validate(_task())

    assert document.status is TaskStatus.OPEN
    assert document.business_object.object_id == "investment-decision-001"
    assert document.next_action is not None
    assert document.model_dump(mode="json")["priority"] == "HIGH"
    assert "program_status" not in TaskRead.model_fields

    payload = document.model_dump()
    payload["program_status"] = "running"
    with pytest.raises(ValidationError):
        TaskRead.model_validate(payload)


def test_transition_command_validates_waiting_context_before_domain_execution() -> None:
    recovery = _action("confirm", kind=TaskActionKind.COMMAND)
    recovery_read = TaskActionRead.model_validate(recovery)
    waiting_reason = WaitingReason(
        kind=WaitingReasonKind.HUMAN_INPUT,
        code="confirm",
        summary="确认建议。",
        owner_ref=OWNER,
        since=NOW + timedelta(minutes=5),
    )

    command = TaskTransitionCommand(
        target_status=TaskStatus.WAITING_HUMAN,
        event_id="event-command-001",
        actor_ref=OWNER,
        occurred_at=NOW + timedelta(minutes=5),
        message="等待用户确认。",
        waiting_reason=WaitingReasonRead.model_validate(waiting_reason),
        next_action=recovery_read,
        recovery_actions=(recovery_read,),
    )

    transitioned = command.apply_to(_task())

    assert transitioned.status is TaskStatus.WAITING_HUMAN
    with pytest.raises(ValidationError, match="等待原因"):
        TaskTransitionCommand(
            target_status=TaskStatus.BLOCKED,
            event_id="event-invalid-command-001",
            actor_ref=OWNER,
            occurred_at=NOW + timedelta(minutes=5),
            message="缺少阻断上下文。",
            next_action=recovery_read,
            recovery_actions=(recovery_read,),
        )
