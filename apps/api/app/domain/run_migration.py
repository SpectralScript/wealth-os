"""旧运行事实到 Task/ProgramRun 的一次性迁移映射。

本模块只产生离线迁移计划，不提供运行时兼容读写、旧状态别名或双写能力。
源记录证据不足时必须显式标记缺口，不能用 payload hash 等近似值伪造输入快照。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.domain.program_run import (
    FailureCategory,
    InputSnapshotRef,
    ProgramRunStatus,
)
from app.domain.task import TaskStatus

type LegacyRunSource = Literal["WorkflowRun", "JobRun", "DataRun", "ResearchRun"]
type MappingCardinality = Literal["one_to_one", "one_to_many", "reference_only"]
type MigrationDisposition = Literal[
    "migrate_then_delete",
    "cut_over_then_delete",
    "retain_domain_run",
]
type MigrationTarget = Literal["Task", "ProgramRun", "DomainRunReference"]

_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_SOURCES = frozenset({"WorkflowRun", "JobRun", "DataRun", "ResearchRun"})

_WORKFLOW_STATUS_MAP = {
    "OPEN": TaskStatus.OPEN,
    "IN_REVIEW": TaskStatus.IN_REVIEW,
    "WAITING_HUMAN": TaskStatus.WAITING_HUMAN,
    "BLOCKED": TaskStatus.BLOCKED,
    "COMPLETED": TaskStatus.COMPLETED,
    "CANCELLED": TaskStatus.CANCELLED,
}
_JOB_STATUS_MAP = {
    "queued": ProgramRunStatus.QUEUED,
    "running": ProgramRunStatus.RUNNING,
    "succeeded": ProgramRunStatus.SUCCEEDED,
    "failed": ProgramRunStatus.FAILED,
    "timed_out": ProgramRunStatus.FAILED,
    "cancelled": ProgramRunStatus.CANCELLED,
}
_DATA_STATUS_MAP = {
    "queued": ProgramRunStatus.QUEUED,
    "planning": ProgramRunStatus.RUNNING,
    "waiting_quota": ProgramRunStatus.RUNNING,
    "running": ProgramRunStatus.RUNNING,
    "validating": ProgramRunStatus.RUNNING,
    "publishing": ProgramRunStatus.RUNNING,
    "succeeded": ProgramRunStatus.SUCCEEDED,
    "failed": ProgramRunStatus.FAILED,
    "quality_blocked": ProgramRunStatus.FAILED,
    "cancelled": ProgramRunStatus.CANCELLED,
}


def _required_text(value: str, *, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label}不能为空。")
    return normalized


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _optional_hash(value: str | None, *, label: str) -> str | None:
    normalized = _optional_text(value)
    if normalized is not None and _HASH_PATTERN.fullmatch(normalized) is None:
        raise ValueError(f"{label}必须是小写 SHA-256。")
    return normalized


@dataclass(frozen=True, slots=True)
class LegacyInputEvidence:
    """历史输入证据；缺字段会阻止 ProgramRun 实体化。"""

    owner: str
    object_type: str
    object_id: str
    version: str | None = None
    content_hash: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "owner", _required_text(self.owner, label="input owner"))
        object.__setattr__(
            self,
            "object_type",
            _required_text(self.object_type, label="input object_type"),
        )
        object.__setattr__(
            self,
            "object_id",
            _required_text(self.object_id, label="input object_id"),
        )
        object.__setattr__(self, "version", _optional_text(self.version))
        object.__setattr__(
            self,
            "content_hash",
            _optional_hash(self.content_hash, label="input content_hash"),
        )

    @property
    def missing_fields(self) -> tuple[str, ...]:
        missing: list[str] = []
        if self.version is None:
            missing.append("version")
        if self.content_hash is None:
            missing.append("content_hash")
        return tuple(missing)

    def to_target(self) -> InputSnapshotRef | None:
        if self.version is None or self.content_hash is None:
            return None
        return InputSnapshotRef(
            owner=self.owner,
            object_type=self.object_type,
            object_id=self.object_id,
            version=self.version,
            content_hash=self.content_hash,
        )


@dataclass(frozen=True, slots=True)
class LegacyRunSnapshot:
    """由只读审计/导出层提供的中立历史快照。"""

    source_type: LegacyRunSource
    source_id: str
    status: str
    owner_ref: str
    runner_name: str | None = None
    runner_version: str | None = None
    input_evidence: tuple[LegacyInputEvidence, ...] = ()
    configuration_hash: str | None = None
    environment_hash: str | None = None
    idempotency_key: str | None = None
    domain_run_id: str | None = None
    linked_job_run_id: str | None = None
    waiting_reason: str | None = None
    business_result_status: str | None = None
    error_code: str | None = None

    def __post_init__(self) -> None:
        if self.source_type not in _SOURCES:
            raise ValueError(f"不支持的历史运行类型：{self.source_type}。")
        object.__setattr__(self, "source_id", _required_text(self.source_id, label="source_id"))
        object.__setattr__(self, "status", _required_text(self.status, label="status"))
        object.__setattr__(self, "owner_ref", _required_text(self.owner_ref, label="owner_ref"))
        for field_name in (
            "runner_name",
            "runner_version",
            "idempotency_key",
            "domain_run_id",
            "linked_job_run_id",
            "waiting_reason",
            "business_result_status",
            "error_code",
        ):
            object.__setattr__(self, field_name, _optional_text(getattr(self, field_name)))
        object.__setattr__(
            self,
            "configuration_hash",
            _optional_hash(self.configuration_hash, label="configuration_hash"),
        )
        object.__setattr__(
            self,
            "environment_hash",
            _optional_hash(self.environment_hash, label="environment_hash"),
        )

    @property
    def source_ref(self) -> str:
        return f"{self.source_type}:{self.source_id}"


@dataclass(frozen=True, slots=True)
class TaskMigrationProjection:
    source_ref: str
    owner_ref: str
    status: TaskStatus
    waiting_reason: str | None
    ignored_business_result_status: str | None
    missing_evidence: tuple[str, ...]

    @property
    def evidence_complete(self) -> bool:
        return not self.missing_evidence


@dataclass(frozen=True, slots=True)
class ProgramRunMigrationProjection:
    source_ref: str
    owner_ref: str
    runner_name: str | None
    runner_version: str | None
    status: ProgramRunStatus
    domain_run_ref: str | None
    input_snapshots: tuple[InputSnapshotRef, ...]
    configuration_hash: str | None
    environment_hash: str | None
    idempotency_key: str | None
    failure_category: FailureCategory | None
    failure_code: str | None
    legacy_status_detail: str | None
    missing_evidence: tuple[str, ...]

    @property
    def evidence_complete(self) -> bool:
        return not self.missing_evidence


@dataclass(frozen=True, slots=True)
class LegacyRunMigrationPlan:
    source_ref: str
    target: MigrationTarget
    cardinality: MappingCardinality
    disposition: MigrationDisposition
    task: TaskMigrationProjection | None = None
    program_run: ProgramRunMigrationProjection | None = None
    referenced_program_run_source: str | None = None
    retained_domain_run_ref: str | None = None
    source_is_delete_candidate: bool = True

    def __post_init__(self) -> None:
        populated = sum(
            item is not None
            for item in (self.task, self.program_run, self.referenced_program_run_source)
        )
        if populated != 1:
            raise ValueError("迁移计划必须且只能声明一个目标事实入口。")


def _missing_program_evidence(snapshot: LegacyRunSnapshot) -> tuple[str, ...]:
    missing: list[str] = []
    for field_name in (
        "runner_name",
        "runner_version",
        "configuration_hash",
        "environment_hash",
        "idempotency_key",
    ):
        if getattr(snapshot, field_name) is None:
            missing.append(field_name)
    if not snapshot.input_evidence:
        missing.append("input_evidence")
    for index, evidence in enumerate(snapshot.input_evidence):
        missing.extend(f"input_evidence[{index}].{field}" for field in evidence.missing_fields)
    return tuple(missing)


def _program_projection(
    snapshot: LegacyRunSnapshot,
    *,
    status: ProgramRunStatus,
    domain_run_ref: str | None,
    failure_category: FailureCategory | None,
    failure_code: str | None,
    legacy_status_detail: str | None,
) -> ProgramRunMigrationProjection:
    missing_evidence = list(_missing_program_evidence(snapshot))
    if failure_category is not None and failure_code is None:
        missing_evidence.append("error_code")
    return ProgramRunMigrationProjection(
        source_ref=snapshot.source_ref,
        owner_ref=snapshot.owner_ref,
        runner_name=snapshot.runner_name,
        runner_version=snapshot.runner_version,
        status=status,
        domain_run_ref=domain_run_ref,
        input_snapshots=tuple(
            target
            for evidence in snapshot.input_evidence
            if (target := evidence.to_target()) is not None
        ),
        configuration_hash=snapshot.configuration_hash,
        environment_hash=snapshot.environment_hash,
        idempotency_key=snapshot.idempotency_key,
        failure_category=failure_category,
        failure_code=failure_code,
        legacy_status_detail=legacy_status_detail,
        missing_evidence=tuple(missing_evidence),
    )


def _map_workflow(snapshot: LegacyRunSnapshot) -> LegacyRunMigrationPlan:
    try:
        status = _WORKFLOW_STATUS_MAP[snapshot.status]
    except KeyError as exc:
        raise ValueError(f"未知 WorkflowRun 状态：{snapshot.status}。") from exc
    missing: tuple[str, ...] = ()
    if status in {TaskStatus.WAITING_HUMAN, TaskStatus.BLOCKED} and snapshot.waiting_reason is None:
        missing = ("waiting_reason",)
    task = TaskMigrationProjection(
        source_ref=snapshot.source_ref,
        owner_ref=snapshot.owner_ref,
        status=status,
        waiting_reason=snapshot.waiting_reason,
        ignored_business_result_status=snapshot.business_result_status,
        missing_evidence=missing,
    )
    return LegacyRunMigrationPlan(
        source_ref=snapshot.source_ref,
        target="Task",
        cardinality="one_to_many",
        disposition="migrate_then_delete",
        task=task,
    )


def _map_job(snapshot: LegacyRunSnapshot) -> LegacyRunMigrationPlan:
    try:
        status = _JOB_STATUS_MAP[snapshot.status]
    except KeyError as exc:
        raise ValueError(f"未知 JobRun 状态：{snapshot.status}。") from exc
    failure_category: FailureCategory | None = None
    if snapshot.status == "timed_out":
        failure_category = FailureCategory.TIMEOUT
    elif status is ProgramRunStatus.FAILED:
        failure_category = FailureCategory.PROGRAM
    projection = _program_projection(
        snapshot,
        status=status,
        domain_run_ref=(
            f"research_run:{snapshot.domain_run_id}" if snapshot.domain_run_id is not None else None
        ),
        failure_category=failure_category,
        failure_code=(
            "legacy_timeout" if snapshot.status == "timed_out" else snapshot.error_code
        ),
        legacy_status_detail=snapshot.status if snapshot.status == "timed_out" else None,
    )
    return LegacyRunMigrationPlan(
        source_ref=snapshot.source_ref,
        target="ProgramRun",
        cardinality="one_to_one",
        disposition="cut_over_then_delete",
        program_run=projection,
    )


def _map_data(snapshot: LegacyRunSnapshot) -> LegacyRunMigrationPlan:
    try:
        status = _DATA_STATUS_MAP[snapshot.status]
    except KeyError as exc:
        raise ValueError(f"未知 DataRun 状态：{snapshot.status}。") from exc
    domain_run_ref = f"data_run:{snapshot.source_id}"
    failure_category = (
        FailureCategory.PROGRAM if status is ProgramRunStatus.FAILED else None
    )
    projection = _program_projection(
        snapshot,
        status=status,
        domain_run_ref=domain_run_ref,
        failure_category=failure_category,
        failure_code=(
            "data_quality_blocked"
            if snapshot.status == "quality_blocked"
            else snapshot.error_code
        ),
        legacy_status_detail=(snapshot.status if snapshot.status == "quality_blocked" else None),
    )
    return LegacyRunMigrationPlan(
        source_ref=snapshot.source_ref,
        target="ProgramRun",
        cardinality="one_to_one",
        disposition="retain_domain_run",
        program_run=projection,
        retained_domain_run_ref=domain_run_ref,
        source_is_delete_candidate=False,
    )


def _map_research(snapshot: LegacyRunSnapshot) -> LegacyRunMigrationPlan:
    if snapshot.linked_job_run_id is None:
        raise ValueError("ResearchRun 缺少 linked_job_run_id，不能伪造第二个 ProgramRun。")
    domain_run_ref = f"research_run:{snapshot.source_id}"
    return LegacyRunMigrationPlan(
        source_ref=snapshot.source_ref,
        target="DomainRunReference",
        cardinality="reference_only",
        disposition="retain_domain_run",
        referenced_program_run_source=f"JobRun:{snapshot.linked_job_run_id}",
        retained_domain_run_ref=domain_run_ref,
        source_is_delete_candidate=False,
    )


def plan_legacy_run_migration(snapshot: LegacyRunSnapshot) -> LegacyRunMigrationPlan:
    """返回单个旧运行事实的一次性迁移计划。"""

    if snapshot.source_type == "WorkflowRun":
        return _map_workflow(snapshot)
    if snapshot.source_type == "JobRun":
        return _map_job(snapshot)
    if snapshot.source_type == "DataRun":
        return _map_data(snapshot)
    return _map_research(snapshot)
