from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from scripts.data_cutover import (
    CutoverOrchestrationError,
    CutoverOrchestrator,
    CutoverStep,
    StepStatus,
)


class RehearsalPort:
    def __init__(
        self,
        *,
        copy_id: str = "production-copy-001",
        fail_at: CutoverStep | None = None,
    ) -> None:
        self.copy_id = copy_id
        self.fail_at = fail_at
        self.calls: list[str] = []

    def _step(self, step: CutoverStep) -> Mapping[str, object]:
        self.calls.append(step.value)
        if self.fail_at is step:
            raise RuntimeError(f"injected:{step.value}")
        return {"step": step.value, "copy": self.copy_id}

    def enter_maintenance(self) -> Mapping[str, object]:
        return self._step(CutoverStep.ENTER_MAINTENANCE)

    def stop_legacy_writers(self) -> Mapping[str, object]:
        return {
            **self._step(CutoverStep.STOP_LEGACY_WRITERS),
            "scheduler": "stopped",
            "worker": "stopped",
            "api_writes": "blocked",
        }

    def create_restore_point(self) -> Mapping[str, object]:
        return {
            **self._step(CutoverStep.CREATE_RESTORE_POINT),
            "database_backup_ref": f"backup://{self.copy_id}/pre-cutover",
            "database_backup_hash": "sha256:backup",
            "artifact_ref": "registry://wealth-quant:legacy",
        }

    def final_incremental_export(self) -> Mapping[str, object]:
        return self._step(CutoverStep.FINAL_INCREMENTAL_EXPORT)

    def import_control_plane(self) -> Mapping[str, object]:
        return self._step(CutoverStep.IMPORT_CONTROL_PLANE)

    def rebuild_data_facts(self) -> Mapping[str, object]:
        return self._step(CutoverStep.REBUILD_DATA_FACTS)

    def validate_target(self) -> Mapping[str, object]:
        return self._step(CutoverStep.VALIDATE_TARGET)

    def switch_application(self) -> Mapping[str, object]:
        return self._step(CutoverStep.SWITCH_APPLICATION)

    def verify_target(self) -> Mapping[str, object]:
        return self._step(CutoverStep.VERIFY_TARGET)

    def leave_maintenance(self) -> Mapping[str, object]:
        return self._step(CutoverStep.LEAVE_MAINTENANCE)

    def restore_legacy(
        self,
        *,
        restore_point: Mapping[str, object],
        source_artifact_ref: str,
    ) -> Mapping[str, object]:
        self.calls.append("restore_legacy")
        return {
            "artifact_ref": source_artifact_ref,
            "database_backup_ref": restore_point["database_backup_ref"],
            "legacy_reads_required": False,
        }


def _orchestrator(
    port: RehearsalPort,
    journal: Path,
    *,
    rehearsal_id: str = "production-copy-rehearsal-001",
) -> CutoverOrchestrator:
    return CutoverOrchestrator(
        port=port,
        journal_path=journal,
        rehearsal_id=rehearsal_id,
        source_artifact_ref="registry://wealth-quant:legacy",
        target_artifact_ref="registry://wealth-quant:data-platform",
    )


def test_first_production_copy_rehearsal_completes(tmp_path: Path) -> None:
    port = RehearsalPort()
    receipt = _orchestrator(port, tmp_path / "journal.json").run()

    assert receipt.succeeded is True
    assert receipt.restored is False
    assert [item.step for item in receipt.steps] == list(CutoverStep)
    assert all(item.status is StepStatus.SUCCEEDED for item in receipt.steps)
    assert port.calls[-1] == CutoverStep.LEAVE_MAINTENANCE.value
    assert (
        json.loads((tmp_path / "journal.json").read_text(encoding="utf-8"))["receipt_hash"]
        == receipt.receipt_hash
    )


def test_second_production_copy_rehearsal_matches_first_runbook(
    tmp_path: Path,
) -> None:
    first = _orchestrator(
        RehearsalPort(copy_id="production-copy-001"),
        tmp_path / "first-journal.json",
        rehearsal_id="production-copy-rehearsal-001",
    ).run()
    second = _orchestrator(
        RehearsalPort(copy_id="production-copy-002"),
        tmp_path / "second-journal.json",
        rehearsal_id="production-copy-rehearsal-002",
    ).run()

    assert [item.step for item in second.steps] == [item.step for item in first.steps]
    assert [item.status for item in second.steps] == [
        item.status for item in first.steps
    ]
    assert second.succeeded is first.succeeded is True
    assert second.restored is first.restored is False
    assert all(
        item.evidence["step"] == item.step.value
        for receipt in (first, second)
        for item in receipt.steps
    )


def test_failure_after_restore_point_restores_whole_legacy_stack(tmp_path: Path) -> None:
    port = RehearsalPort(fail_at=CutoverStep.VERIFY_TARGET)
    journal = tmp_path / "failed-journal.json"

    with pytest.raises(CutoverOrchestrationError, match="整体恢复成功"):
        _orchestrator(port, journal).run()

    receipt = json.loads(journal.read_text(encoding="utf-8"))
    assert receipt["succeeded"] is False
    assert receipt["restored"] is True
    assert port.calls[-1] == "restore_legacy"
    restored = receipt["steps"][-1]
    assert restored["status"] == "restored"
    assert restored["evidence"]["artifact_ref"] == "registry://wealth-quant:legacy"
    assert restored["evidence"]["legacy_reads_required"] is False


def test_existing_rehearsal_journal_is_never_overwritten(tmp_path: Path) -> None:
    journal = tmp_path / "journal.json"
    journal.write_text('{"immutable":true}\n', encoding="utf-8")

    with pytest.raises(CutoverOrchestrationError, match="禁止覆盖"):
        _orchestrator(RehearsalPort(), journal).run()

    assert journal.read_text(encoding="utf-8") == '{"immutable":true}\n'
