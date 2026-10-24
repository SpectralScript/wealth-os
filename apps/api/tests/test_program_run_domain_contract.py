from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.domain.program_run import (
    PROGRAM_RUN_TRANSITIONS,
    ArtifactReference,
    CancelRequest,
    FailureCategory,
    FindingSeverity,
    IdempotencyConflictError,
    InputSnapshotRef,
    Lease,
    LogLevel,
    ProgramAttemptStatus,
    ProgramRun,
    ProgramRunConcurrencyError,
    ProgramRunCreateSpec,
    ProgramRunStatus,
    ProgramRunTransitionError,
    QueueSpec,
    RunCheckpoint,
    RunFailure,
    RunFinding,
    RunLogEntry,
    RunnerRef,
    RunnerType,
    create_or_reuse_program_run,
)
from app.schemas.program_run import ProgramRunCreateCommand, ProgramRunRead

NOW = datetime(2026, 8, 12, 10, tzinfo=UTC)
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64


def _spec(**overrides: object) -> ProgramRunCreateSpec:
    values: dict[str, object] = {
        "owner_ref": "user:owner",
        "task_id": "task-quant-experiment-001",
        "domain_run_ref": "quant:backtest-run-001",
        "runner": RunnerRef(
            runner_type=RunnerType.MODEL,
            name="python-backtest",
            version="2026.08.12",
        ),
        "input_snapshots": (
            InputSnapshotRef(
                owner="data",
                object_type="dataset_snapshot",
                object_id="dataset-snapshot-001",
                version="17",
                content_hash=HASH_A,
            ),
        ),
        "configuration_hash": HASH_B,
        "environment_hash": HASH_C,
        "queue": QueueSpec(
            name="research",
            priority=50,
            scheduled_at=NOW,
        ),
        "idempotency_namespace": "quant-experiment",
        "idempotency_key": "experiment-001-version-3",
        "correlation_id": "correlation-quant-001",
        "automation_plan_ref": "automation-plan:weekly-quant-001",
        "max_attempts": 2,
        "required_artifact_kinds": frozenset({"metrics", "report"}),
    }
    values.update(overrides)
    return ProgramRunCreateSpec(**values)  # type: ignore[arg-type]


def _run(**spec_overrides: object) -> ProgramRun:
    return create_or_reuse_program_run(
        _spec(**spec_overrides),
        existing=None,
        run_id="program-run-001",
        created_at=NOW,
    )


def _lease(*, attempt: int = 1, acquired_at: datetime = NOW + timedelta(minutes=1)) -> Lease:
    return Lease(
        worker_ref=f"worker:quant-{attempt}",
        token_hash=HASH_B,
        acquired_at=acquired_at,
        expires_at=acquired_at + timedelta(minutes=10),
        heartbeat_at=acquired_at,
    )


def _artifact(kind: str) -> ArtifactReference:
    return ArtifactReference(
        artifact_id=f"artifact-{kind}-001",
        kind=kind,
        uri=f"artifact://program-run-001/{kind}.json",
        media_type="application/json",
        content_hash=HASH_C,
        size_bytes=128,
        created_at=NOW + timedelta(minutes=3),
    )


def _claim(run: ProgramRun, *, at: datetime = NOW + timedelta(minutes=1)) -> ProgramRun:
    return run.claim_current_attempt(
        lease=_lease(attempt=run.current_attempt.number, acquired_at=at),
        occurred_at=at,
        expected_version=run.lock_version,
    )


def test_program_run_contract_owns_execution_evidence_not_task_or_business_result() -> None:
    run = _run()
    field_names = {field.name for field in fields(ProgramRun)}

    assert run.status is ProgramRunStatus.QUEUED
    assert run.current_attempt.status is ProgramAttemptStatus.QUEUED
    assert run.task_id == "task-quant-experiment-001"
    assert run.domain_run_ref == "quant:backtest-run-001"
    assert "task_status" not in field_names
    assert "business_status" not in field_names
    assert "business_result" not in field_names
    assert {status.value for status in ProgramRunStatus}.isdisjoint(
        {"OPEN", "IN_REVIEW", "WAITING_HUMAN", "BLOCKED", "COMPLETED"}
    )


