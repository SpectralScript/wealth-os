from __future__ import annotations

import ast
from itertools import product
from pathlib import Path

import pytest

from app.domain.data import (
    ASSET_MATERIALIZATION_TRANSITIONS,
    EXECUTION_ATTEMPT_TRANSITIONS,
    RUN_TRANSITIONS,
    TASK_TRANSITIONS,
    AssetMaterializationState,
    AssetMaterializationStatus,
    DefinitionLifecycle,
    DefinitionStatus,
    DefinitionValidationMode,
    ExecutionAttemptState,
    ExecutionAttemptStatus,
    MaterializationKind,
    RunIntent,
    RunState,
    RunStatus,
    RunTarget,
    SelectionMode,
    StateTransitionError,
    TaskState,
    TaskStatus,
    TriggerOrigin,
    definition_transition_table,
    stable_hash,
)

STATE_MACHINE_SOURCE = Path(__file__).parents[1] / "app/domain/data/state_machines.py"


@pytest.mark.parametrize(
    "mode",
    list(DefinitionValidationMode),
)
def test_definition_transition_tables_cover_every_status(
    mode: DefinitionValidationMode,
) -> None:
    table = definition_transition_table(mode)

    assert set(table) == set(DefinitionStatus)
    assert all(target in DefinitionStatus for targets in table.values() for target in targets)


@pytest.mark.parametrize(
    ("statuses", "table"),
    [
        (RunStatus, RUN_TRANSITIONS),
        (TaskStatus, TASK_TRANSITIONS),
        (ExecutionAttemptStatus, EXECUTION_ATTEMPT_TRANSITIONS),
        (AssetMaterializationStatus, ASSET_MATERIALIZATION_TRANSITIONS),
    ],
)
def test_runtime_transition_tables_cover_every_status(
    statuses: type[RunStatus | TaskStatus | ExecutionAttemptStatus | AssetMaterializationStatus],
    table: object,
) -> None:
    assert set(table) == set(statuses)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("mode", "preflight"),
    [
        (DefinitionValidationMode.VALIDATE, DefinitionStatus.VALIDATING),
        (DefinitionValidationMode.TEST, DefinitionStatus.TESTING),
    ],
)
def test_definition_lifecycle_requires_preflight_and_freezes_active_versions(
    mode: DefinitionValidationMode,
    preflight: DefinitionStatus,
) -> None:
    draft = DefinitionLifecycle(mode=mode)
    checking = draft.transition(preflight)
    active = checking.transition(DefinitionStatus.ACTIVE)
    deprecated = active.transition(DefinitionStatus.DEPRECATED)
    retired = deprecated.transition(DefinitionStatus.RETIRED)

    assert draft.editable
    assert not checking.editable
    assert not active.editable
    assert retired.terminal
    with pytest.raises(StateTransitionError):
        draft.transition(DefinitionStatus.ACTIVE)
    with pytest.raises(StateTransitionError):
        active.transition(DefinitionStatus.DRAFT)
    with pytest.raises(StateTransitionError):
        retired.transition(DefinitionStatus.DRAFT)


def test_definition_preflight_failure_returns_to_draft_without_activating() -> None:
    lifecycle = DefinitionLifecycle(mode=DefinitionValidationMode.VALIDATE).transition(
        DefinitionStatus.VALIDATING
    )

    retryable_draft = lifecycle.transition(DefinitionStatus.DRAFT)

    assert retryable_draft == DefinitionLifecycle(mode=DefinitionValidationMode.VALIDATE)


def test_definition_mode_rejects_the_other_preflight_state() -> None:
    with pytest.raises(ValueError, match="不能处于 testing"):
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=DefinitionStatus.TESTING,
        )
    with pytest.raises(ValueError, match="不能处于 validating"):
        DefinitionLifecycle(
            mode=DefinitionValidationMode.TEST,
            status=DefinitionStatus.VALIDATING,
        )


def test_run_happy_path_preserves_the_single_orchestration_state_machine() -> None:
    state = RunState()
    for target in (
        RunStatus.PLANNING,
        RunStatus.WAITING_QUOTA,
        RunStatus.RUNNING,
        RunStatus.VALIDATING,
        RunStatus.PUBLISHING,
        RunStatus.SUCCEEDED,
    ):
        state = state.transition(target)

    assert state == RunState(status=RunStatus.SUCCEEDED)
    assert state.terminal
    assert not state.can_cancel


def test_run_can_skip_waiting_quota_but_cannot_skip_validation_or_publishing() -> None:
    planning = RunState().transition(RunStatus.PLANNING)
    running = planning.transition(RunStatus.RUNNING)

    with pytest.raises(StateTransitionError):
        running.transition(RunStatus.SUCCEEDED)
    with pytest.raises(StateTransitionError):
        running.transition(RunStatus.PUBLISHING)


