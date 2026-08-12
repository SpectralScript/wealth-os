from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.application.task_list import (
    TaskListCursorError,
    TaskListQuery,
    build_task_list_page,
)
from app.domain.program_run import (
    CancelRequest,
    FailureCategory,
    InputSnapshotRef,
    Lease,
    ProgramRun,
    ProgramRunCreateSpec,
    ProgramRunStatus,
    QueueSpec,
    RunFailure,
    RunnerRef,
    RunnerType,
    create_or_reuse_program_run,
)
from app.domain.task import (
    BusinessObjectRef,
    Task,
    TaskAccessPolicy,
    TaskAction,
    TaskActionKind,
    TaskPermission,
    TaskPriority,
    TaskStatus,
    TaskTimelineEvent,
    TaskTimelineEventType,
    TaskTrigger,
    TaskTriggerType,
    WaitingReason,
    WaitingReasonKind,
)
from app.schemas.task_list import TaskListPageRead, TaskListQueryParams

NOW = datetime(2026, 8, 12, 12, tzinfo=UTC)
OWNER = "user:owner"
REVIEWER = "user:reviewer"
OUTSIDER = "user:outsider"
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _action(key: str, *, label: str = "查看事项") -> TaskAction:
    return TaskAction(
        key=key,
        label=label,
        kind=TaskActionKind.NAVIGATE,
        target=f"/decisions/{key}",
    )


def _open_task(
    task_id: str,
    *,
    owner_ref: str = OWNER,
    grants: dict[str, frozenset[TaskPermission]] | None = None,
    created_at: datetime = NOW,
) -> Task:
    action = _action(f"review-{task_id}")
    created_event = TaskTimelineEvent(
        event_id=f"event-created-{task_id}",
        event_type=TaskTimelineEventType.CREATED,
        actor_ref=owner_ref,
        message="事项已进入待处理队列。",
        occurred_at=created_at,
        from_status=None,
        to_status=TaskStatus.OPEN,
    )
    return Task(
        task_id=task_id,
        title=f"事项 {task_id}",
        description="检查业务对象和证据后继续处理。",
        trigger=TaskTrigger(
            kind=TaskTriggerType.BUSINESS_EVENT,
            source_ref=f"proposal:{task_id}",
            reason="业务对象已准备完毕。",
            occurred_at=created_at,
            correlation_id=f"correlation-{task_id}",
        ),
        business_object=BusinessObjectRef(
            owner="decisions",
            object_type="investment_decision",
            object_id=task_id,
            version="1",
            href=f"/decisions/{task_id}",
        ),
        owner_ref=owner_ref,
        access_policy=TaskAccessPolicy(owner_ref=owner_ref, grants=grants or {}),
        priority=TaskPriority.HIGH,
        status=TaskStatus.OPEN,
        next_action=action,
        waiting_reason=None,
        recovery_actions=(),
        relations=(),
        timeline=(created_event,),
        due_at=created_at + timedelta(days=2),
        remind_at=created_at + timedelta(days=1),
        created_at=created_at,
        updated_at=created_at,
    )


def _task_with_status(
    task_id: str,
    status: TaskStatus,
    *,
    owner_ref: str = OWNER,
    grants: dict[str, frozenset[TaskPermission]] | None = None,
    created_at: datetime = NOW,
) -> Task:
    task = _open_task(
        task_id,
        owner_ref=owner_ref,
        grants=grants,
        created_at=created_at,
    )
    if status is TaskStatus.OPEN:
        return task
    occurred_at = created_at + timedelta(minutes=1)
    if status is TaskStatus.IN_REVIEW:
        return task.transition(
            status,
            actor_ref=owner_ref,
            event_id=f"event-review-{task_id}",
            occurred_at=occurred_at,
            message="事项进入审阅。",
            next_action=_action(f"continue-{task_id}", label="继续审阅"),
        )
    if status in {TaskStatus.WAITING_HUMAN, TaskStatus.BLOCKED}:
        recovery = _action(f"recover-{task_id}", label="恢复事项")
        waiting_kind = (
            WaitingReasonKind.HUMAN_INPUT
            if status is TaskStatus.WAITING_HUMAN
            else WaitingReasonKind.DATA_DEPENDENCY
        )
        return task.transition(
            status,
            actor_ref=owner_ref,
            event_id=f"event-wait-{task_id}",
            occurred_at=occurred_at,
            message="事项暂时等待恢复。",
            next_action=recovery,
            waiting_reason=WaitingReason(
                kind=waiting_kind,
                code=f"waiting-{task_id}",
                summary=(
                    "等待用户输入。"
                    if status is TaskStatus.WAITING_HUMAN
                    else "等待数据修复。"
                ),
                owner_ref=owner_ref,
                since=occurred_at,
            ),
            recovery_actions=(recovery,),
        )
    return task.transition(
        status,
        actor_ref=owner_ref,
        event_id=f"event-terminal-{task_id}",
        occurred_at=occurred_at,
        message="事项已进入终态。",
    )