def test_program_run_transition_table_is_complete_and_terminal() -> None:
    assert set(PROGRAM_RUN_TRANSITIONS) == set(ProgramRunStatus)
    assert PROGRAM_RUN_TRANSITIONS[ProgramRunStatus.QUEUED] == frozenset(
        {
            ProgramRunStatus.RUNNING,
            ProgramRunStatus.FAILED,
            ProgramRunStatus.CANCELLED,
        }
    )
    assert PROGRAM_RUN_TRANSITIONS[ProgramRunStatus.RUNNING] == frozenset(
        {
            ProgramRunStatus.SUCCEEDED,
            ProgramRunStatus.FAILED,
            ProgramRunStatus.CANCELLED,
        }
    )
    assert all(
        not PROGRAM_RUN_TRANSITIONS[status]
        for status in {
            ProgramRunStatus.SUCCEEDED,
            ProgramRunStatus.FAILED,
            ProgramRunStatus.CANCELLED,
        }
    )


def test_same_idempotency_identity_and_fingerprint_reuses_existing_run() -> None:
    spec = _spec()
    first = create_or_reuse_program_run(
        spec,
        existing=None,
        run_id="program-run-001",
        created_at=NOW,
    )

    reused = create_or_reuse_program_run(
        spec,
        existing=first,
        run_id="must-not-be-used",
        created_at=NOW + timedelta(minutes=1),
    )

    assert reused is first
    assert reused.fingerprint == spec.fingerprint


def test_same_idempotency_key_with_different_fingerprint_is_rejected() -> None:
    existing = _run()
    changed = _spec(configuration_hash="d" * 64)

    with pytest.raises(IdempotencyConflictError, match="fingerprint"):
        create_or_reuse_program_run(
            changed,
            existing=existing,
            run_id="program-run-conflict-001",
            created_at=NOW + timedelta(minutes=1),
        )


def test_claim_records_hashed_lease_and_running_progress() -> None:
    queued = _run()

    running = _claim(queued)

    assert queued.status is ProgramRunStatus.QUEUED
    assert running.status is ProgramRunStatus.RUNNING
    assert running.started_at == NOW + timedelta(minutes=1)
    assert running.current_attempt.lease is not None
    assert running.current_attempt.lease.worker_ref == "worker:quant-1"
    assert "token" not in {field.name for field in fields(Lease)}
    assert running.progress.percent == 0


def test_progress_logs_findings_and_checkpoint_are_immutable_execution_evidence() -> None:
    run = _claim(_run())
    at = NOW + timedelta(minutes=2)
    run = run.update_progress(
        percent=45,
        phase="calculate",
        message="正在计算策略收益。",
        occurred_at=at,
        expected_version=run.lock_version,
    )
    run = run.append_log(
        RunLogEntry(
            sequence=1,
            level=LogLevel.INFO,
            message="已加载固定数据快照。",
            occurred_at=at,
        ),
        expected_version=run.lock_version,
    )
    run = run.add_finding(
        RunFinding(
            finding_id="finding-coverage-001",
            severity=FindingSeverity.WARNING,
            code="coverage-low",
            summary="部分证券缺少估值字段。",
            evidence_refs=("dataset-snapshot-001",),
            occurred_at=at,
        ),
        expected_version=run.lock_version,
    )
    checkpoint = RunCheckpoint(
        sequence=1,
        payload_ref="checkpoint://program-run-001/1",
        content_hash=HASH_A,
        previous_hash=None,
        committed_at=at,
    )
    run = run.commit_checkpoint(checkpoint, expected_version=run.lock_version)

    assert run.progress.percent == 45
    assert run.logs[0].sequence == 1
    assert run.findings[0].code == "coverage-low"
    assert run.checkpoint == checkpoint
    with pytest.raises(FrozenInstanceError):
        checkpoint.sequence = 2  # type: ignore[misc]


