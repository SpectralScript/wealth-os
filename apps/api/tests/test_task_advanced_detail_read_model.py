from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.application.task_advanced_detail import (
    TaskAdvancedDetailQuery,
    TaskAdvancedReferenceAccess,
    build_task_advanced_detail,
)
from app.application.task_detail import TaskDetailNotFoundError, TaskDetailQuery, build_task_detail
from app.domain.program_run import (
    FailureCategory,
    InputSnapshotRef,
    Lease,
    ProgramRun,
    ProgramRunCreateSpec,
    QueueSpec,
    RunCheckpoint,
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
)
from app.schemas.task_advanced_detail import (
    TaskAdvancedDetailPathParams,
    TaskAdvancedDetailRead,
)
from app.schemas.task_detail import TaskDetailRead

NOW = datetime(2026, 8, 12, 12, tzinfo=UTC)
OWNER = "user:owner"
REVIEWER = "user:reviewer"
OUTSIDER = "user:outsider"
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _task(
    task_id: str = "task-advanced",
    *,
    grants: dict[str, frozenset[TaskPermission]] | None = None,
) -> Task:
    created = TaskTimelineEvent(
        event_id=f"event-created-{task_id}",
        event_type=TaskTimelineEventType.CREATED,
        actor_ref=OWNER,
        message="事项已创建。",
        occurred_at=NOW,
        from_status=None,
        to_status=TaskStatus.OPEN,
    )
    return Task(
        task_id=task_id,
        title="诊断研究运行",
        description="查看高级运行证据。",
        trigger=TaskTrigger(
            kind=TaskTriggerType.PROGRAM_RUN,
            source_ref=f"program-run:{task_id}",
            reason="程序运行需要诊断。",
            occurred_at=NOW,
            correlation_id=f"task-correlation-{task_id}",
        ),
        business_object=BusinessObjectRef(
            owner="research",
            object_type="research_project",
            object_id="research-1",
            version="4",
            href="/research/research-1",
        ),
        owner_ref=OWNER,
        access_policy=TaskAccessPolicy(owner_ref=OWNER, grants=grants or {}),
        priority=TaskPriority.HIGH,
        status=TaskStatus.OPEN,
        next_action=TaskAction(
            key="review-run",
            label="查看运行",
            kind=TaskActionKind.NAVIGATE,
            target="/research/research-1",
        ),
        waiting_reason=None,
        recovery_actions=(),
        relations=(),
        timeline=(created,),
        due_at=None,
        remind_at=None,
        created_at=NOW,
        updated_at=NOW,
    )


def _running_run(
    run_id: str,
    *,
    task_id: str = "task-advanced",
    automation_plan_ref: str | None = "automation:weekly-research",
    created_at: datetime = NOW,
) -> ProgramRun:
    spec = ProgramRunCreateSpec(
        owner_ref=OWNER,
        task_id=task_id,
        domain_run_ref=f"research:{run_id}",
        runner=RunnerRef(
            runner_type=RunnerType.MODEL,
            name="research-backtest",
            version="2026.08.12",
        ),
        input_snapshots=(
            InputSnapshotRef(
                owner="private-data",
                object_type="sensitive_snapshot",
                object_id=f"secret-input-{run_id}",
                version="9",
                content_hash=HASH_A,
            ),
        ),
        configuration_hash=HASH_B,
        environment_hash=HASH_C,
        queue=QueueSpec(name="research", priority=80, scheduled_at=created_at),
        idempotency_namespace="research-diagnostics",
        idempotency_key=f"idempotency-{run_id}",
        correlation_id=f"correlation-{run_id}",
        automation_plan_ref=automation_plan_ref,
        max_attempts=3,
        required_artifact_kinds=frozenset(),
    )
    run = create_or_reuse_program_run(
        spec,
        existing=None,
        run_id=run_id,
        created_at=created_at,
    )
    started_at = created_at + timedelta(minutes=1)
    return run.claim_current_attempt(
        lease=Lease(
            worker_ref=f"secret-worker:{run_id}",
            token_hash=HASH_A,
            acquired_at=started_at,
            expires_at=started_at + timedelta(minutes=15),
            heartbeat_at=started_at,
        ),
        occurred_at=started_at,
        expected_version=run.lock_version,
    )