def _program_run(
    run_id: str,
    status: ProgramRunStatus,
    *,
    task_id: str | None,
    owner_ref: str = OWNER,
    created_at: datetime = NOW,
) -> ProgramRun:
    queue = QueueSpec(name="research", priority=50, scheduled_at=created_at)
    spec = ProgramRunCreateSpec(
        owner_ref=owner_ref,
        task_id=task_id,
        domain_run_ref=f"research:{run_id}",
        runner=RunnerRef(
            runner_type=RunnerType.MODEL,
            name="python-backtest",
            version="2026.08.12",
        ),
        input_snapshots=(
            InputSnapshotRef(
                owner="data",
                object_type="dataset_snapshot",
                object_id=f"snapshot-{run_id}",
                version="1",
                content_hash=HASH_A,
            ),
        ),
        configuration_hash=HASH_B,
        environment_hash=HASH_C,
        queue=queue,
        idempotency_namespace="task-list-fixture",
        idempotency_key=f"key-{run_id}",
        correlation_id=f"correlation-{run_id}",
        automation_plan_ref=None,
        max_attempts=1,
        required_artifact_kinds=frozenset(),
    )
    run = create_or_reuse_program_run(
        spec,
        existing=None,
        run_id=run_id,
        created_at=created_at,
    )
    if status is ProgramRunStatus.QUEUED:
        return run
    started_at = created_at + timedelta(minutes=1)
    run = run.claim_current_attempt(
        lease=Lease(
            worker_ref=f"worker:{run_id}",
            token_hash=HASH_C,
            acquired_at=started_at,
            expires_at=started_at + timedelta(minutes=10),
            heartbeat_at=started_at,
        ),
        occurred_at=started_at,
        expected_version=run.lock_version,
    )
    if status is ProgramRunStatus.RUNNING:
        return run
    finished_at = created_at + timedelta(minutes=2)
    if status is ProgramRunStatus.SUCCEEDED:
        return run.succeed(occurred_at=finished_at, expected_version=run.lock_version)
    if status is ProgramRunStatus.FAILED:
        return run.fail_current_attempt(
            RunFailure(
                category=FailureCategory.PROGRAM,
                code="fixture-program-error",
                summary="策略程序执行失败。",
                retryable=False,
                occurred_at=finished_at,
            ),
            retry=False,
            expected_version=run.lock_version,
        )
    run = run.request_cancel(
        CancelRequest(
            request_id=f"cancel-{run_id}",
            actor_ref=owner_ref,
            reason="用户不再需要本次运行。",
            requested_at=finished_at,
        ),
        expected_version=run.lock_version,
    )
    return run.cancel(
        occurred_at=finished_at + timedelta(seconds=1),
        expected_version=run.lock_version,
    )


def _query(view: str, **overrides: object) -> TaskListQuery:
    values: dict[str, object] = {
        "actor_ref": OWNER,
        "view": view,
        "owner_ref": None,
        "limit": 50,
        "cursor": None,
    }
    values.update(overrides)
    return TaskListQuery(**values)  # type: ignore[arg-type]


