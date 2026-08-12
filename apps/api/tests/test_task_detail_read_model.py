from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.application.task_detail import (
    TaskDetailEvidenceAccess,
    TaskDetailIntegrityError,
    TaskDetailNotFoundError,
    TaskDetailQuery,
    artifact_evidence_key,
    build_task_detail,
    input_evidence_key,
)
from app.domain.program_run import (
    ArtifactReference,
    FailureCategory,
    FindingSeverity,
    InputSnapshotRef,
    Lease,
    LogLevel,
    ProgramRun,
    ProgramRunCreateSpec,
    QueueSpec,
    RunFailure,
    RunFinding,
    RunLogEntry,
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
from app.schemas.task_detail import TaskDetailPathParams, TaskDetailRead

NOW = datetime(2026, 8, 12, 12, tzinfo=UTC)
OWNER = "user:owner"
REVIEWER = "user:reviewer"
OUTSIDER = "user:outsider"
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _action(key: str, *, kind: TaskActionKind = TaskActionKind.NAVIGATE) -> TaskAction:
    return TaskAction(
        key=key,
        label="继续处理",
        kind=kind,
        target=f"/decisions/{key}",
    )


def _task(
    task_id: str = "task-1",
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
        title="复核投资建议",
        description="确认建议引用的数据与风险证据。",
        trigger=TaskTrigger(
            kind=TaskTriggerType.BUSINESS_EVENT,
            source_ref=f"proposal:{task_id}",
            reason="建议等待人工复核。",
            occurred_at=NOW,
            correlation_id=f"correlation-{task_id}",
        ),
        business_object=BusinessObjectRef(
            owner="decisions",
            object_type="investment_decision",
            object_id="decision-1",
            version="3",
            href="/decisions/decision-1",
        ),
        owner_ref=OWNER,
        access_policy=TaskAccessPolicy(owner_ref=OWNER, grants=grants or {}),
        priority=TaskPriority.HIGH,
        status=TaskStatus.OPEN,
        next_action=_action("review"),
        waiting_reason=None,
        recovery_actions=(),
        relations=(),
        timeline=(created,),
        due_at=NOW + timedelta(days=2),
        remind_at=NOW + timedelta(days=1),
        created_at=NOW,
        updated_at=NOW,
    )


def _running_program_run(
    run_id: str,
    *,
    task_id: str = "task-1",
    created_at: datetime = NOW,
) -> ProgramRun:
    snapshot = InputSnapshotRef(
        owner="data",
        object_type="dataset_snapshot",
        object_id=f"snapshot-{run_id}",
        version="7",
        content_hash=HASH_A,
    )
    spec = ProgramRunCreateSpec(
        owner_ref=OWNER,
        task_id=task_id,
        domain_run_ref=f"research:{run_id}",
        runner=RunnerRef(
            runner_type=RunnerType.MODEL,
            name="internal-backtest-runner",
            version="2026.08.12",
        ),
        input_snapshots=(snapshot,),
        configuration_hash=HASH_B,
        environment_hash=HASH_C,
        queue=QueueSpec(name="research", priority=50, scheduled_at=created_at),
        idempotency_namespace="task-detail-fixture",
        idempotency_key=f"key-{run_id}",
        correlation_id=f"correlation-{run_id}",
        automation_plan_ref="automation:private-plan",
        max_attempts=2,
        required_artifact_kinds=frozenset({"report"}),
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
            worker_ref=f"worker:{run_id}",
            token_hash=HASH_C,
            acquired_at=started_at,
            expires_at=started_at + timedelta(minutes=10),
            heartbeat_at=started_at,
        ),
        occurred_at=started_at,
        expected_version=run.lock_version,
    )


def _run_with_evidence(run_id: str = "run-1") -> ProgramRun:
    run = _running_program_run(run_id)
    run = run.append_log(
        RunLogEntry(
            sequence=1,
            level=LogLevel.WARNING,
            message="发现一项需要复核的数据偏差。",
            occurred_at=NOW + timedelta(minutes=2),
        ),
        expected_version=run.lock_version,
    )
    run = run.add_artifact(
        ArtifactReference(
            artifact_id="artifact-report",
            kind="report",
            uri="s3://evidence/report.json",
            media_type="application/json",
            content_hash=HASH_B,
            size_bytes=128,
            created_at=NOW + timedelta(minutes=3),
        ),
        expected_version=run.lock_version,
    )
    return run.add_finding(
        RunFinding(
            finding_id="finding-drift",
            severity=FindingSeverity.WARNING,
            code="data-drift",
            summary="输入数据与冻结基线存在偏差。",
            evidence_refs=("artifact-report",),
            occurred_at=NOW + timedelta(minutes=4),
        ),
        expected_version=run.lock_version,
    )