def test_retryable_attempt_failure_creates_new_attempt_without_reopening_terminal_run() -> None:
    running = _claim(_run())
    failure = RunFailure(
        category=FailureCategory.INFRASTRUCTURE,
        code="worker-lost",
        summary="Worker 心跳中断。",
        retryable=True,
        occurred_at=NOW + timedelta(minutes=2),
    )

    retrying = running.fail_current_attempt(
        failure,
        retry=True,
        expected_version=running.lock_version,
    )

    assert retrying.status is ProgramRunStatus.RUNNING
    assert tuple(attempt.number for attempt in retrying.attempts) == (1, 2)
    assert retrying.attempts[0].status is ProgramAttemptStatus.FAILED
    assert retrying.attempts[1].status is ProgramAttemptStatus.QUEUED
    assert retrying.failures == (failure,)

    second_running = _claim(retrying, at=NOW + timedelta(minutes=3))
    assert second_running.current_attempt.number == 2
    assert second_running.current_attempt.status is ProgramAttemptStatus.RUNNING


def test_retry_is_rejected_when_failure_is_not_retryable_or_budget_is_exhausted() -> None:
    running = _claim(_run(max_attempts=1))
    failure = RunFailure(
        category=FailureCategory.PROGRAM,
        code="invalid-output",
        summary="输出结构不符合运行契约。",
        retryable=False,
        occurred_at=NOW + timedelta(minutes=2),
    )

    with pytest.raises(ProgramRunTransitionError, match="不可重试"):
        running.fail_current_attempt(
            failure,
            retry=True,
            expected_version=running.lock_version,
        )

    exhausted = running.fail_current_attempt(
        RunFailure(
            category=FailureCategory.INFRASTRUCTURE,
            code="worker-lost",
            summary="Worker 退出。",
            retryable=True,
            occurred_at=NOW + timedelta(minutes=2),
        ),
        retry=False,
        expected_version=running.lock_version,
    )
    assert exhausted.status is ProgramRunStatus.FAILED
    assert exhausted.finished_at == NOW + timedelta(minutes=2)


def test_cancel_request_wins_race_and_stale_or_success_commands_are_rejected() -> None:
    running = _claim(_run())
    version_before_cancel = running.lock_version
    requested = running.request_cancel(
        CancelRequest(
            request_id="cancel-request-001",
            actor_ref="user:owner",
            reason="用户不再需要本次运行。",
            requested_at=NOW + timedelta(minutes=2),
        ),
        expected_version=version_before_cancel,
    )

    with pytest.raises(ProgramRunConcurrencyError, match="版本"):
        requested.add_artifact(
            _artifact("metrics"),
            expected_version=version_before_cancel,
        )
    with pytest.raises(ProgramRunTransitionError, match="取消"):
        requested.succeed(
            occurred_at=NOW + timedelta(minutes=3),
            expected_version=requested.lock_version,
        )

    cancelled = requested.cancel(
        occurred_at=NOW + timedelta(minutes=3),
        expected_version=requested.lock_version,
    )

    assert cancelled.status is ProgramRunStatus.CANCELLED
    assert cancelled.current_attempt.status is ProgramAttemptStatus.CANCELLED
    with pytest.raises(ProgramRunTransitionError, match="CANCELLED"):
        cancelled.request_cancel(
            CancelRequest(
                request_id="cancel-request-002",
                actor_ref="user:owner",
                reason="重复取消终态运行。",
                requested_at=NOW + timedelta(minutes=4),
            ),
            expected_version=cancelled.lock_version,
        )


def test_cancel_after_success_loses_race() -> None:
    run = _claim(_run(required_artifact_kinds=frozenset()))
    succeeded = run.succeed(
        occurred_at=NOW + timedelta(minutes=2),
        expected_version=run.lock_version,
    )

    with pytest.raises(ProgramRunTransitionError, match="SUCCEEDED"):
        succeeded.request_cancel(
            CancelRequest(
                request_id="cancel-too-late-001",
                actor_ref="user:owner",
                reason="完成后才到达的取消。",
                requested_at=NOW + timedelta(minutes=3),
            ),
            expected_version=succeeded.lock_version,
        )


def test_success_requires_complete_verified_artifacts() -> None:
    run = _claim(_run())
    run = run.add_artifact(_artifact("metrics"), expected_version=run.lock_version)

    with pytest.raises(ProgramRunTransitionError, match="report"):
        run.succeed(
            occurred_at=NOW + timedelta(minutes=4),
            expected_version=run.lock_version,
        )

    run = run.add_artifact(_artifact("report"), expected_version=run.lock_version)
    succeeded = run.succeed(
        occurred_at=NOW + timedelta(minutes=4),
        expected_version=run.lock_version,
    )

    assert succeeded.status is ProgramRunStatus.SUCCEEDED
    assert succeeded.progress.percent == 100
    assert succeeded.current_attempt.status is ProgramAttemptStatus.SUCCEEDED
    assert succeeded.finished_at == NOW + timedelta(minutes=4)


