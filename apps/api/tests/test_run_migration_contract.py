from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from app.domain.program_run import FailureCategory, ProgramRunStatus
from app.domain.run_migration import (
    LegacyInputEvidence,
    LegacyRunSnapshot,
    LegacyRunSource,
    plan_legacy_run_migration,
)
from app.domain.task import TaskStatus

FIXTURE_PATH = (
    Path(__file__).parent / "fixtures/wealth_os/run_migration/legacy-runs.json"
)
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _snapshots() -> dict[str, LegacyRunSnapshot]:
    raw_items = cast(list[dict[str, Any]], json.loads(FIXTURE_PATH.read_text(encoding="utf-8")))
    snapshots: dict[str, LegacyRunSnapshot] = {}
    for item in raw_items:
        input_items = cast(list[dict[str, str | None]], item.pop("input_evidence", []))
        case = cast(str, item.pop("case"))
        source_type = cast(LegacyRunSource, item.pop("source_type"))
        snapshots[case] = LegacyRunSnapshot(
            source_type=source_type,
            input_evidence=tuple(
                LegacyInputEvidence(
                    owner=cast(str, value["owner"]),
                    object_type=cast(str, value["object_type"]),
                    object_id=cast(str, value["object_id"]),
                    version=value.get("version"),
                    content_hash=value.get("content_hash"),
                )
                for value in input_items
            ),
            **item,
        )
    return snapshots


def test_completed_workflow_maps_to_task_without_copying_business_result() -> None:
    plan = plan_legacy_run_migration(
        _snapshots()["completed-workflow-with-rejected-business-result"]
    )

    assert plan.target == "Task"
    assert plan.cardinality == "one_to_many"
    assert plan.disposition == "migrate_then_delete"
    assert plan.program_run is None
    assert plan.task is not None
    assert plan.task.status is TaskStatus.COMPLETED
    assert plan.task.ignored_business_result_status == "REJECTED"
    assert plan.task.evidence_complete


def test_waiting_human_workflow_keeps_explicit_waiting_reason() -> None:
    plan = plan_legacy_run_migration(_snapshots()["waiting-human-workflow"])

    assert plan.task is not None
    assert plan.task.status is TaskStatus.WAITING_HUMAN
    assert plan.task.waiting_reason == "等待用户确认候选调整。"
    assert plan.task.evidence_complete


def test_failed_job_maps_to_failed_program_run_with_complete_evidence() -> None:
    plan = plan_legacy_run_migration(_snapshots()["failed-job-with-complete-evidence"])

    assert plan.target == "ProgramRun"
    assert plan.cardinality == "one_to_one"
    assert plan.disposition == "cut_over_then_delete"
    assert plan.program_run is not None
    assert plan.program_run.status is ProgramRunStatus.FAILED
    assert plan.program_run.failure_category is FailureCategory.PROGRAM
    assert plan.program_run.evidence_complete
    assert len(plan.program_run.input_snapshots) == 1


def test_cancelled_data_run_maps_program_status_but_retains_domain_run() -> None:
    plan = plan_legacy_run_migration(_snapshots()["cancelled-data-run"])

    assert plan.target == "ProgramRun"
    assert plan.disposition == "retain_domain_run"
    assert plan.retained_domain_run_ref == "data_run:data-cancelled-001"
    assert not plan.source_is_delete_candidate
    assert plan.program_run is not None
    assert plan.program_run.status is ProgramRunStatus.CANCELLED
    assert plan.program_run.domain_run_ref == plan.retained_domain_run_ref


def test_incomplete_job_evidence_is_reported_and_never_fabricated() -> None:
    plan = plan_legacy_run_migration(_snapshots()["job-with-incomplete-input-evidence"])

    assert plan.program_run is not None
    assert plan.program_run.status is ProgramRunStatus.SUCCEEDED
    assert not plan.program_run.evidence_complete
    assert plan.program_run.input_snapshots == ()
    assert set(plan.program_run.missing_evidence) == {
        "runner_version",
        "configuration_hash",
        "environment_hash",
        "idempotency_key",
        "input_evidence[0].version",
    }


def test_research_run_references_linked_job_instead_of_creating_second_program_run() -> None:
    plan = plan_legacy_run_migration(
        _snapshots()["research-run-reuses-linked-job-program-run"]
    )

    assert plan.target == "DomainRunReference"
    assert plan.cardinality == "reference_only"
    assert plan.program_run is None
    assert plan.referenced_program_run_source == "JobRun:job-failed-001"
    assert plan.retained_domain_run_ref == "research_run:research-completed-001"


def test_waiting_state_without_reason_and_unknown_states_fail_closed() -> None:
    waiting = LegacyRunSnapshot(
        source_type="WorkflowRun",
        source_id="workflow-missing-reason",
        status="WAITING_HUMAN",
        owner_ref="user:fixture",
    )
    waiting_plan = plan_legacy_run_migration(waiting)
    assert waiting_plan.task is not None
    assert waiting_plan.task.missing_evidence == ("waiting_reason",)

    with pytest.raises(ValueError, match="未知 JobRun 状态"):
        plan_legacy_run_migration(
            LegacyRunSnapshot(
                source_type="JobRun",
                source_id="job-unknown",
                status="completed",
                owner_ref="user:fixture",
            )
        )


def test_retired_workflow_runtime_product_surface_is_physically_absent() -> None:
    removed_paths = (
        "apps/api/app/api/v1/workflows.py",
        "apps/api/app/schemas/workflow.py",
        "apps/api/app/services/workflows.py",
        "apps/api/tests/test_workflow_api.py",
    )
    assert all(not (REPOSITORY_ROOT / path).exists() for path in removed_paths)

    main_source = (REPOSITORY_ROOT / "apps/api/app/main.py").read_text(encoding="utf-8")
    assert "workflows_router" not in main_source
    assert '"name": "workflows"' not in main_source