def _complete_access(run: ProgramRun) -> TaskDetailEvidenceAccess:
    return TaskDetailEvidenceAccess(
        input_states={input_evidence_key(item): "complete" for item in run.input_snapshots},
        artifact_states={
            artifact_evidence_key(run.run_id, item.artifact_id): "complete"
            for item in run.artifacts
        },
        finding_reference_states={item: "complete" for item in run.findings[0].evidence_refs}
        if run.findings
        else {},
    )


def test_task_without_runs_exposes_business_context_and_stable_timeline() -> None:
    task = _task()
    task = task.revise_plan(
        actor_ref=OWNER,
        event_id="event-plan-2",
        occurred_at=NOW + timedelta(minutes=2),
        message="补充风险证据要求。",
        next_action=_action("review-risk"),
        due_at=task.due_at,
        remind_at=task.remind_at,
    )
    task = task.revise_plan(
        actor_ref=OWNER,
        event_id="event-plan-1",
        occurred_at=NOW + timedelta(minutes=2),
        message="确认复核负责人。",
        next_action=_action("review-owner"),
        due_at=task.due_at,
        remind_at=task.remind_at,
    )

    detail = build_task_detail(
        task=task,
        program_runs=(),
        query=TaskDetailQuery(actor_ref=OWNER, task_id=task.task_id),
    )

    assert detail.business_object.href == "/decisions/decision-1"
    assert detail.task_status is TaskStatus.OPEN
    assert detail.program_runs == ()
    assert [item.event_id for item in detail.timeline] == [
        "event-plan-1",
        "event-plan-2",
        "event-created-task-1",
    ]
    assert detail.actions[0].target == "/decisions/review-owner"
    assert detail.actions[0].availability == "available"


def test_multiple_runs_are_separate_sorted_and_hide_advanced_execution_fields() -> None:
    older = _running_program_run("run-older", created_at=NOW)
    newer = _running_program_run("run-newer", created_at=NOW + timedelta(hours=1))

    detail = build_task_detail(
        task=_task(),
        program_runs=(older, newer),
        query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
    )
    payload = TaskDetailRead.model_validate(detail).model_dump(mode="json")

    assert [item["run_id"] for item in payload["program_runs"]] == ["run-newer", "run-older"]
    serialized = str(payload)
    for hidden in (
        "internal-backtest-runner",
        "automation:private-plan",
        "domain_run_ref",
        "idempotency_key",
        "fingerprint",
        "worker:run-newer",
    ):
        assert hidden not in serialized


def test_detail_projects_inputs_artifacts_findings_and_log_summary() -> None:
    run = _run_with_evidence()
    detail = build_task_detail(
        task=_task(),
        program_runs=(run,),
        query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
        evidence_access=_complete_access(run),
    )
    projected = detail.program_runs[0]

    assert projected.evidence_state == "complete"
    assert projected.inputs[0].object_id == "snapshot-run-1"
    assert projected.inputs[0].content_hash == HASH_A
    assert projected.artifacts[0].uri == "s3://evidence/report.json"
    assert projected.findings[0].summary == "输入数据与冻结基线存在偏差。"
    assert projected.findings[0].evidence_state == "complete"
    assert projected.log_summary.total_count == 1
    assert projected.log_summary.warning_count == 1
    assert projected.log_summary.latest_entries[0].message == "发现一项需要复核的数据偏差。"


def test_waiting_reason_and_recovery_actions_are_separate_sections() -> None:
    recovery = _action("supply-input", kind=TaskActionKind.CONFIRMATION_REQUEST)
    task = _task().transition(
        TaskStatus.WAITING_HUMAN,
        actor_ref=OWNER,
        event_id="event-wait",
        occurred_at=NOW + timedelta(minutes=1),
        message="等待用户补充输入。",
        next_action=recovery,
        waiting_reason=WaitingReason(
            kind=WaitingReasonKind.HUMAN_INPUT,
            code="input-required",
            summary="需要补充投资期限。",
            owner_ref=OWNER,
            since=NOW + timedelta(minutes=1),
        ),
        recovery_actions=(recovery,),
    )

    detail = build_task_detail(
        task=task,
        program_runs=(),
        query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
    )

    assert detail.waiting_reason is not None
    assert detail.waiting_reason.summary == "需要补充投资期限。"
    assert detail.actions[0].availability == "summary_only"
    assert detail.actions[0].target is None