def test_failed_run_recovers_as_new_run_and_original_remains_terminal() -> None:
    running = _claim(_run())
    failed = running.fail_current_attempt(
        RunFailure(
            category=FailureCategory.TIMEOUT,
            code="deadline-exceeded",
            summary="运行超过时间预算。",
            retryable=True,
            occurred_at=NOW + timedelta(minutes=2),
        ),
        retry=False,
        expected_version=running.lock_version,
    )

    recovered = failed.create_recovery_run(
        run_id="program-run-recovery-001",
        idempotency_key="experiment-001-recovery-1",
        created_at=NOW + timedelta(minutes=5),
    )

    assert failed.status is ProgramRunStatus.FAILED
    assert recovered.status is ProgramRunStatus.QUEUED
    assert recovered.retry_of_run_id == failed.run_id
    assert recovered.current_attempt.number == 1
    assert recovered.fingerprint == failed.fingerprint
    with pytest.raises(ProgramRunTransitionError, match="终态"):
        failed.create_recovery_run(
            run_id="program-run-invalid-001",
            idempotency_key=failed.idempotency_key,
            created_at=NOW + timedelta(minutes=6),
        )


def test_schema_round_trip_forbids_task_and_business_state() -> None:
    document = ProgramRunRead.model_validate(_run())

    assert document.status is ProgramRunStatus.QUEUED
    assert document.runner.runner_type is RunnerType.MODEL
    assert document.input_snapshots[0].version == "17"
    assert document.model_dump(mode="json")["status"] == "QUEUED"
    assert "task_status" not in ProgramRunRead.model_fields

    payload = document.model_dump()
    payload["business_status"] = "APPROVED"
    with pytest.raises(ValidationError):
        ProgramRunRead.model_validate(payload)


def test_create_command_uses_same_idempotency_resolver() -> None:
    command = ProgramRunCreateCommand.model_validate(_spec())
    first = command.create_or_reuse(
        existing=None,
        run_id="program-run-command-001",
        created_at=NOW,
    )
    reused = command.create_or_reuse(
        existing=first,
        run_id="not-used",
        created_at=NOW + timedelta(minutes=1),
    )

    assert reused is first


def test_raw_lease_token_and_unversioned_input_are_rejected() -> None:
    with pytest.raises(TypeError):
        Lease(  # type: ignore[call-arg]
            worker_ref="worker:bad",
            token="secret-token",
            acquired_at=NOW,
            expires_at=NOW + timedelta(minutes=1),
            heartbeat_at=NOW,
        )
    with pytest.raises(ValueError, match="version"):
        InputSnapshotRef(
            owner="data",
            object_type="dataset_snapshot",
            object_id="dataset-snapshot-unversioned",
            version="",
            content_hash=HASH_A,
        )


def test_recovery_lease_requires_expiry_and_keeps_attempt_identity() -> None:
    running = _claim(_run())
    at = NOW + timedelta(minutes=12)
    lease = Lease("recovery", HASH_C, at, at + timedelta(seconds=30), at)
    with pytest.raises(ProgramRunTransitionError, match="过期"):
        running.reclaim_expired_attempt(
            lease=lease,
            occurred_at=NOW + timedelta(minutes=2),
            expected_version=running.lock_version,
        )
    recovered = running.reclaim_expired_attempt(
        lease=lease, occurred_at=at, expected_version=running.lock_version
    )
    assert len(recovered.attempts) == 1 and recovered.current_attempt.number == 1
    assert recovered.fingerprint == running.fingerprint
    assert recovered.current_attempt.started_at == running.current_attempt.started_at
    assert recovered.current_attempt.lease == lease
    with pytest.raises(ProgramRunConcurrencyError):
        recovered.reclaim_expired_attempt(
            lease=lease, occurred_at=at, expected_version=running.lock_version
        )
