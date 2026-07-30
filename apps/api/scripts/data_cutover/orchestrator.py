"""G8 一次性切换状态机；只编排显式端口，不包含生产环境隐式发现。"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from app.domain.data import canonical_json_bytes, stable_hash


class CutoverOrchestrationError(RuntimeError):
    """切换步骤失败且恢复结果已经记录。"""


class CutoverStep(StrEnum):
    ENTER_MAINTENANCE = "enter_maintenance"
    STOP_LEGACY_WRITERS = "stop_legacy_writers"
    CREATE_RESTORE_POINT = "create_restore_point"
    FINAL_INCREMENTAL_EXPORT = "final_incremental_export"
    IMPORT_CONTROL_PLANE = "import_control_plane"
    REBUILD_DATA_FACTS = "rebuild_data_facts"
    VALIDATE_TARGET = "validate_target"
    SWITCH_APPLICATION = "switch_application"
    VERIFY_TARGET = "verify_target"
    LEAVE_MAINTENANCE = "leave_maintenance"


_ORDER = tuple(CutoverStep)


class StepStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    RESTORED = "restored"


@dataclass(frozen=True, slots=True)
class StepEvidence:
    step: CutoverStep
    status: StepStatus
    evidence: Mapping[str, object]
    evidence_hash: str

    @classmethod
    def build(
        cls,
        *,
        step: CutoverStep,
        status: StepStatus,
        evidence: Mapping[str, object],
    ) -> StepEvidence:
        return cls(
            step=step,
            status=status,
            evidence=dict(evidence),
            evidence_hash=str(
                stable_hash(
                    {
                        "step": step.value,
                        "status": status.value,
                        "evidence": evidence,
                    }
                )
            ),
        )

    def to_json(self) -> Mapping[str, object]:
        return {
            "step": self.step.value,
            "status": self.status.value,
            "evidence": self.evidence,
            "evidence_hash": self.evidence_hash,
        }


@dataclass(frozen=True, slots=True)
class CutoverReceipt:
    rehearsal_id: str
    source_artifact_ref: str
    target_artifact_ref: str
    steps: tuple[StepEvidence, ...]
    succeeded: bool
    restored: bool
    receipt_hash: str

    def payload(self) -> Mapping[str, object]:
        return {
            "schema_version": 1,
            "rehearsal_id": self.rehearsal_id,
            "source_artifact_ref": self.source_artifact_ref,
            "target_artifact_ref": self.target_artifact_ref,
            "steps": [item.to_json() for item in self.steps],
            "succeeded": self.succeeded,
            "restored": self.restored,
        }

    def to_json(self) -> Mapping[str, object]:
        return {**self.payload(), "receipt_hash": self.receipt_hash}


class CutoverPort(Protocol):
    """生产实现必须显式实现每个有副作用的边界。"""

    def enter_maintenance(self) -> Mapping[str, object]: ...

    def stop_legacy_writers(self) -> Mapping[str, object]: ...

    def create_restore_point(self) -> Mapping[str, object]: ...

    def final_incremental_export(self) -> Mapping[str, object]: ...

    def import_control_plane(self) -> Mapping[str, object]: ...

    def rebuild_data_facts(self) -> Mapping[str, object]: ...

    def validate_target(self) -> Mapping[str, object]: ...

    def switch_application(self) -> Mapping[str, object]: ...

    def verify_target(self) -> Mapping[str, object]: ...

    def leave_maintenance(self) -> Mapping[str, object]: ...

    def restore_legacy(
        self,
        *,
        restore_point: Mapping[str, object],
        source_artifact_ref: str,
    ) -> Mapping[str, object]: ...


class CutoverOrchestrator:
    def __init__(
        self,
        *,
        port: CutoverPort,
        journal_path: Path,
        rehearsal_id: str,
        source_artifact_ref: str,
        target_artifact_ref: str,
    ) -> None:
        for name, value in (
            ("rehearsal_id", rehearsal_id),
            ("source_artifact_ref", source_artifact_ref),
            ("target_artifact_ref", target_artifact_ref),
        ):
            if not value or value != value.strip():
                raise ValueError(f"{name} 必须非空且无首尾空白。")
        if source_artifact_ref == target_artifact_ref:
            raise ValueError("新旧应用制品引用必须不同。")
        self._port = port
        self._journal_path = journal_path.resolve()
        self._rehearsal_id = rehearsal_id
        self._source_artifact_ref = source_artifact_ref
        self._target_artifact_ref = target_artifact_ref

    def run(self) -> CutoverReceipt:
        if self._journal_path.exists():
            raise CutoverOrchestrationError("演练 journal 已存在，禁止覆盖切换证据。")
        evidence: list[StepEvidence] = []
        restore_point: Mapping[str, object] | None = None
        actions: Mapping[CutoverStep, Callable[[], Mapping[str, object]]] = {
            CutoverStep.ENTER_MAINTENANCE: self._port.enter_maintenance,
            CutoverStep.STOP_LEGACY_WRITERS: self._port.stop_legacy_writers,
            CutoverStep.CREATE_RESTORE_POINT: self._port.create_restore_point,
            CutoverStep.FINAL_INCREMENTAL_EXPORT: self._port.final_incremental_export,
            CutoverStep.IMPORT_CONTROL_PLANE: self._port.import_control_plane,
            CutoverStep.REBUILD_DATA_FACTS: self._port.rebuild_data_facts,
            CutoverStep.VALIDATE_TARGET: self._port.validate_target,
            CutoverStep.SWITCH_APPLICATION: self._port.switch_application,
            CutoverStep.VERIFY_TARGET: self._port.verify_target,
            CutoverStep.LEAVE_MAINTENANCE: self._port.leave_maintenance,
        }
        for step in _ORDER:
            try:
                result = dict(actions[step]())
                if not result:
                    raise CutoverOrchestrationError("步骤未返回可审计证据。")
                if step is CutoverStep.CREATE_RESTORE_POINT:
                    self._validate_restore_point(result)
                    restore_point = result
                evidence.append(
                    StepEvidence.build(
                        step=step,
                        status=StepStatus.SUCCEEDED,
                        evidence=result,
                    )
                )
                self._write_journal(evidence, succeeded=False, restored=False)
            except BaseException as exc:
                evidence.append(
                    StepEvidence.build(
                        step=step,
                        status=StepStatus.FAILED,
                        evidence={
                            "error_type": type(exc).__name__,
                            "error": str(exc),
                        },
                    )
                )
                restored = self._restore(
                    restore_point=restore_point,
                    evidence=evidence,
                )
                self._write_journal(evidence, succeeded=False, restored=restored)
                raise CutoverOrchestrationError(
                    f"切换在 {step.value} 失败；整体恢复" + ("成功。" if restored else "未完成。")
                ) from exc
        return self._write_journal(evidence, succeeded=True, restored=False)

    def _restore(
        self,
        *,
        restore_point: Mapping[str, object] | None,
        evidence: list[StepEvidence],
    ) -> bool:
        if restore_point is None:
            return False
        try:
            result = dict(
                self._port.restore_legacy(
                    restore_point=restore_point,
                    source_artifact_ref=self._source_artifact_ref,
                )
            )
            if (
                result.get("artifact_ref") != self._source_artifact_ref
                or result.get("legacy_reads_required") is not False
            ):
                raise CutoverOrchestrationError("恢复证据没有闭合到旧制品与备份。")
            evidence.append(
                StepEvidence.build(
                    step=CutoverStep.SWITCH_APPLICATION,
                    status=StepStatus.RESTORED,
                    evidence=result,
                )
            )
            return True
        except BaseException as exc:
            evidence.append(
                StepEvidence.build(
                    step=CutoverStep.SWITCH_APPLICATION,
                    status=StepStatus.FAILED,
                    evidence={
                        "restore_error_type": type(exc).__name__,
                        "restore_error": str(exc),
                    },
                )
            )
            return False

    @staticmethod
    def _validate_restore_point(value: Mapping[str, object]) -> None:
        required = {"database_backup_ref", "database_backup_hash", "artifact_ref"}
        if not required.issubset(value) or any(not value[item] for item in required):
            raise CutoverOrchestrationError("恢复点缺少数据库备份、hash 或制品引用。")

    def _write_journal(
        self,
        evidence: list[StepEvidence],
        *,
        succeeded: bool,
        restored: bool,
    ) -> CutoverReceipt:
        payload = {
            "schema_version": 1,
            "rehearsal_id": self._rehearsal_id,
            "source_artifact_ref": self._source_artifact_ref,
            "target_artifact_ref": self._target_artifact_ref,
            "steps": [item.to_json() for item in evidence],
            "succeeded": succeeded,
            "restored": restored,
        }
        receipt = CutoverReceipt(
            rehearsal_id=self._rehearsal_id,
            source_artifact_ref=self._source_artifact_ref,
            target_artifact_ref=self._target_artifact_ref,
            steps=tuple(evidence),
            succeeded=succeeded,
            restored=restored,
            receipt_hash=str(stable_hash(payload)),
        )
        self._journal_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._journal_path.with_suffix(self._journal_path.suffix + ".part")
        temporary.write_bytes(canonical_json_bytes(receipt.to_json()) + b"\n")
        os.replace(temporary, self._journal_path)
        return receipt


__all__ = [
    "CutoverOrchestrationError",
    "CutoverOrchestrator",
    "CutoverPort",
    "CutoverReceipt",
    "CutoverStep",
    "StepEvidence",
    "StepStatus",
]