def test_seven_views_keep_task_and_program_status_layers_separate() -> None:
    tasks = tuple(
        _task_with_status(f"task-{status.value.lower()}", status)
        for status in TaskStatus
    )
    runs = tuple(
        _program_run(f"run-{status.value.lower()}", status, task_id=tasks[0].task_id)
        for status in ProgramRunStatus
    )

    expected = {
        "pending": {"OPEN", "IN_REVIEW"},
        "running": {"QUEUED", "RUNNING"},
        "waiting_human": {"WAITING_HUMAN"},
        "blocked": {"BLOCKED"},
        "failed": {"FAILED"},
        "completed": {"COMPLETED", "SUCCEEDED"},
        "cancelled": {"CANCELLED"},
    }
    for view, source_statuses in expected.items():
        page = build_task_list_page(tasks=tasks, program_runs=runs, query=_query(view))
        assert {item.source_status for item in page.items} == source_statuses
        assert all(item.view == view for item in page.items)

    assert all(item.item_kind == "task" for item in build_task_list_page(
        tasks=tasks,
        program_runs=runs,
        query=_query("waiting_human"),
    ).items)
    assert all(item.item_kind == "program_run" for item in build_task_list_page(
        tasks=tasks,
        program_runs=runs,
        query=_query("failed"),
    ).items)
    for mixed_view in ("completed", "cancelled"):
        mixed = build_task_list_page(
            tasks=tasks,
            program_runs=runs,
            query=_query(mixed_view),
        )
        assert {item.item_kind for item in mixed.items} == {"task", "program_run"}


def test_same_task_multiple_program_runs_are_not_collapsed() -> None:
    task = _open_task("task-multi-run")
    runs = (
        _program_run("run-multi-queued", ProgramRunStatus.QUEUED, task_id=task.task_id),
        _program_run("run-multi-running", ProgramRunStatus.RUNNING, task_id=task.task_id),
    )

    page = build_task_list_page(tasks=(task,), program_runs=runs, query=_query("running"))

    assert {item.source_id for item in page.items} == {
        "run-multi-queued",
        "run-multi-running",
    }
    assert all(item.task_id == task.task_id for item in page.items)
    assert all(item.business_object is not None for item in page.items)
    assert all(
        item.business_object.href == f"/decisions/{task.task_id}"
        for item in page.items
        if item.business_object
    )


def test_owner_and_explicit_view_permission_filter_tasks_and_linked_runs() -> None:
    grant = {REVIEWER: frozenset({TaskPermission.VIEW})}
    shared = _open_task("task-shared", grants=grant)
    private = _open_task("task-private")
    outsider_owned_run = _program_run(
        "run-outsider-owned",
        ProgramRunStatus.RUNNING,
        task_id=None,
        owner_ref=REVIEWER,
    )
    runs = (
        _program_run("run-shared", ProgramRunStatus.RUNNING, task_id=shared.task_id),
        _program_run("run-private", ProgramRunStatus.RUNNING, task_id=private.task_id),
        outsider_owned_run,
    )

    page = build_task_list_page(
        tasks=(shared, private),
        program_runs=runs,
        query=_query("running", actor_ref=REVIEWER),
    )
    assert {item.source_id for item in page.items} == {"run-shared", "run-outsider-owned"}

    owner_filtered = build_task_list_page(
        tasks=(shared, private),
        program_runs=runs,
        query=_query("running", actor_ref=REVIEWER, owner_ref=OWNER),
    )
    assert [item.source_id for item in owner_filtered.items] == ["run-shared"]

    empty = build_task_list_page(
        tasks=(shared, private),
        program_runs=runs,
        query=_query("running", actor_ref=OUTSIDER),
    )
    assert empty.items == ()