def test_quality_blocked_is_a_terminal_data_result_only_from_validation() -> None:
    validating = RunState(status=RunStatus.VALIDATING)
    blocked = validating.transition(RunStatus.QUALITY_BLOCKED)

    assert blocked.terminal
    assert blocked.status is RunStatus.QUALITY_BLOCKED
    assert not blocked.degraded
    with pytest.raises(StateTransitionError):
        RunState(status=RunStatus.RUNNING).transition(RunStatus.QUALITY_BLOCKED)


def test_degraded_is_only_succeeded_with_frozen_reasons() -> None:
    publishing = RunState(status=RunStatus.PUBLISHING)
    succeeded = publishing.transition(
        RunStatus.SUCCEEDED,
        degraded=True,
        degradation_reasons=("使用备用来源。", "覆盖率低于首选目标。"),
    )

    assert succeeded.degraded
    assert succeeded.degradation_reasons == (
        "使用备用来源。",
        "覆盖率低于首选目标。",
    )
    with pytest.raises(ValueError, match="succeeded"):
        RunState(status=RunStatus.RUNNING, degraded=True, degradation_reasons=("原因",))
    with pytest.raises(ValueError, match="必须冻结原因"):
        RunState(status=RunStatus.SUCCEEDED, degraded=True)
    with pytest.raises(ValueError, match="非 degraded"):
        RunState(
            status=RunStatus.SUCCEEDED,
            degraded=False,
            degradation_reasons=("原因",),
        )


def test_every_active_run_can_cancel_without_mutating_committed_evidence() -> None:
    cancellable = {
        status for status, targets in RUN_TRANSITIONS.items() if RunStatus.CANCELLED in targets
    }

    assert cancellable == {
        RunStatus.QUEUED,
        RunStatus.PLANNING,
        RunStatus.WAITING_QUOTA,
        RunStatus.RUNNING,
        RunStatus.VALIDATING,
        RunStatus.PUBLISHING,
    }
    for status in cancellable:
        parent = RunState(status=status)
        cancelled = parent.transition(RunStatus.CANCELLED)
        assert cancelled.terminal
        assert parent.status is status


@pytest.mark.parametrize(
    "status",
    [
        RunStatus.FAILED,
        RunStatus.CANCELLED,
        RunStatus.QUALITY_BLOCKED,
    ],
)
def test_rerun_creates_a_new_queued_state_for_retryable_terminal_runs(
    status: RunStatus,
) -> None:
    parent = RunState(status=status)

    rerun = parent.create_rerun()

    assert rerun == RunState(status=RunStatus.QUEUED)
    assert rerun is not parent
    assert parent.status is status


@pytest.mark.parametrize(
    "status",
    [
        RunStatus.QUEUED,
        RunStatus.PLANNING,
        RunStatus.WAITING_QUOTA,
        RunStatus.RUNNING,
        RunStatus.VALIDATING,
        RunStatus.PUBLISHING,
        RunStatus.SUCCEEDED,
    ],
)
def test_nonretryable_runs_cannot_use_failure_rerun(status: RunStatus) -> None:
    with pytest.raises(StateTransitionError):
        RunState(status=status).create_rerun()


def test_task_retry_reuses_task_state_and_appends_a_new_execution_attempt() -> None:
    task = TaskState().transition(TaskStatus.READY).transition(TaskStatus.RUNNING)
    first_attempt = (
        ExecutionAttemptState()
        .transition(ExecutionAttemptStatus.RUNNING)
        .transition(ExecutionAttemptStatus.FAILED)
    )

    waiting = task.transition(TaskStatus.WAITING_RETRY)
    running_again = waiting.transition(TaskStatus.READY).transition(TaskStatus.RUNNING)
    second_attempt = ExecutionAttemptState()

    assert first_attempt.terminal
    assert running_again.status is TaskStatus.RUNNING
    assert second_attempt.status is ExecutionAttemptStatus.CLAIMED
    assert not second_attempt.terminal


def test_execution_attempt_is_terminal_after_worker_exit() -> None:
    running = ExecutionAttemptState().transition(ExecutionAttemptStatus.RUNNING)

    for target in (
        ExecutionAttemptStatus.SUCCEEDED,
        ExecutionAttemptStatus.FAILED,
        ExecutionAttemptStatus.CANCELLED,
        ExecutionAttemptStatus.TIMED_OUT,
        ExecutionAttemptStatus.LEASE_EXPIRED,
    ):
        terminal = running.transition(target)
        assert terminal.terminal
        with pytest.raises(StateTransitionError):
            terminal.transition(ExecutionAttemptStatus.RUNNING)


def test_materialization_quality_failure_is_quarantined_not_committed() -> None:
    validating = (
        AssetMaterializationState()
        .transition(AssetMaterializationStatus.WRITING)
        .transition(AssetMaterializationStatus.VALIDATING)
    )

    quarantined = validating.transition(AssetMaterializationStatus.QUARANTINED)
    committed = validating.transition(AssetMaterializationStatus.COMMITTED)

    assert quarantined.terminal
    assert committed.terminal
    with pytest.raises(StateTransitionError):
        quarantined.transition(AssetMaterializationStatus.COMMITTED)