def test_owner_can_read_separate_advanced_diagnostics_without_polluting_normal_detail() -> None:
    task = _task()
    run = _running_run("run-1")
    advanced = build_task_advanced_detail(
        task=task,
        program_runs=(run,),
        query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id=task.task_id),
        reference_access=TaskAdvancedReferenceAccess(
            automation_plan_states={"automation:weekly-research": "complete"}
        ),
    )
    normal = build_task_detail(
        task=task,
        program_runs=(run,),
        query=TaskDetailQuery(actor_ref=OWNER, task_id=task.task_id),
    )

    diagnostic = advanced.program_runs[0]
    assert diagnostic.runner.name == "research-backtest"
    assert diagnostic.domain_run_ref == "research:run-1"
    assert diagnostic.configuration_hash == HASH_B
    assert diagnostic.environment_hash == HASH_C
    assert diagnostic.fingerprint == run.fingerprint
    assert diagnostic.idempotency_key == "idempotency-run-1"
    assert diagnostic.correlation_id == "correlation-run-1"
    assert diagnostic.lock_version == run.lock_version
    assert diagnostic.automation_plan.reference == "automation:weekly-research"

    normal_payload = str(TaskDetailRead.model_validate(normal).model_dump(mode="json"))
    for private_value in (
        "research-backtest",
        "automation:weekly-research",
        "research:run-1",
        "idempotency-run-1",
        run.fingerprint,
    ):
        assert private_value not in normal_payload


def test_advanced_permission_is_independent_from_view_and_run_ownership() -> None:
    view_only = _task(grants={REVIEWER: frozenset({TaskPermission.VIEW})})
    run = _running_run("run-permission")
    with pytest.raises(TaskDetailNotFoundError, match="任务不存在或高级详情不可见"):
        build_task_advanced_detail(
            task=view_only,
            program_runs=(run,),
            query=TaskAdvancedDetailQuery(actor_ref=REVIEWER, task_id=view_only.task_id),
        )

    allowed = _task(
        grants={
            REVIEWER: frozenset(
                {TaskPermission.VIEW, TaskPermission.VIEW_ADVANCED}
            )
        }
    )
    detail = build_task_advanced_detail(
        task=allowed,
        program_runs=(run,),
        query=TaskAdvancedDetailQuery(actor_ref=REVIEWER, task_id=allowed.task_id),
    )
    assert detail.task_id == allowed.task_id

    owned_by_outsider = _running_run("run-outsider")
    object.__setattr__(owned_by_outsider, "owner_ref", OUTSIDER)
    with pytest.raises(TaskDetailNotFoundError, match="任务不存在或高级详情不可见"):
        build_task_advanced_detail(
            task=view_only,
            program_runs=(owned_by_outsider,),
            query=TaskAdvancedDetailQuery(actor_ref=OUTSIDER, task_id=view_only.task_id),
        )


def test_attempts_include_queue_and_failure_diagnostics_but_redact_lease_and_error_text() -> None:
    run = _running_run("run-retry")
    run = run.fail_current_attempt(
        RunFailure(
            category=FailureCategory.INFRASTRUCTURE,
            code="internal-node-crash",
            summary="内部节点 10.0.0.8 泄露了敏感堆栈。",
            retryable=True,
            occurred_at=NOW + timedelta(minutes=2),
        ),
        retry=True,
        expected_version=run.lock_version,
    )
    projected = build_task_advanced_detail(
        task=_task(),
        program_runs=(run,),
        query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
    ).program_runs[0]

    assert [item.number for item in projected.attempts] == [1, 2]
    assert projected.attempts[0].queue.name == "research"
    assert projected.attempts[0].failure is not None
    assert projected.attempts[0].failure.code == "internal-node-crash"
    assert projected.attempts[0].failure.retryable is True
    assert projected.attempts[1].failure is None
    serialized = str(projected)
    assert "secret-worker" not in serialized
    assert HASH_A not in serialized
    assert "10.0.0.8" not in serialized
    assert "敏感堆栈" not in serialized