def test_cursor_pagination_is_stable_with_equal_timestamps() -> None:
    tasks = tuple(
        _open_task(f"task-page-{index}", created_at=NOW + timedelta(minutes=index // 2))
        for index in range(6)
    )
    seen: list[str] = []
    cursor: str | None = None
    while True:
        page = build_task_list_page(
            tasks=tasks,
            program_runs=(),
            query=_query("pending", limit=2, cursor=cursor),
        )
        seen.extend(item.item_key for item in page.items)
        cursor = page.next_cursor
        if cursor is None:
            break

    assert seen == [
        "task:task-page-4",
        "task:task-page-5",
        "task:task-page-2",
        "task:task-page-3",
        "task:task-page-0",
        "task:task-page-1",
    ]
    assert len(seen) == len(set(seen)) == 6


def test_cursor_is_bound_to_actor_view_and_owner_filter() -> None:
    tasks = tuple(_open_task(f"task-cursor-{index}") for index in range(3))
    first = build_task_list_page(
        tasks=tasks,
        program_runs=(),
        query=_query("pending", limit=1),
    )
    assert first.next_cursor is not None

    with pytest.raises(TaskListCursorError, match="查询范围"):
        build_task_list_page(
            tasks=tasks,
            program_runs=(),
            query=_query("completed", limit=1, cursor=first.next_cursor),
        )
    with pytest.raises(TaskListCursorError, match="查询范围"):
        build_task_list_page(
            tasks=tasks,
            program_runs=(),
            query=_query("pending", actor_ref=REVIEWER, limit=1, cursor=first.next_cursor),
        )
    with pytest.raises(TaskListCursorError, match="无效"):
        build_task_list_page(
            tasks=tasks,
            program_runs=(),
            query=_query("pending", limit=1, cursor="not-a-cursor"),
        )


def test_missing_and_restricted_task_evidence_never_leaks_business_link() -> None:
    private = _open_task("task-restricted")
    missing = _program_run(
        "run-missing-task",
        ProgramRunStatus.RUNNING,
        task_id="task-does-not-exist",
        owner_ref=REVIEWER,
    )
    restricted = _program_run(
        "run-restricted-task",
        ProgramRunStatus.RUNNING,
        task_id=private.task_id,
        owner_ref=REVIEWER,
    )

    page = build_task_list_page(
        tasks=(private,),
        program_runs=(missing, restricted),
        query=_query("running", actor_ref=REVIEWER),
    )
    by_id = {item.source_id: item for item in page.items}

    assert by_id["run-missing-task"].evidence_state == "missing"
    assert by_id["run-restricted-task"].evidence_state == "restricted"
    assert all(item.business_object is None for item in page.items)
    assert all("task-restricted" not in item.title for item in page.items)


def test_recovery_summaries_are_informational_and_do_not_create_dead_links() -> None:
    blocked = _task_with_status("task-blocked-summary", TaskStatus.BLOCKED)
    failed = _program_run(
        "run-failed-summary",
        ProgramRunStatus.FAILED,
        task_id=blocked.task_id,
    )

    blocked_page = build_task_list_page(
        tasks=(blocked,),
        program_runs=(failed,),
        query=_query("blocked"),
    )
    blocked_target = blocked_page.items[0].action_summaries[0].target
    assert blocked_target is not None
    assert blocked_target.startswith("/decisions/")

    failed_page = build_task_list_page(
        tasks=(blocked,),
        program_runs=(failed,),
        query=_query("failed"),
    )
    assert failed_page.items[0].status_summary == "策略程序执行失败。"
    assert failed_page.items[0].action_summaries[0].key == "create-recovery-run"
    assert failed_page.items[0].action_summaries[0].target is None


def test_empty_state_and_query_schema_fail_closed() -> None:
    page = build_task_list_page(tasks=(), program_runs=(), query=_query("pending"))
    read = TaskListPageRead.model_validate(page)

    assert read.items == ()
    assert read.next_cursor is None
    assert read.has_more is False

    with pytest.raises(ValidationError):
        TaskListQueryParams.model_validate({"view": "unknown"})
    with pytest.raises(ValidationError):
        TaskListQueryParams.model_validate({"view": "pending", "actor_ref": OWNER})
    with pytest.raises(ValueError, match="未知任务列表视图"):
        _query("unknown")


def test_read_model_has_no_legacy_workflow_dependency_or_surface() -> None:
    source = (REPOSITORY_ROOT / "apps/api/app/application/task_list.py").read_text(
        encoding="utf-8"
    )
    assert "WorkflowRun" not in source
    assert "app.models.workflow" not in source
    assert not (REPOSITORY_ROOT / "apps/api/app/api/v1/workflows.py").exists()
