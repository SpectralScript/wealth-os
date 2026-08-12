"""Task/ProgramRun 任务详情的无持久化读模型。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Literal

from app.domain.program_run import (
    ArtifactReference,
    FindingSeverity,
    InputSnapshotRef,
    LogLevel,
    ProgramRun,
    ProgramRunStatus,
)
from app.domain.task import (
    Task,
    TaskAction,
    TaskActionKind,
    TaskPermission,
    TaskPriority,
    TaskStatus,
    TaskTimelineEventType,
    WaitingReasonKind,
)

type TaskDetailEvidenceState = Literal["complete", "missing", "restricted"]
type TaskDetailActionAvailability = Literal["available", "summary_only"]

_EVIDENCE_STATES: frozenset[str] = frozenset({"complete", "missing", "restricted"})
_LATEST_LOG_LIMIT = 5


class TaskDetailNotFoundError(LookupError):
    """Task 不存在，或 actor 无权查看；刻意不区分两种情况。"""


class TaskDetailIntegrityError(ValueError):
    """详情投影输入违反目标事实唯一性。"""


def _required_text(value: str, *, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label}不能为空。")
    return normalized


def _aware(value: datetime, *, label: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label}必须包含时区。")
    return value


def input_evidence_key(item: InputSnapshotRef) -> str:
    """生成输入解析器使用的稳定键；该键不会出现在受限响应中。"""

    return ":".join((item.owner, item.object_type, item.object_id, item.version))


def artifact_evidence_key(run_id: str, artifact_id: str) -> str:
    """生成产物解析器使用的稳定键，避免不同运行的 artifact_id 冲突。"""

    normalized_run_id = _required_text(run_id, label="run_id")
    normalized_artifact_id = _required_text(artifact_id, label="artifact_id")
    return f"{normalized_run_id}:{normalized_artifact_id}"


def _frozen_evidence_states(
    values: Mapping[str, TaskDetailEvidenceState],
    *,
    label: str,
) -> Mapping[str, TaskDetailEvidenceState]:
    normalized: dict[str, TaskDetailEvidenceState] = {}
    for raw_key, state in values.items():
        key = _required_text(raw_key, label=f"{label} key")
        if state not in _EVIDENCE_STATES:
            raise ValueError(f"{label} 包含未知证据状态：{state}。")
        normalized[key] = state
    return MappingProxyType(normalized)


@dataclass(frozen=True, slots=True)
class TaskDetailQuery:
    actor_ref: str
    task_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "actor_ref", _required_text(self.actor_ref, label="actor_ref"))
        object.__setattr__(self, "task_id", _required_text(self.task_id, label="task_id"))


@dataclass(frozen=True, slots=True)
class TaskDetailEvidenceAccess:
    """上游证据解析结果；未登记的引用默认缺失，不能默认视作可读。"""

    input_states: Mapping[str, TaskDetailEvidenceState]
    artifact_states: Mapping[str, TaskDetailEvidenceState]
    finding_reference_states: Mapping[str, TaskDetailEvidenceState]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "input_states",
            _frozen_evidence_states(self.input_states, label="input_states"),
        )
        object.__setattr__(
            self,
            "artifact_states",
            _frozen_evidence_states(self.artifact_states, label="artifact_states"),
        )
        object.__setattr__(
            self,
            "finding_reference_states",
            _frozen_evidence_states(
                self.finding_reference_states,
                label="finding_reference_states",
            ),
        )

    @classmethod
    def fail_closed(cls) -> TaskDetailEvidenceAccess:
        return cls(input_states={}, artifact_states={}, finding_reference_states={})

    def input_state(self, item: InputSnapshotRef) -> TaskDetailEvidenceState:
        return self.input_states.get(input_evidence_key(item), "missing")

    def artifact_state(
        self,
        *,
        run_id: str,
        artifact_id: str,
    ) -> TaskDetailEvidenceState:
        return self.artifact_states.get(artifact_evidence_key(run_id, artifact_id), "missing")

    def finding_reference_state(self, evidence_ref: str) -> TaskDetailEvidenceState:
        return self.finding_reference_states.get(evidence_ref, "missing")


@dataclass(frozen=True, slots=True)
class TaskDetailBusinessObject:
    owner: str
    object_type: str
    object_id: str
    version: str | None
    href: str


@dataclass(frozen=True, slots=True)
class TaskDetailActionSummary:
    key: str
    label: str
    kind: str
    target: str | None
    availability: TaskDetailActionAvailability


@dataclass(frozen=True, slots=True)
class TaskDetailWaitingReason:
    kind: WaitingReasonKind
    code: str
    summary: str
    owner_ref: str
    since: datetime
    expected_resume_at: datetime | None


@dataclass(frozen=True, slots=True)
class TaskDetailTimelineEvent:
    event_id: str
    event_type: TaskTimelineEventType
    actor_ref: str
    message: str
    occurred_at: datetime
    from_status: TaskStatus | None
    to_status: TaskStatus

    def __post_init__(self) -> None:
        _aware(self.occurred_at, label="timeline occurred_at")


@dataclass(frozen=True, slots=True)
class TaskDetailInput:
    position: int
    owner: str | None
    object_type: str | None
    object_id: str | None
    version: str | None
    content_hash: str | None
    evidence_state: TaskDetailEvidenceState
    evidence_summary: str

    def __post_init__(self) -> None:
        visible_values = (
            self.owner,
            self.object_type,
            self.object_id,
            self.version,
            self.content_hash,
        )
        if self.evidence_state == "restricted" and any(item is not None for item in visible_values):
            raise ValueError("受限输入不得暴露稳定引用或 hash。")


@dataclass(frozen=True, slots=True)
class TaskDetailArtifact:
    position: int
    artifact_id: str | None
    kind: str
    uri: str | None
    media_type: str | None
    content_hash: str | None
    size_bytes: int | None
    created_at: datetime | None
    verified: bool | None
    evidence_state: TaskDetailEvidenceState
    evidence_summary: str

    def __post_init__(self) -> None:
        if self.created_at is not None:
            _aware(self.created_at, label="artifact created_at")
        if self.evidence_state != "complete" and any(
            item is not None for item in (self.uri, self.content_hash)
        ):
            raise ValueError("不完整产物不得暴露 URI 或 hash。")


@dataclass(frozen=True, slots=True)
class TaskDetailFinding:
    finding_id: str
    severity: FindingSeverity
    code: str
    summary: str
    evidence_count: int
    evidence_state: TaskDetailEvidenceState
    occurred_at: datetime

    def __post_init__(self) -> None:
        _aware(self.occurred_at, label="finding occurred_at")


@dataclass(frozen=True, slots=True)
class TaskDetailLogEntry:
    sequence: int
    level: LogLevel
    message: str
    occurred_at: datetime

    def __post_init__(self) -> None:
        _aware(self.occurred_at, label="log occurred_at")


@dataclass(frozen=True, slots=True)
class TaskDetailLogSummary:
    total_count: int
    warning_count: int
    error_count: int
    latest_entries: tuple[TaskDetailLogEntry, ...]


@dataclass(frozen=True, slots=True)
class TaskDetailFailure:
    category: str
    code: str
    summary: str
    retryable: bool
    occurred_at: datetime

    def __post_init__(self) -> None:
        _aware(self.occurred_at, label="failure occurred_at")


@dataclass(frozen=True, slots=True)
class TaskDetailProgramRun:
    run_id: str
    owner_ref: str
    program_run_status: ProgramRunStatus
    progress_percent: int
    progress_phase: str
    status_summary: str
    current_attempt: int
    max_attempts: int
    inputs: tuple[TaskDetailInput, ...]
    artifacts: tuple[TaskDetailArtifact, ...]
    findings: tuple[TaskDetailFinding, ...]
    log_summary: TaskDetailLogSummary
    failure: TaskDetailFailure | None
    actions: tuple[TaskDetailActionSummary, ...]
    evidence_state: TaskDetailEvidenceState
    evidence_summary: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime

    def __post_init__(self) -> None:
        for field_name in ("created_at", "started_at", "finished_at", "updated_at"):
            value = getattr(self, field_name)
            if value is not None:
                _aware(value, label=field_name)


@dataclass(frozen=True, slots=True)
class TaskDetail:
    task_id: str
    title: str
    description: str
    owner_ref: str
    priority: TaskPriority
    task_status: TaskStatus
    business_object: TaskDetailBusinessObject
    source_ref: str
    waiting_reason: TaskDetailWaitingReason | None
    actions: tuple[TaskDetailActionSummary, ...]
    timeline: tuple[TaskDetailTimelineEvent, ...]
    program_runs: tuple[TaskDetailProgramRun, ...]
    due_at: datetime | None
    remind_at: datetime | None
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        for field_name in ("due_at", "remind_at", "created_at", "updated_at"):
            value = getattr(self, field_name)
            if value is not None:
                _aware(value, label=field_name)


def _business_object(task: Task) -> TaskDetailBusinessObject:
    return TaskDetailBusinessObject(
        owner=task.business_object.owner,
        object_type=task.business_object.object_type,
        object_id=task.business_object.object_id,
        version=task.business_object.version,
        href=task.business_object.href,
    )


def _action_summary(action: TaskAction) -> TaskDetailActionSummary:
    if action.kind is TaskActionKind.NAVIGATE:
        return TaskDetailActionSummary(
            key=action.key,
            label=action.label,
            kind=action.kind.value,
            target=action.target,
            availability="available",
        )
    return TaskDetailActionSummary(
        key=action.key,
        label=action.label,
        kind=action.kind.value,
        target=None,
        availability="summary_only",
    )


def _program_actions(run: ProgramRun) -> tuple[TaskDetailActionSummary, ...]:
    if run.status in {ProgramRunStatus.QUEUED, ProgramRunStatus.RUNNING}:
        return (
            TaskDetailActionSummary(
                key="request-cancel",
                label="请求取消运行",
                kind="PROGRAM_RUN_COMMAND",
                target=None,
                availability="summary_only",
            ),
        )
    if run.status in {ProgramRunStatus.FAILED, ProgramRunStatus.CANCELLED}:
        return (
            TaskDetailActionSummary(
                key="create-recovery-run",
                label="创建恢复运行",
                kind="PROGRAM_RUN_COMMAND",
                target=None,
                availability="summary_only",
            ),
        )
    return ()


def _project_input(
    item: InputSnapshotRef,
    *,
    position: int,
    access: TaskDetailEvidenceAccess,
) -> TaskDetailInput:
    state = access.input_state(item)
    if state == "complete":
        return TaskDetailInput(
            position=position,
            owner=item.owner,
            object_type=item.object_type,
            object_id=item.object_id,
            version=item.version,
            content_hash=item.content_hash,
            evidence_state=state,
            evidence_summary="冻结输入引用已解析且可读。",
        )
    if state == "restricted":
        return TaskDetailInput(
            position=position,
            owner=None,
            object_type=None,
            object_id=None,
            version=None,
            content_hash=None,
            evidence_state=state,
            evidence_summary="冻结输入存在，但当前 actor 无权读取。",
        )
    return TaskDetailInput(
        position=position,
        owner=item.owner,
        object_type=item.object_type,
        object_id=item.object_id,
        version=item.version,
        content_hash=None,
        evidence_state=state,
        evidence_summary="冻结输入引用无法解析，未把引用视作可用证据。",
    )


def _project_artifact(
    item: ArtifactReference,
    *,
    run_id: str,
    position: int,
    access: TaskDetailEvidenceAccess,
) -> TaskDetailArtifact:
    resolved_state = access.artifact_state(run_id=run_id, artifact_id=item.artifact_id)
    state: TaskDetailEvidenceState = resolved_state if item.verified else "missing"
    if state == "complete":
        return TaskDetailArtifact(
            position=position,
            artifact_id=item.artifact_id,
            kind=item.kind,
            uri=item.uri,
            media_type=item.media_type,
            content_hash=item.content_hash,
            size_bytes=item.size_bytes,
            created_at=item.created_at,
            verified=item.verified,
            evidence_state=state,
            evidence_summary="产物已解析并通过完整性验证。",
        )
    return TaskDetailArtifact(
        position=position,
        artifact_id=item.artifact_id if state == "missing" else None,
        kind=item.kind,
        uri=None,
        media_type=item.media_type if state == "missing" else None,
        content_hash=None,
        size_bytes=item.size_bytes if state == "missing" else None,
        created_at=item.created_at if state == "missing" else None,
        verified=item.verified if state == "missing" else None,
        evidence_state=state,
        evidence_summary=(
            "产物引用无法解析或未通过完整性验证。"
            if state == "missing"
            else "产物存在，但当前 actor 无权读取。"
        ),
    )


def _missing_required_artifact(*, position: int, kind: str) -> TaskDetailArtifact:
    return TaskDetailArtifact(
        position=position,
        artifact_id=None,
        kind=kind,
        uri=None,
        media_type=None,
        content_hash=None,
        size_bytes=None,
        created_at=None,
        verified=None,
        evidence_state="missing",
        evidence_summary="运行尚未登记该必需产物。",
    )


def _roll_up_evidence(states: Iterable[TaskDetailEvidenceState]) -> TaskDetailEvidenceState:
    frozen = tuple(states)
    if "restricted" in frozen:
        return "restricted"
    if "missing" in frozen:
        return "missing"
    return "complete"


def _project_findings(
    run: ProgramRun,
    *,
    access: TaskDetailEvidenceAccess,
) -> tuple[TaskDetailFinding, ...]:
    findings = sorted(
        run.findings,
        key=lambda item: (-item.occurred_at.timestamp(), item.finding_id),
    )
    return tuple(
        TaskDetailFinding(
            finding_id=item.finding_id,
            severity=item.severity,
            code=item.code,
            summary=item.summary,
            evidence_count=len(item.evidence_refs),
            evidence_state=_roll_up_evidence(
                access.finding_reference_state(ref) for ref in item.evidence_refs
            ),
            occurred_at=item.occurred_at,
        )
        for item in findings
    )


def _log_summary(run: ProgramRun) -> TaskDetailLogSummary:
    latest = tuple(
        TaskDetailLogEntry(
            sequence=item.sequence,
            level=item.level,
            message=item.message,
            occurred_at=item.occurred_at,
        )
        for item in sorted(run.logs, key=lambda item: item.sequence, reverse=True)[
            :_LATEST_LOG_LIMIT
        ]
    )
    return TaskDetailLogSummary(
        total_count=len(run.logs),
        warning_count=sum(item.level is LogLevel.WARNING for item in run.logs),
        error_count=sum(item.level is LogLevel.ERROR for item in run.logs),
        latest_entries=latest,
    )


def _failure(run: ProgramRun) -> TaskDetailFailure | None:
    if not run.failures:
        return None
    item = run.failures[-1]
    return TaskDetailFailure(
        category=item.category.value,
        code=item.code,
        summary=item.summary,
        retryable=item.retryable,
        occurred_at=item.occurred_at,
    )


def _program_run(
    run: ProgramRun,
    *,
    access: TaskDetailEvidenceAccess,
) -> TaskDetailProgramRun:
    inputs = tuple(
        _project_input(item, position=index, access=access)
        for index, item in enumerate(run.input_snapshots, start=1)
    )
    artifacts = [
        _project_artifact(item, run_id=run.run_id, position=index, access=access)
        for index, item in enumerate(run.artifacts, start=1)
    ]
    existing_kinds = {item.kind for item in run.artifacts}
    for kind in sorted(run.required_artifact_kinds - existing_kinds):
        artifacts.append(_missing_required_artifact(position=len(artifacts) + 1, kind=kind))
    findings = _project_findings(run, access=access)
    evidence_states = (
        *(item.evidence_state for item in inputs),
        *(item.evidence_state for item in artifacts),
        *(item.evidence_state for item in findings),
    )
    evidence_state = _roll_up_evidence(evidence_states)
    missing_count = sum(item == "missing" for item in evidence_states)
    restricted_count = sum(item == "restricted" for item in evidence_states)
    if evidence_state == "complete":
        evidence_summary = "运行输入、产物和 finding 证据均完整可读。"
    else:
        evidence_summary = f"运行证据包含 {missing_count} 项缺失、{restricted_count} 项受限。"
    failure = _failure(run)
    status_summary = failure.summary if failure is not None else run.progress.message
    return TaskDetailProgramRun(
        run_id=run.run_id,
        owner_ref=run.owner_ref,
        program_run_status=run.status,
        progress_percent=run.progress.percent,
        progress_phase=run.progress.phase,
        status_summary=status_summary,
        current_attempt=run.current_attempt.number,
        max_attempts=run.max_attempts,
        inputs=inputs,
        artifacts=tuple(artifacts),
        findings=findings,
        log_summary=_log_summary(run),
        failure=failure,
        actions=_program_actions(run),
        evidence_state=evidence_state,
        evidence_summary=evidence_summary,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        updated_at=run.updated_at,
    )


def build_task_detail(
    *,
    task: Task | None,
    program_runs: Iterable[ProgramRun],
    query: TaskDetailQuery,
    evidence_access: TaskDetailEvidenceAccess | None = None,
) -> TaskDetail:
    """组合单个可见 Task 与其 ProgramRun；不存在和无权限返回相同错误。"""

    if (
        task is None
        or task.task_id != query.task_id
        or not task.access_policy.allows(query.actor_ref, TaskPermission.VIEW)
    ):
        raise TaskDetailNotFoundError("任务不存在或不可见。")

    runs = tuple(program_runs)
    run_ids = [item.run_id for item in runs]
    if len(run_ids) != len(set(run_ids)):
        raise TaskDetailIntegrityError("ProgramRun ID 重复，无法生成可信详情。")
    related_runs = sorted(
        (item for item in runs if item.task_id == task.task_id),
        key=lambda item: (-item.updated_at.timestamp(), item.run_id),
    )
    access = evidence_access or TaskDetailEvidenceAccess.fail_closed()
    actions = task.recovery_actions
    if not actions and task.next_action is not None:
        actions = (task.next_action,)
    timeline = tuple(
        TaskDetailTimelineEvent(
            event_id=item.event_id,
            event_type=item.event_type,
            actor_ref=item.actor_ref,
            message=item.message,
            occurred_at=item.occurred_at,
            from_status=item.from_status,
            to_status=item.to_status,
        )
        for item in sorted(
            task.timeline,
            key=lambda item: (-item.occurred_at.timestamp(), item.event_id),
        )
    )
    waiting_reason = (
        TaskDetailWaitingReason(
            kind=task.waiting_reason.kind,
            code=task.waiting_reason.code,
            summary=task.waiting_reason.summary,
            owner_ref=task.waiting_reason.owner_ref,
            since=task.waiting_reason.since,
            expected_resume_at=task.waiting_reason.expected_resume_at,
        )
        if task.waiting_reason is not None
        else None
    )
    return TaskDetail(
        task_id=task.task_id,
        title=task.title,
        description=task.description,
        owner_ref=task.owner_ref,
        priority=task.priority,
        task_status=task.status,
        business_object=_business_object(task),
        source_ref=task.trigger.source_ref,
        waiting_reason=waiting_reason,
        actions=tuple(_action_summary(item) for item in actions),
        timeline=timeline,
        program_runs=tuple(_program_run(item, access=access) for item in related_runs),
        due_at=task.due_at,
        remind_at=task.remind_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


__all__ = (
    "TaskDetail",
    "TaskDetailActionAvailability",
    "TaskDetailActionSummary",
    "TaskDetailArtifact",
    "TaskDetailBusinessObject",
    "TaskDetailEvidenceAccess",
    "TaskDetailEvidenceState",
    "TaskDetailFailure",
    "TaskDetailFinding",
    "TaskDetailInput",
    "TaskDetailIntegrityError",
    "TaskDetailLogEntry",
    "TaskDetailLogSummary",
    "TaskDetailNotFoundError",
    "TaskDetailProgramRun",
    "TaskDetailQuery",
    "TaskDetailTimelineEvent",
    "TaskDetailWaitingReason",
    "artifact_evidence_key",
    "build_task_detail",
    "input_evidence_key",
)