def test_checkpoint_exposes_chain_integrity_but_not_payload_locator() -> None:
    run = _running_run("run-checkpoint")
    run = run.commit_checkpoint(
        RunCheckpoint(
            sequence=1,
            payload_ref="s3://private-checkpoints/run-checkpoint/1.json",
            content_hash=HASH_B,
            previous_hash=None,
            committed_at=NOW + timedelta(minutes=2),
        ),
        expected_version=run.lock_version,
    )
    projected = build_task_advanced_detail(
        task=_task(),
        program_runs=(run,),
        query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
    ).program_runs[0]

    assert projected.checkpoint is not None
    assert projected.checkpoint.sequence == 1
    assert projected.checkpoint.content_hash == HASH_B
    assert "private-checkpoints" not in str(projected.checkpoint)
    assert "payload_ref" not in TaskAdvancedDetailRead.model_validate(
        build_task_advanced_detail(
            task=_task(),
            program_runs=(run,),
            query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
        )
    ).model_dump_json()


def test_automation_plan_reference_handles_complete_missing_restricted_and_unconfigured() -> None:
    complete = _running_run("run-complete", automation_plan_ref="plan:complete")
    missing = _running_run(
        "run-missing",
        automation_plan_ref="plan:missing",
        created_at=NOW + timedelta(hours=1),
    )
    restricted = _running_run(
        "run-restricted",
        automation_plan_ref="plan:secret",
        created_at=NOW + timedelta(hours=2),
    )
    unconfigured = _running_run(
        "run-none",
        automation_plan_ref=None,
        created_at=NOW + timedelta(hours=3),
    )
    detail = build_task_advanced_detail(
        task=_task(),
        program_runs=(complete, missing, restricted, unconfigured),
        query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
        reference_access=TaskAdvancedReferenceAccess(
            automation_plan_states={
                "plan:complete": "complete",
                "plan:missing": "missing",
                "plan:secret": "restricted",
            }
        ),
    )
    plans = {item.run_id: item.automation_plan for item in detail.program_runs}

    assert plans["run-complete"].reference == "plan:complete"
    assert plans["run-complete"].state == "complete"
    assert plans["run-missing"].reference == "plan:missing"
    assert plans["run-missing"].state == "missing"
    assert plans["run-restricted"].reference is None
    assert plans["run-restricted"].state == "restricted"
    assert plans["run-none"].reference is None
    assert plans["run-none"].state == "not_configured"
    assert "plan:secret" not in str(plans["run-restricted"])


def test_runs_are_stably_sorted_unrelated_runs_are_ignored_and_duplicates_fail_closed() -> None:
    older = _running_run("run-b")
    same_time = _running_run("run-a")
    unrelated = _running_run("run-other", task_id="other-task")
    detail = build_task_advanced_detail(
        task=_task(),
        program_runs=(older, unrelated, same_time),
        query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
    )
    assert [item.run_id for item in detail.program_runs] == ["run-a", "run-b"]

    with pytest.raises(ValueError, match="ProgramRun ID 重复"):
        build_task_advanced_detail(
            task=_task(),
            program_runs=(older, older),
            query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
        )


def test_missing_task_and_task_id_mismatch_use_the_same_opaque_failure() -> None:
    for task in (None, _task("different-task")):
        with pytest.raises(TaskDetailNotFoundError, match="任务不存在或高级详情不可见"):
            build_task_advanced_detail(
                task=task,
                program_runs=(),
                query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
            )


def test_schema_rejects_client_actor_secrets_and_legacy_workflow_fields() -> None:
    detail = build_task_advanced_detail(
        task=_task(),
        program_runs=(_running_run("run-schema"),),
        query=TaskAdvancedDetailQuery(actor_ref=OWNER, task_id="task-advanced"),
    )
    payload = TaskAdvancedDetailRead.model_validate(detail).model_dump(mode="json")
    payload["workflow_run_id"] = "legacy"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        TaskAdvancedDetailRead.model_validate(payload)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        TaskAdvancedDetailPathParams.model_validate(
            {"task_id": "task-advanced", "actor_ref": OUTSIDER}
        )

    serialized = TaskAdvancedDetailRead.model_validate(detail).model_dump_json()
    for forbidden in ("token_hash", "worker_ref", "payload_ref", "input_snapshots"):
        assert forbidden not in serialized

    application_source = (
        REPOSITORY_ROOT / "apps/api/app/application/task_advanced_detail.py"
    ).read_text(encoding="utf-8")
    schema_source = (
        REPOSITORY_ROOT / "apps/api/app/schemas/task_advanced_detail.py"
    ).read_text(encoding="utf-8")
    assert "app.models.workflow" not in application_source
    assert "Workflow" not in application_source
    assert "workflow_run" not in schema_source.lower()
