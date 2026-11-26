"""ProgramRun 纯领域契约的 Pydantic schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.domain.program_run import (
    FailureCategory,
    FindingSeverity,
    InputSnapshotRef,
    LogLevel,
    ProgramAttemptStatus,
    ProgramRun,
    ProgramRunCreateSpec,
    ProgramRunStatus,
    QueueSpec,
    RunnerRef,
    RunnerType,
    create_or_reuse_program_run,
)


class ProgramRunContractModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class RunnerRefRead(ProgramRunContractModel):
    runner_type: RunnerType
    name: str
    version: str

    def to_domain(self) -> RunnerRef:
        return RunnerRef(
            runner_type=self.runner_type,
            name=self.name,
            version=self.version,
        )


class InputSnapshotRefRead(ProgramRunContractModel):
    owner: str
    object_type: str
    object_id: str
    version: str
    content_hash: str

    def to_domain(self) -> InputSnapshotRef:
        return InputSnapshotRef(
            owner=self.owner,
            object_type=self.object_type,
            object_id=self.object_id,
            version=self.version,
            content_hash=self.content_hash,
        )


class QueueSpecRead(ProgramRunContractModel):
    name: str
    priority: int
    scheduled_at: datetime

    def to_domain(self) -> QueueSpec:
        return QueueSpec(
            name=self.name,
            priority=self.priority,
            scheduled_at=self.scheduled_at,
        )


class LeaseRead(ProgramRunContractModel):
    worker_ref: str
    token_hash: str
    acquired_at: datetime
    expires_at: datetime
    heartbeat_at: datetime


class RunProgressRead(ProgramRunContractModel):
    percent: int
    phase: str
    message: str
    updated_at: datetime


class RunLogEntryRead(ProgramRunContractModel):
    sequence: int
    level: LogLevel
    message: str
    occurred_at: datetime


class ArtifactReferenceRead(ProgramRunContractModel):
    artifact_id: str
    kind: str
    uri: str
    media_type: str
    content_hash: str
    size_bytes: int
    created_at: datetime
    verified: bool


class RunFindingRead(ProgramRunContractModel):
    finding_id: str
    severity: FindingSeverity
    code: str
    summary: str
    evidence_refs: tuple[str, ...]
    occurred_at: datetime


class RunCheckpointRead(ProgramRunContractModel):
    sequence: int
    payload_ref: str
    content_hash: str
    previous_hash: str | None
    committed_at: datetime


class RunFailureRead(ProgramRunContractModel):
    category: FailureCategory
    code: str
    summary: str
    retryable: bool
    occurred_at: datetime


class CancelRequestRead(ProgramRunContractModel):
    request_id: str
    actor_ref: str
    reason: str
    requested_at: datetime


class ProgramAttemptRead(ProgramRunContractModel):
    retry_not_before: datetime | None = None
    number: int
    status: ProgramAttemptStatus
    queue: QueueSpecRead
    queued_at: datetime
    lease: LeaseRead | None
    started_at: datetime | None
    finished_at: datetime | None
    failure: RunFailureRead | None


class ProgramRunRead(ProgramRunContractModel):
    run_id: str
    owner_ref: str
    task_id: str | None
    domain_run_ref: str | None
    runner: RunnerRefRead
    input_snapshots: tuple[InputSnapshotRefRead, ...]
    configuration_hash: str
    environment_hash: str
    fingerprint: str
    queue: QueueSpecRead
    idempotency_namespace: str
    idempotency_key: str
    correlation_id: str
    automation_plan_ref: str | None
    retry_of_run_id: str | None
    max_attempts: int
    required_artifact_kinds: frozenset[str]
    status: ProgramRunStatus
    progress: RunProgressRead
    logs: tuple[RunLogEntryRead, ...]
    artifacts: tuple[ArtifactReferenceRead, ...]
    findings: tuple[RunFindingRead, ...]
    attempts: tuple[ProgramAttemptRead, ...]
    failures: tuple[RunFailureRead, ...]
    checkpoint: RunCheckpointRead | None
    cancel_request: CancelRequestRead | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime
    lock_version: int


class ProgramRunCreateCommand(ProgramRunContractModel):
    """创建命令只接收冻结执行请求，不接收状态、进度或业务结果。"""

    owner_ref: str
    task_id: str | None
    domain_run_ref: str | None
    runner: RunnerRefRead
    input_snapshots: tuple[InputSnapshotRefRead, ...]
    configuration_hash: str
    environment_hash: str
    queue: QueueSpecRead
    idempotency_namespace: str
    idempotency_key: str
    correlation_id: str
    automation_plan_ref: str | None
    max_attempts: int
    required_artifact_kinds: frozenset[str]

    def to_domain(self) -> ProgramRunCreateSpec:
        return ProgramRunCreateSpec(
            owner_ref=self.owner_ref,
            task_id=self.task_id,
            domain_run_ref=self.domain_run_ref,
            runner=self.runner.to_domain(),
            input_snapshots=tuple(item.to_domain() for item in self.input_snapshots),
            configuration_hash=self.configuration_hash,
            environment_hash=self.environment_hash,
            queue=self.queue.to_domain(),
            idempotency_namespace=self.idempotency_namespace,
            idempotency_key=self.idempotency_key,
            correlation_id=self.correlation_id,
            automation_plan_ref=self.automation_plan_ref,
            max_attempts=self.max_attempts,
            required_artifact_kinds=self.required_artifact_kinds,
        )

    def create_or_reuse(
        self,
        *,
        existing: ProgramRun | None,
        run_id: str,
        created_at: datetime,
    ) -> ProgramRun:
        return create_or_reuse_program_run(
            self.to_domain(),
            existing=existing,
            run_id=run_id,
            created_at=created_at,
        )


__all__ = (
    "ArtifactReferenceRead",
    "CancelRequestRead",
    "InputSnapshotRefRead",
    "LeaseRead",
    "ProgramAttemptRead",
    "ProgramRunCreateCommand",
    "ProgramRunRead",
    "QueueSpecRead",
    "RunCheckpointRead",
    "RunFailureRead",
    "RunFindingRead",
    "RunLogEntryRead",
    "RunProgressRead",
    "RunnerRefRead",
)