@pytest.mark.parametrize(
    ("state_type", "statuses", "table"),
    [
        (RunState, RunStatus, RUN_TRANSITIONS),
        (TaskState, TaskStatus, TASK_TRANSITIONS),
        (
            ExecutionAttemptState,
            ExecutionAttemptStatus,
            EXECUTION_ATTEMPT_TRANSITIONS,
        ),
        (
            AssetMaterializationState,
            AssetMaterializationStatus,
            ASSET_MATERIALIZATION_TRANSITIONS,
        ),
    ],
)
def test_every_declared_runtime_transition_and_only_it_is_executable(
    state_type: type[RunState | TaskState | ExecutionAttemptState | AssetMaterializationState],
    statuses: type[RunStatus | TaskStatus | ExecutionAttemptStatus | AssetMaterializationStatus],
    table: object,
) -> None:
    for current, target in product(statuses, repeat=2):
        state = state_type(status=current)  # type: ignore[arg-type]
        if target in table[current]:  # type: ignore[index]
            transitioned = state.transition(target)  # type: ignore[arg-type, union-attr]
            assert transitioned.status is target
        else:
            with pytest.raises(StateTransitionError):
                state.transition(target)  # type: ignore[arg-type, union-attr]


def test_run_dimensions_are_orthogonal_and_canonical() -> None:
    hashes = set()
    for trigger, selection, target, kind in product(
        TriggerOrigin,
        SelectionMode,
        RunTarget,
        MaterializationKind,
    ):
        intent = RunIntent(
            trigger_origin=trigger,
            selection_mode=selection,
            run_target=target,
            materialization_kind=kind,
            automation_policy_ref=(
                "policy:daily-bars:3" if trigger is TriggerOrigin.AUTOMATION else None
            ),
        )
        hashes.add(stable_hash(intent))

    expected_count = (
        len(TriggerOrigin) * len(SelectionMode) * len(RunTarget) * len(MaterializationKind)
    )
    assert len(hashes) == expected_count


def test_manual_run_needs_no_temporary_automation_policy() -> None:
    intent = RunIntent(
        trigger_origin=TriggerOrigin.MANUAL,
        selection_mode=SelectionMode.INCREMENTAL,
        run_target=RunTarget.END_TO_END,
        materialization_kind=MaterializationKind.INGESTION,
    )

    assert intent.automation_policy_ref is None
    with pytest.raises(ValueError, match="手工运行"):
        RunIntent(
            trigger_origin=TriggerOrigin.MANUAL,
            selection_mode=SelectionMode.INCREMENTAL,
            run_target=RunTarget.END_TO_END,
            materialization_kind=MaterializationKind.INGESTION,
            automation_policy_ref="temporary-policy",
        )


def test_automation_run_must_freeze_a_policy_reference() -> None:
    with pytest.raises(ValueError, match="必须冻结"):
        RunIntent(
            trigger_origin=TriggerOrigin.AUTOMATION,
            selection_mode=SelectionMode.RANGE,
            run_target=RunTarget.END_TO_END,
            materialization_kind=MaterializationKind.INGESTION,
        )


def test_new_domain_has_no_partial_success_global_ready_or_second_run_status() -> None:
    source = STATE_MACHINE_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    class_names = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}

    assert "partial_success" not in source
    assert "ready" not in {status.value for status in RunStatus}
    assert "JobRunStatus" not in class_names
    assert "PipelineRunStatus" not in class_names
    assert {name for name in class_names if name.endswith("RunStatus")} == {"RunStatus"}


@pytest.mark.parametrize(
    ("state", "target"),
    [
        (RunState(status=RunStatus.SUCCEEDED), RunStatus.RUNNING),
        (TaskState(status=TaskStatus.SUCCEEDED), TaskStatus.RUNNING),
        (
            ExecutionAttemptState(status=ExecutionAttemptStatus.FAILED),
            ExecutionAttemptStatus.RUNNING,
        ),
        (
            AssetMaterializationState(status=AssetMaterializationStatus.COMMITTED),
            AssetMaterializationStatus.WRITING,
        ),
    ],
)
def test_terminal_facts_cannot_be_reopened(state: object, target: object) -> None:
    with pytest.raises(StateTransitionError):
        state.transition(target)  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "state",
    [
        RunState(),
        TaskState(),
        ExecutionAttemptState(),
        AssetMaterializationState(),
    ],
)
def test_state_machines_reject_targets_from_another_enum(state: object) -> None:
    with pytest.raises(TypeError, match="同一枚举"):
        state.transition(DefinitionStatus.ACTIVE)  # type: ignore[attr-defined]