def test_failed_run_exposes_failure_reason_but_only_command_summary() -> None:
    run = _running_program_run("run-failed")
    failure = RunFailure(
        category=FailureCategory.PROGRAM,
        code="program-crash",
        summary="程序在生成报告时崩溃。",
        retryable=True,
        occurred_at=NOW + timedelta(minutes=2),
    )
    run = run.fail_current_attempt(
        failure,
        retry=False,
        expected_version=run.lock_version,
    )

    projected = build_task_detail(
        task=_task(),
        program_runs=(run,),
        query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
    ).program_runs[0]

    assert projected.failure is not None
    assert projected.failure.summary == "程序在生成报告时崩溃。"
    assert projected.failure.retryable is True
    assert projected.actions[0].key == "create-recovery-run"
    assert projected.actions[0].availability == "summary_only"
    assert projected.actions[0].target is None


def test_missing_and_restricted_evidence_are_redacted_and_do_not_fake_links() -> None:
    run = _run_with_evidence()
    access = TaskDetailEvidenceAccess(
        input_states={input_evidence_key(run.input_snapshots[0]): "restricted"},
        artifact_states={artifact_evidence_key(run.run_id, "artifact-report"): "missing"},
        finding_reference_states={"artifact-report": "restricted"},
    )

    projected = build_task_detail(
        task=_task(),
        program_runs=(run,),
        query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
        evidence_access=access,
    ).program_runs[0]

    assert projected.evidence_state == "restricted"
    assert projected.inputs[0].object_id is None
    assert projected.inputs[0].content_hash is None
    assert projected.artifacts[0].uri is None
    assert projected.artifacts[0].content_hash is None
    assert projected.findings[0].evidence_state == "restricted"
    assert "snapshot-run-1" not in str(projected.inputs[0])
    assert "s3://evidence/report.json" not in str(projected.artifacts[0])


def test_permission_failure_is_indistinguishable_from_missing_and_runs_do_not_bypass_task() -> None:
    task = _task(grants={REVIEWER: frozenset({TaskPermission.VIEW})})
    run = _running_program_run("run-owned-by-visible-task")

    reviewer_detail = build_task_detail(
        task=task,
        program_runs=(run, _running_program_run("other", task_id="task-other")),
        query=TaskDetailQuery(actor_ref=REVIEWER, task_id="task-1"),
    )
    assert [item.run_id for item in reviewer_detail.program_runs] == ["run-owned-by-visible-task"]

    for unavailable in (task, None):
        with pytest.raises(TaskDetailNotFoundError, match="任务不存在或不可见"):
            build_task_detail(
                task=unavailable,
                program_runs=(run,),
                query=TaskDetailQuery(actor_ref=OUTSIDER, task_id="task-1"),
            )


def test_duplicate_run_ids_and_task_id_mismatch_fail_closed() -> None:
    run = _running_program_run("run-duplicate")
    with pytest.raises(TaskDetailIntegrityError, match="ProgramRun ID 重复"):
        build_task_detail(
            task=_task(),
            program_runs=(run, run),
            query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
        )
    with pytest.raises(TaskDetailNotFoundError, match="任务不存在或不可见"):
        build_task_detail(
            task=_task("task-other"),
            program_runs=(),
            query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
        )


def test_schema_rejects_unknown_fields_and_no_workflow_compatibility_surface_exists() -> None:
    detail = build_task_detail(
        task=_task(),
        program_runs=(),
        query=TaskDetailQuery(actor_ref=OWNER, task_id="task-1"),
    )
    payload = TaskDetailRead.model_validate(detail).model_dump(mode="json")
    payload["workflow_run_id"] = "legacy"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        TaskDetailRead.model_validate(payload)
    path = TaskDetailPathParams(task_id=" task-1 ")
    assert path.to_application_query(actor_ref=OWNER).actor_ref == OWNER
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        TaskDetailPathParams.model_validate({"task_id": "task-1", "actor_ref": OUTSIDER})

    application_source = (
        REPOSITORY_ROOT / "apps/api/app/application/task_detail.py"
    ).read_text(encoding="utf-8")
    schema_source = (REPOSITORY_ROOT / "apps/api/app/schemas/task_detail.py").read_text(
        encoding="utf-8"
    )
    assert "app.models.workflow" not in application_source
    assert "Workflow" not in application_source
    assert "workflow_run" not in schema_source.lower()
