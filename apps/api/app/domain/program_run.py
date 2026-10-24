"""跨业务模块的 ProgramRun 纯领域契约。"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType

_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_IDENTITY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}$")


class ProgramRunTransitionError(ValueError):
    """请求了 ProgramRun 未声明的状态变化或恢复动作。"""


class ProgramRunConcurrencyError(ValueError):
    """领域命令基于过期的 ProgramRun 版本。"""


class IdempotencyConflictError(ValueError):
    """相同幂等身份对应了不同执行 fingerprint。"""


class ProgramRunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ProgramAttemptStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class RunnerType(StrEnum):
    PROGRAM = "PROGRAM"
    MODEL = "MODEL"
    AI = "AI"
    CONNECTOR = "CONNECTOR"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class FindingSeverity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class FailureCategory(StrEnum):
    INPUT = "INPUT"
    INFRASTRUCTURE = "INFRASTRUCTURE"
    TIMEOUT = "TIMEOUT"
    PROGRAM = "PROGRAM"
    PERMISSION = "PERMISSION"


def _frozen_transition_table(
    table: dict[ProgramRunStatus, set[ProgramRunStatus]],
) -> Mapping[ProgramRunStatus, frozenset[ProgramRunStatus]]:
    return MappingProxyType({status: frozenset(targets) for status, targets in table.items()})


PROGRAM_RUN_TRANSITIONS: Mapping[ProgramRunStatus, frozenset[ProgramRunStatus]] = (
    _frozen_transition_table(
        {
            ProgramRunStatus.QUEUED: {
                ProgramRunStatus.RUNNING,
                ProgramRunStatus.FAILED,
                ProgramRunStatus.CANCELLED,
            },
            ProgramRunStatus.RUNNING: {
                ProgramRunStatus.SUCCEEDED,
                ProgramRunStatus.FAILED,
                ProgramRunStatus.CANCELLED,
            },
            ProgramRunStatus.SUCCEEDED: set(),
            ProgramRunStatus.FAILED: set(),
            ProgramRunStatus.CANCELLED: set(),
        }
    )
)

TERMINAL_PROGRAM_RUN_STATUSES = frozenset(
    {
        ProgramRunStatus.SUCCEEDED,
        ProgramRunStatus.FAILED,
        ProgramRunStatus.CANCELLED,
    }
)


def _require_text(value: str, *, label: str, maximum: int = 500) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label}不能为空。")
    if len(normalized) > maximum:
        raise ValueError(f"{label}不能超过 {maximum} 个字符。")
    return normalized


def _require_identity(value: str, *, label: str) -> str:
    normalized = _require_text(value, label=label, maximum=256)
    if _IDENTITY_PATTERN.fullmatch(normalized) is None:
        raise ValueError(f"{label}必须是稳定标识。")
    return normalized


def _require_hash(value: str, *, label: str) -> str:
    if _HASH_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{label}必须是小写 SHA-256。")
    return value


def _require_aware(value: datetime, *, label: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label}必须包含时区。")
    return value


@dataclass(frozen=True, slots=True)
class RunnerRef:
    runner_type: RunnerType
    name: str
    version: str

    def __post_init__(self) -> None:
        if not isinstance(self.runner_type, RunnerType):
            raise TypeError("runner_type 必须是 RunnerType。")
        object.__setattr__(self, "name", _require_identity(self.name, label="runner name"))
        object.__setattr__(
            self,
            "version",
            _require_identity(self.version, label="runner version"),
        )


@dataclass(frozen=True, slots=True)
class InputSnapshotRef:
    owner: str
    object_type: str
    object_id: str
    version: str
    content_hash: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "owner", _require_identity(self.owner, label="input owner"))
        object.__setattr__(
            self,
            "object_type",
            _require_identity(self.object_type, label="input object_type"),
        )
        object.__setattr__(
            self,
            "object_id",
            _require_identity(self.object_id, label="input object_id"),
        )
        object.__setattr__(
            self,
            "version",
            _require_identity(self.version, label="input version"),
        )
        object.__setattr__(
            self,
            "content_hash",
            _require_hash(self.content_hash, label="input content_hash"),
        )

    def canonical_value(self) -> dict[str, str]:
        return {
            "owner": self.owner,
            "object_type": self.object_type,
            "object_id": self.object_id,
            "version": self.version,
            "content_hash": self.content_hash,
        }


@dataclass(frozen=True, slots=True)
class QueueSpec:
    name: str
    priority: int
    scheduled_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _require_identity(self.name, label="queue name"))
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise TypeError("queue priority 必须是整数。")
        if not 0 <= self.priority <= 100:
            raise ValueError("queue priority 必须在 0 到 100 之间。")
        _require_aware(self.scheduled_at, label="queue scheduled_at")


@dataclass(frozen=True, slots=True)
class Lease:
    """Worker lease；只保存 token hash，不保存原始凭据。"""

    worker_ref: str
    token_hash: str
    acquired_at: datetime
    expires_at: datetime
    heartbeat_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "worker_ref",
            _require_identity(self.worker_ref, label="lease worker_ref"),
        )
        object.__setattr__(
            self,
            "token_hash",
            _require_hash(self.token_hash, label="lease token_hash"),
        )
        for field_name in ("acquired_at", "expires_at", "heartbeat_at"):
            _require_aware(getattr(self, field_name), label=f"lease {field_name}")
        if self.expires_at <= self.acquired_at:
            raise ValueError("lease expires_at 必须晚于 acquired_at。")
        if not self.acquired_at <= self.heartbeat_at < self.expires_at:
            raise ValueError("lease heartbeat_at 必须位于有效租约内。")

    def heartbeat(self, *, occurred_at: datetime, expires_at: datetime) -> Lease:
        _require_aware(occurred_at, label="heartbeat occurred_at")
        _require_aware(expires_at, label="heartbeat expires_at")
        if occurred_at <= self.heartbeat_at or occurred_at >= self.expires_at:
            raise ValueError("heartbeat 必须严格前进且发生在当前 lease 到期前。")
        if expires_at <= self.expires_at or expires_at <= occurred_at:
            raise ValueError("续租后的 expires_at 必须严格前进。")
        return replace(self, heartbeat_at=occurred_at, expires_at=expires_at)


@dataclass(frozen=True, slots=True)
class RunProgress:
    percent: int
    phase: str
    message: str
    updated_at: datetime

    def __post_init__(self) -> None:
        if isinstance(self.percent, bool) or not isinstance(self.percent, int):
            raise TypeError("progress percent 必须是整数。")
        if not 0 <= self.percent <= 100:
            raise ValueError("progress percent 必须在 0 到 100 之间。")
        object.__setattr__(self, "phase", _require_identity(self.phase, label="progress phase"))
        object.__setattr__(
            self,
            "message",
            _require_text(self.message, label="progress message", maximum=1000),
        )
        _require_aware(self.updated_at, label="progress updated_at")


@dataclass(frozen=True, slots=True)
class RunLogEntry:
    sequence: int
    level: LogLevel
    message: str
    occurred_at: datetime

    def __post_init__(self) -> None:
        if (
            isinstance(self.sequence, bool)
            or not isinstance(self.sequence, int)
            or self.sequence < 1
        ):
            raise ValueError("log sequence 必须是正整数。")
        if not isinstance(self.level, LogLevel):
            raise TypeError("log level 必须是 LogLevel。")
        object.__setattr__(
            self,
            "message",
            _require_text(self.message, label="log message", maximum=4000),
        )
        _require_aware(self.occurred_at, label="log occurred_at")


@dataclass(frozen=True, slots=True)
class ArtifactReference:
    artifact_id: str
    kind: str
    uri: str
    media_type: str
    content_hash: str
    size_bytes: int
    created_at: datetime
    verified: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "artifact_id",
            _require_identity(self.artifact_id, label="artifact_id"),
        )
        object.__setattr__(self, "kind", _require_identity(self.kind, label="artifact kind"))
        uri = _require_text(self.uri, label="artifact uri", maximum=1000)
        if "://" not in uri:
            raise ValueError("artifact uri 必须包含明确 scheme。")
        object.__setattr__(self, "uri", uri)
        object.__setattr__(
            self,
            "media_type",
            _require_text(self.media_type, label="artifact media_type", maximum=160),
        )
        object.__setattr__(
            self,
            "content_hash",
            _require_hash(self.content_hash, label="artifact content_hash"),
        )
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int):
            raise TypeError("artifact size_bytes 必须是整数。")
        if self.size_bytes < 0:
            raise ValueError("artifact size_bytes 不能为负数。")
        _require_aware(self.created_at, label="artifact created_at")
        if not isinstance(self.verified, bool):
            raise TypeError("artifact verified 必须是 bool。")


@dataclass(frozen=True, slots=True)
class RunFinding:
    finding_id: str
    severity: FindingSeverity
    code: str
    summary: str
    evidence_refs: tuple[str, ...]
    occurred_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "finding_id",
            _require_identity(self.finding_id, label="finding_id"),
        )
        if not isinstance(self.severity, FindingSeverity):
            raise TypeError("finding severity 必须是 FindingSeverity。")
        object.__setattr__(self, "code", _require_identity(self.code, label="finding code"))
        object.__setattr__(
            self,
            "summary",
            _require_text(self.summary, label="finding summary", maximum=2000),
        )
        evidence_refs = tuple(
            _require_identity(item, label="finding evidence_ref") for item in self.evidence_refs
        )
        if len(evidence_refs) != len(set(evidence_refs)):
            raise ValueError("finding evidence_refs 不能重复。")
        object.__setattr__(self, "evidence_refs", evidence_refs)
        _require_aware(self.occurred_at, label="finding occurred_at")


@dataclass(frozen=True, slots=True)
class RunCheckpoint:
    sequence: int
    payload_ref: str
    content_hash: str
    previous_hash: str | None
    committed_at: datetime

    def __post_init__(self) -> None:
        if (
            isinstance(self.sequence, bool)
            or not isinstance(self.sequence, int)
            or self.sequence < 1
        ):
            raise ValueError("checkpoint sequence 必须是正整数。")
        payload_ref = _require_text(self.payload_ref, label="checkpoint payload_ref", maximum=1000)
        if "://" not in payload_ref:
            raise ValueError("checkpoint payload_ref 必须包含明确 scheme。")
        object.__setattr__(self, "payload_ref", payload_ref)
        object.__setattr__(
            self,
            "content_hash",
            _require_hash(self.content_hash, label="checkpoint content_hash"),
        )
        if self.previous_hash is not None:
            object.__setattr__(
                self,
                "previous_hash",
                _require_hash(self.previous_hash, label="checkpoint previous_hash"),
            )
        _require_aware(self.committed_at, label="checkpoint committed_at")


@dataclass(frozen=True, slots=True)
class RunFailure:
    category: FailureCategory
    code: str
    summary: str
    retryable: bool
    occurred_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.category, FailureCategory):
            raise TypeError("failure category 必须是 FailureCategory。")
        object.__setattr__(self, "code", _require_identity(self.code, label="failure code"))
        object.__setattr__(
            self,
            "summary",
            _require_text(self.summary, label="failure summary", maximum=4000),
        )
        if not isinstance(self.retryable, bool):
            raise TypeError("failure retryable 必须是 bool。")
        _require_aware(self.occurred_at, label="failure occurred_at")


@dataclass(frozen=True, slots=True)
class CancelRequest:
    request_id: str
    actor_ref: str
    reason: str
    requested_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "request_id",
            _require_identity(self.request_id, label="cancel request_id"),
        )
        object.__setattr__(
            self,
            "actor_ref",
            _require_identity(self.actor_ref, label="cancel actor_ref"),
        )
        object.__setattr__(
            self,
            "reason",
            _require_text(self.reason, label="cancel reason", maximum=1000),
        )
        _require_aware(self.requested_at, label="cancel requested_at")


@dataclass(frozen=True, slots=True)
class ProgramAttempt:
    number: int
    status: ProgramAttemptStatus
    queue: QueueSpec
    queued_at: datetime
    lease: Lease | None = None
    started_at: datetime | None = None
    retry_not_before: datetime | None = None
    finished_at: datetime | None = None
    failure: RunFailure | None = None

    def __post_init__(self) -> None:
        if isinstance(self.number, bool) or not isinstance(self.number, int) or self.number < 1:
            raise ValueError("attempt number 必须是正整数。")
        if not isinstance(self.status, ProgramAttemptStatus):
            raise TypeError("attempt status 必须是 ProgramAttemptStatus。")
        _require_aware(self.queued_at, label="attempt queued_at")
        if self.retry_not_before is not None:
            _require_aware(self.retry_not_before, label="retry_not_before")
            if self.retry_not_before < self.queued_at:
                raise ValueError("重试时间不能早于入队时间。")
        for field_name in ("started_at", "finished_at"):
            value = getattr(self, field_name)
            if value is not None:
                _require_aware(value, label=f"attempt {field_name}")
        terminal = self.status in {
            ProgramAttemptStatus.SUCCEEDED,
            ProgramAttemptStatus.FAILED,
            ProgramAttemptStatus.CANCELLED,
        }
        if terminal != (self.finished_at is not None):
            raise ValueError("attempt 终态必须保存 finished_at，活动态不得保存。")
        if self.status is ProgramAttemptStatus.QUEUED:
            if self.lease is not None or self.started_at is not None or self.failure is not None:
                raise ValueError("queued attempt 不能保存 lease、started_at 或 failure。")
        elif self.status is ProgramAttemptStatus.RUNNING:
            if self.lease is None or self.started_at is None or self.failure is not None:
                raise ValueError("running attempt 必须保存 lease/started_at 且不能保存 failure。")
        elif self.status is ProgramAttemptStatus.SUCCEEDED:
            if self.lease is None or self.started_at is None or self.failure is not None:
                raise ValueError("succeeded attempt 必须来自已启动 attempt 且不能保存 failure。")
        elif self.status is ProgramAttemptStatus.FAILED:
            if self.failure is None:
                raise ValueError("failed attempt 必须保存 failure。")
        elif self.failure is not None:
            raise ValueError("cancelled attempt 不能把取消伪装为 failure。")
        if self.started_at is not None and self.started_at < self.queued_at:
            raise ValueError("attempt started_at 不能早于 queued_at。")
        if self.finished_at is not None:
            lower_bound = self.started_at or self.queued_at
            if self.finished_at < lower_bound:
                raise ValueError("attempt finished_at 不能早于开始时间。")


def _calculate_fingerprint(
    *,
    runner: RunnerRef,
    domain_run_ref: str | None,
    input_snapshots: tuple[InputSnapshotRef, ...],
    configuration_hash: str,
    environment_hash: str,
) -> str:
    payload = {
        "runner": {
            "runner_type": runner.runner_type.value,
            "name": runner.name,
            "version": runner.version,
        },
        "domain_run_ref": domain_run_ref,
        "input_snapshots": [item.canonical_value() for item in input_snapshots],
        "configuration_hash": configuration_hash,
        "environment_hash": environment_hash,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ProgramRunCreateSpec:
    owner_ref: str
    task_id: str | None
    domain_run_ref: str | None
    runner: RunnerRef
    input_snapshots: tuple[InputSnapshotRef, ...]
    configuration_hash: str
    environment_hash: str
    queue: QueueSpec
    idempotency_namespace: str
    idempotency_key: str
    correlation_id: str
    automation_plan_ref: str | None
    max_attempts: int
    required_artifact_kinds: frozenset[str]
    fingerprint: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "owner_ref",
            _require_identity(self.owner_ref, label="owner_ref"),
        )
        if self.task_id is not None:
            object.__setattr__(
                self,
                "task_id",
                _require_identity(self.task_id, label="task_id"),
            )
        if self.domain_run_ref is not None:
            object.__setattr__(
                self,
                "domain_run_ref",
                _require_identity(self.domain_run_ref, label="domain_run_ref"),
            )
        if not isinstance(self.runner, RunnerRef):
            raise TypeError("runner 必须是 RunnerRef。")
        inputs = tuple(self.input_snapshots)
        if not inputs:
            raise ValueError("ProgramRun 必须冻结至少一个输入快照。")
        if any(not isinstance(item, InputSnapshotRef) for item in inputs):
            raise TypeError("input_snapshots 只能包含 InputSnapshotRef。")
        input_keys = {
            (item.owner, item.object_type, item.object_id, item.version) for item in inputs
        }
        if len(input_keys) != len(inputs):
            raise ValueError("input_snapshots 不能重复稳定版本引用。")
        object.__setattr__(self, "input_snapshots", inputs)
        object.__setattr__(
            self,
            "configuration_hash",
            _require_hash(self.configuration_hash, label="configuration_hash"),
        )
        object.__setattr__(
            self,
            "environment_hash",
            _require_hash(self.environment_hash, label="environment_hash"),
        )
        if not isinstance(self.queue, QueueSpec):
            raise TypeError("queue 必须是 QueueSpec。")
        for field_name in ("idempotency_namespace", "idempotency_key", "correlation_id"):
            object.__setattr__(
                self,
                field_name,
                _require_identity(getattr(self, field_name), label=field_name),
            )
        if self.automation_plan_ref is not None:
            object.__setattr__(
                self,
                "automation_plan_ref",
                _require_identity(self.automation_plan_ref, label="automation_plan_ref"),
            )
        if (
            isinstance(self.max_attempts, bool)
            or not isinstance(self.max_attempts, int)
            or not 1 <= self.max_attempts <= 100
        ):
            raise ValueError("max_attempts 必须在 1 到 100 之间。")
        artifact_kinds = frozenset(
            _require_identity(item, label="required artifact kind")
            for item in self.required_artifact_kinds
        )
        object.__setattr__(self, "required_artifact_kinds", artifact_kinds)
        object.__setattr__(
            self,
            "fingerprint",
            _calculate_fingerprint(
                runner=self.runner,
                domain_run_ref=self.domain_run_ref,
                input_snapshots=inputs,
                configuration_hash=self.configuration_hash,
                environment_hash=self.environment_hash,
            ),
        )


@dataclass(frozen=True, slots=True)
class ProgramRun:
    run_id: str
    owner_ref: str
    task_id: str | None
    domain_run_ref: str | None
    runner: RunnerRef
    input_snapshots: tuple[InputSnapshotRef, ...]
    configuration_hash: str
    environment_hash: str
    fingerprint: str
    queue: QueueSpec
    idempotency_namespace: str
    idempotency_key: str
    correlation_id: str
    automation_plan_ref: str | None
    retry_of_run_id: str | None
    max_attempts: int
    required_artifact_kinds: frozenset[str]
    status: ProgramRunStatus
    progress: RunProgress
    logs: tuple[RunLogEntry, ...]
    artifacts: tuple[ArtifactReference, ...]
    findings: tuple[RunFinding, ...]
    attempts: tuple[ProgramAttempt, ...]
    failures: tuple[RunFailure, ...]
    checkpoint: RunCheckpoint | None
    cancel_request: CancelRequest | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime
    lock_version: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "run_id", _require_identity(self.run_id, label="run_id"))
        spec = ProgramRunCreateSpec(
            owner_ref=self.owner_ref,
            task_id=self.task_id,
            domain_run_ref=self.domain_run_ref,
            runner=self.runner,
            input_snapshots=self.input_snapshots,
            configuration_hash=self.configuration_hash,
            environment_hash=self.environment_hash,
            queue=self.queue,
            idempotency_namespace=self.idempotency_namespace,
            idempotency_key=self.idempotency_key,
            correlation_id=self.correlation_id,
            automation_plan_ref=self.automation_plan_ref,
            max_attempts=self.max_attempts,
            required_artifact_kinds=self.required_artifact_kinds,
        )
        for field_name in (
            "owner_ref",
            "task_id",
            "domain_run_ref",
            "input_snapshots",
            "configuration_hash",
            "environment_hash",
            "idempotency_namespace",
            "idempotency_key",
            "correlation_id",
            "automation_plan_ref",
            "required_artifact_kinds",
        ):
            object.__setattr__(self, field_name, getattr(spec, field_name))
        if self.fingerprint != spec.fingerprint:
            raise ValueError("ProgramRun fingerprint 与冻结执行请求不一致。")
        if self.retry_of_run_id is not None:
            object.__setattr__(
                self,
                "retry_of_run_id",
                _require_identity(self.retry_of_run_id, label="retry_of_run_id"),
            )
            if self.retry_of_run_id == self.run_id:
                raise ValueError("ProgramRun 不能把自身作为 retry_of_run_id。")
        if not isinstance(self.status, ProgramRunStatus):
            raise TypeError("status 必须是 ProgramRunStatus。")
        for field_name in ("logs", "artifacts", "findings", "attempts", "failures"):
            object.__setattr__(self, field_name, tuple(getattr(self, field_name)))
        expected_types = {
            "logs": RunLogEntry,
            "artifacts": ArtifactReference,
            "findings": RunFinding,
            "attempts": ProgramAttempt,
            "failures": RunFailure,
        }
        for field_name, expected_type in expected_types.items():
            if any(not isinstance(item, expected_type) for item in getattr(self, field_name)):
                raise TypeError(f"{field_name} 包含错误的值对象类型。")
        if not isinstance(self.progress, RunProgress):
            raise TypeError("progress 必须是 RunProgress。")
        if not self.attempts:
            raise ValueError("ProgramRun 必须至少包含一个 attempt。")
        if tuple(item.number for item in self.attempts) != tuple(range(1, len(self.attempts) + 1)):
            raise ValueError("ProgramRun attempt number 必须从 1 连续递增。")
        if len(self.attempts) > self.max_attempts:
            raise ValueError("ProgramRun attempts 不能超过 max_attempts。")
        if any(item.queue != self.queue for item in self.attempts):
            raise ValueError("ProgramRun attempt 必须使用冻结 queue。")
        if any(item.status is not ProgramAttemptStatus.FAILED for item in self.attempts[:-1]):
            raise ValueError("只有 failed attempt 后才能追加新 attempt。")
        attempt_failures = tuple(
            item.failure for item in self.attempts if item.status is ProgramAttemptStatus.FAILED
        )
        if attempt_failures != self.failures:
            raise ValueError("ProgramRun failures 必须与 failed attempts 一一对应。")
        self._validate_status_alignment()
        if tuple(item.sequence for item in self.logs) != tuple(range(1, len(self.logs) + 1)):
            raise ValueError("ProgramRun log sequence 必须从 1 连续递增。")
        if len({item.artifact_id for item in self.artifacts}) != len(self.artifacts):
            raise ValueError("ProgramRun artifact_id 不能重复。")
        if len({item.uri for item in self.artifacts}) != len(self.artifacts):
            raise ValueError("ProgramRun artifact uri 不能重复。")
        if len({item.finding_id for item in self.findings}) != len(self.findings):
            raise ValueError("ProgramRun finding_id 不能重复。")
        if self.checkpoint is not None and not isinstance(self.checkpoint, RunCheckpoint):
            raise TypeError("checkpoint 必须是 RunCheckpoint 或 None。")
        for field_name in ("created_at", "started_at", "finished_at", "updated_at"):
            value = getattr(self, field_name)
            if value is not None:
                _require_aware(value, label=field_name)
        if self.updated_at < self.created_at:
            raise ValueError("updated_at 不能早于 created_at。")
        if not self.created_at <= self.progress.updated_at <= self.updated_at:
            raise ValueError("progress updated_at 必须位于 ProgramRun 生命周期内。")
        if self.started_at is not None and self.started_at < self.created_at:
            raise ValueError("started_at 不能早于 created_at。")
        terminal = self.status in TERMINAL_PROGRAM_RUN_STATUSES
        if terminal != (self.finished_at is not None):
            raise ValueError("ProgramRun 终态必须保存 finished_at，活动态不得保存。")
        if self.finished_at is not None:
            lower_bound = self.started_at or self.created_at
            if self.finished_at < lower_bound:
                raise ValueError("finished_at 不能早于运行开始时间。")
        evidence_times = (
            *(item.occurred_at for item in self.logs),
            *(item.created_at for item in self.artifacts),
            *(item.occurred_at for item in self.findings),
            *(item.occurred_at for item in self.failures),
        )
        if any(not self.created_at <= item <= self.updated_at for item in evidence_times):
            raise ValueError("ProgramRun 证据时间必须位于当前生命周期内。")
        if self.checkpoint is not None and not (
            self.created_at <= self.checkpoint.committed_at <= self.updated_at
        ):
            raise ValueError("checkpoint committed_at 必须位于 ProgramRun 生命周期内。")
        if self.cancel_request is not None and not (
            self.created_at <= self.cancel_request.requested_at <= self.updated_at
        ):
            raise ValueError("cancel requested_at 必须位于 ProgramRun 生命周期内。")
        if self.status is ProgramRunStatus.CANCELLED and self.cancel_request is None:
            raise ValueError("cancelled ProgramRun 必须保存 cancel_request。")
        if self.status is ProgramRunStatus.SUCCEEDED:
            if self.cancel_request is not None:
                raise ValueError("succeeded ProgramRun 不能保留待处理取消请求。")
            if self.progress.percent != 100:
                raise ValueError("succeeded ProgramRun progress 必须为 100。")
            self._require_complete_artifacts()
        elif self.progress.percent == 100:
            raise ValueError("只有 succeeded ProgramRun 的 progress 可以为 100。")
        if isinstance(self.lock_version, bool) or not isinstance(self.lock_version, int):
            raise TypeError("lock_version 必须是整数。")
        if self.lock_version < 1:
            raise ValueError("lock_version 必须是正整数。")

    @property
    def current_attempt(self) -> ProgramAttempt:
        return self.attempts[-1]

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL_PROGRAM_RUN_STATUSES

    def _validate_status_alignment(self) -> None:
        attempt_status = self.current_attempt.status
        allowed: Mapping[ProgramRunStatus, frozenset[ProgramAttemptStatus]] = MappingProxyType(
            {
                ProgramRunStatus.QUEUED: frozenset({ProgramAttemptStatus.QUEUED}),
                ProgramRunStatus.RUNNING: frozenset(
                    {ProgramAttemptStatus.QUEUED, ProgramAttemptStatus.RUNNING}
                ),
                ProgramRunStatus.SUCCEEDED: frozenset({ProgramAttemptStatus.SUCCEEDED}),
                ProgramRunStatus.FAILED: frozenset({ProgramAttemptStatus.FAILED}),
                ProgramRunStatus.CANCELLED: frozenset({ProgramAttemptStatus.CANCELLED}),
            }
        )
        if attempt_status not in allowed[self.status]:
            raise ValueError("ProgramRun status 与当前 attempt status 不一致。")
        if self.status is ProgramRunStatus.QUEUED and self.started_at is not None:
            raise ValueError("queued ProgramRun 不能保存 started_at。")
        if self.status is ProgramRunStatus.RUNNING and self.started_at is None:
            raise ValueError("running ProgramRun 必须保存 started_at。")

    def _require_version(self, expected_version: int) -> None:
        if expected_version != self.lock_version:
            raise ProgramRunConcurrencyError(
                f"ProgramRun 版本冲突：期望 {expected_version}，当前 {self.lock_version}。"
            )

    def _require_active(self) -> None:
        if self.terminal:
            raise ProgramRunTransitionError(f"{self.status.value} ProgramRun 已是终态。")

    def _require_event_time(self, occurred_at: datetime) -> None:
        _require_aware(occurred_at, label="occurred_at")
        if occurred_at < self.updated_at:
            raise ValueError("ProgramRun 事件时间不能早于 updated_at。")

    def _require_complete_artifacts(self) -> None:
        verified_kinds = {item.kind for item in self.artifacts if item.verified}
        missing = sorted(self.required_artifact_kinds - verified_kinds)
        if missing:
            raise ProgramRunTransitionError(
                f"ProgramRun 缺少已验证必需产物：{', '.join(missing)}。"
            )

    def claim_current_attempt(
        self,
        *,
        lease: Lease,
        occurred_at: datetime,
        expected_version: int,
    ) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(occurred_at)
        if self.cancel_request is not None:
            raise ProgramRunTransitionError("ProgramRun 已请求取消，不能再领取 attempt。")
        if self.current_attempt.status is not ProgramAttemptStatus.QUEUED:
            raise ProgramRunTransitionError("只有 queued attempt 可以被领取。")
        if (
            self.current_attempt.retry_not_before is not None
            and occurred_at < self.current_attempt.retry_not_before
        ):
            raise ProgramRunTransitionError("重试等待时间尚未到达。")
        if lease.acquired_at != occurred_at:
            raise ValueError("lease acquired_at 必须等于领取事件时间。")
        attempt = replace(
            self.current_attempt,
            status=ProgramAttemptStatus.RUNNING,
            lease=lease,
            started_at=occurred_at,
        )
        return replace(
            self,
            status=ProgramRunStatus.RUNNING,
            attempts=(*self.attempts[:-1], attempt),
            started_at=self.started_at or occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def reclaim_expired_attempt(
        self, *, lease: Lease, occurred_at: datetime, expected_version: int
    ) -> ProgramRun:
        """宿主确认旧执行已回收后，用新租约接收同一 attempt 的持久结果。"""
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(occurred_at)
        attempt = self.current_attempt
        if (
            self.status is not ProgramRunStatus.RUNNING
            or attempt.status is not ProgramAttemptStatus.RUNNING
            or attempt.lease is None
            or attempt.lease.expires_at > occurred_at
        ):
            raise ProgramRunTransitionError("只有租约已过期的 running attempt 可被恢复认领。")
        if lease.acquired_at != occurred_at or lease.token_hash == attempt.lease.token_hash:
            raise ValueError("恢复认领须使用本次事件的新租约。")
        return replace(
            self,
            attempts=(*self.attempts[:-1], replace(attempt, lease=lease)),
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def heartbeat(
        self,
        *,
        occurred_at: datetime,
        expires_at: datetime,
        expected_version: int,
    ) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(occurred_at)
        attempt = self.current_attempt
        if attempt.status is not ProgramAttemptStatus.RUNNING or attempt.lease is None:
            raise ProgramRunTransitionError("只有 running attempt 可以续租。")
        renewed = attempt.lease.heartbeat(occurred_at=occurred_at, expires_at=expires_at)
        return replace(
            self,
            attempts=(*self.attempts[:-1], replace(attempt, lease=renewed)),
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def update_progress(
        self,
        *,
        percent: int,
        phase: str,
        message: str,
        occurred_at: datetime,
        expected_version: int,
    ) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(occurred_at)
        if self.status is not ProgramRunStatus.RUNNING:
            raise ProgramRunTransitionError("只有 running ProgramRun 可以更新进度。")
        if percent < self.progress.percent:
            raise ValueError("ProgramRun progress 不能倒退。")
        progress = RunProgress(
            percent=percent,
            phase=phase,
            message=message,
            updated_at=occurred_at,
        )
        return replace(
            self,
            progress=progress,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def append_log(self, entry: RunLogEntry, *, expected_version: int) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(entry.occurred_at)
        if entry.sequence != len(self.logs) + 1:
            raise ValueError("log sequence 必须严格连续。")
        return replace(
            self,
            logs=(*self.logs, entry),
            updated_at=entry.occurred_at,
            lock_version=self.lock_version + 1,
        )

    def add_artifact(
        self,
        artifact: ArtifactReference,
        *,
        expected_version: int,
    ) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(artifact.created_at)
        if self.status is not ProgramRunStatus.RUNNING:
            raise ProgramRunTransitionError("只有 running ProgramRun 可以登记产物。")
        return replace(
            self,
            artifacts=(*self.artifacts, artifact),
            updated_at=artifact.created_at,
            lock_version=self.lock_version + 1,
        )

    def add_finding(self, finding: RunFinding, *, expected_version: int) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(finding.occurred_at)
        return replace(
            self,
            findings=(*self.findings, finding),
            updated_at=finding.occurred_at,
            lock_version=self.lock_version + 1,
        )

    def commit_checkpoint(
        self,
        checkpoint: RunCheckpoint,
        *,
        expected_version: int,
    ) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(checkpoint.committed_at)
        if self.status is not ProgramRunStatus.RUNNING:
            raise ProgramRunTransitionError("只有 running ProgramRun 可以提交 checkpoint。")
        previous = self.checkpoint
        if previous is None:
            if checkpoint.sequence != 1 or checkpoint.previous_hash is not None:
                raise ValueError("首个 checkpoint 必须 sequence=1 且无 previous_hash。")
        elif (
            checkpoint.sequence != previous.sequence + 1
            or checkpoint.previous_hash != previous.content_hash
        ):
            raise ValueError("checkpoint 必须连续并引用前一 content_hash。")
        return replace(
            self,
            checkpoint=checkpoint,
            updated_at=checkpoint.committed_at,
            lock_version=self.lock_version + 1,
        )

    def fail_current_attempt(
        self,
        failure: RunFailure,
        *,
        retry: bool,
        expected_version: int,
        retry_not_before: datetime | None = None,
    ) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(failure.occurred_at)
        if self.cancel_request is not None:
            raise ProgramRunTransitionError("ProgramRun 已请求取消，只能完成取消。")
        if self.current_attempt.status not in {
            ProgramAttemptStatus.QUEUED,
            ProgramAttemptStatus.RUNNING,
        }:
            raise ProgramRunTransitionError("只有活动 attempt 可以记录失败。")
        if retry and not failure.retryable:
            raise ProgramRunTransitionError("该 attempt 失败不可重试。")
        if retry and len(self.attempts) >= self.max_attempts:
            raise ProgramRunTransitionError("ProgramRun attempt 重试预算已耗尽。")
        failed_attempt = replace(
            self.current_attempt,
            status=ProgramAttemptStatus.FAILED,
            finished_at=failure.occurred_at,
            failure=failure,
        )
        failures = (*self.failures, failure)
        if retry:
            next_attempt = ProgramAttempt(
                number=len(self.attempts) + 1,
                status=ProgramAttemptStatus.QUEUED,
                queue=self.queue,
                queued_at=failure.occurred_at,
                retry_not_before=retry_not_before,
            )
            return replace(
                self,
                attempts=(*self.attempts[:-1], failed_attempt, next_attempt),
                failures=failures,
                updated_at=failure.occurred_at,
                lock_version=self.lock_version + 1,
            )
        return replace(
            self,
            status=ProgramRunStatus.FAILED,
            attempts=(*self.attempts[:-1], failed_attempt),
            failures=failures,
            finished_at=failure.occurred_at,
            updated_at=failure.occurred_at,
            lock_version=self.lock_version + 1,
        )

    def request_cancel(
        self,
        request: CancelRequest,
        *,
        expected_version: int,
    ) -> ProgramRun:
        if self.cancel_request is not None and self.cancel_request.request_id == request.request_id:
            if self.cancel_request != request:
                raise IdempotencyConflictError("相同 cancel request_id 对应不同请求内容。")
            return self
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(request.requested_at)
        if self.cancel_request is not None:
            raise ProgramRunTransitionError("ProgramRun 已有另一项取消请求。")
        return replace(
            self,
            cancel_request=request,
            updated_at=request.requested_at,
            lock_version=self.lock_version + 1,
        )

    def cancel(self, *, occurred_at: datetime, expected_version: int) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(occurred_at)
        if self.cancel_request is None:
            raise ProgramRunTransitionError("ProgramRun 必须先记录取消请求。")
        attempt = replace(
            self.current_attempt,
            status=ProgramAttemptStatus.CANCELLED,
            finished_at=occurred_at,
            failure=None,
        )
        return replace(
            self,
            status=ProgramRunStatus.CANCELLED,
            attempts=(*self.attempts[:-1], attempt),
            finished_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def succeed(self, *, occurred_at: datetime, expected_version: int) -> ProgramRun:
        self._require_version(expected_version)
        self._require_active()
        self._require_event_time(occurred_at)
        if self.cancel_request is not None:
            raise ProgramRunTransitionError("ProgramRun 已请求取消，不能再标记成功。")
        if self.status is not ProgramRunStatus.RUNNING:
            raise ProgramRunTransitionError("只有 running ProgramRun 可以成功完成。")
        if self.current_attempt.status is not ProgramAttemptStatus.RUNNING:
            raise ProgramRunTransitionError("当前 attempt 不是 running。")
        self._require_complete_artifacts()
        attempt = replace(
            self.current_attempt,
            status=ProgramAttemptStatus.SUCCEEDED,
            finished_at=occurred_at,
        )
        return replace(
            self,
            status=ProgramRunStatus.SUCCEEDED,
            progress=RunProgress(
                percent=100,
                phase="completed",
                message="程序运行已完成。",
                updated_at=occurred_at,
            ),
            attempts=(*self.attempts[:-1], attempt),
            finished_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def create_recovery_run(
        self,
        *,
        run_id: str,
        idempotency_key: str,
        created_at: datetime,
    ) -> ProgramRun:
        if self.status not in {ProgramRunStatus.FAILED, ProgramRunStatus.CANCELLED}:
            raise ProgramRunTransitionError("只有失败或取消终态 ProgramRun 可以创建恢复运行。")
        if idempotency_key == self.idempotency_key:
            raise ProgramRunTransitionError("终态恢复必须使用新的 idempotency_key。")
        spec = ProgramRunCreateSpec(
            owner_ref=self.owner_ref,
            task_id=self.task_id,
            domain_run_ref=self.domain_run_ref,
            runner=self.runner,
            input_snapshots=self.input_snapshots,
            configuration_hash=self.configuration_hash,
            environment_hash=self.environment_hash,
            queue=self.queue,
            idempotency_namespace=self.idempotency_namespace,
            idempotency_key=idempotency_key,
            correlation_id=self.correlation_id,
            automation_plan_ref=self.automation_plan_ref,
            max_attempts=self.max_attempts,
            required_artifact_kinds=self.required_artifact_kinds,
        )
        return _new_program_run(
            spec,
            run_id=run_id,
            created_at=created_at,
            retry_of_run_id=self.run_id,
        )


def _new_program_run(
    spec: ProgramRunCreateSpec,
    *,
    run_id: str,
    created_at: datetime,
    retry_of_run_id: str | None = None,
) -> ProgramRun:
    _require_aware(created_at, label="created_at")
    return ProgramRun(
        run_id=run_id,
        owner_ref=spec.owner_ref,
        task_id=spec.task_id,
        domain_run_ref=spec.domain_run_ref,
        runner=spec.runner,
        input_snapshots=spec.input_snapshots,
        configuration_hash=spec.configuration_hash,
        environment_hash=spec.environment_hash,
        fingerprint=spec.fingerprint,
        queue=spec.queue,
        idempotency_namespace=spec.idempotency_namespace,
        idempotency_key=spec.idempotency_key,
        correlation_id=spec.correlation_id,
        automation_plan_ref=spec.automation_plan_ref,
        retry_of_run_id=retry_of_run_id,
        max_attempts=spec.max_attempts,
        required_artifact_kinds=spec.required_artifact_kinds,
        status=ProgramRunStatus.QUEUED,
        progress=RunProgress(
            percent=0,
            phase="queued",
            message="程序运行已进入队列。",
            updated_at=created_at,
        ),
        logs=(),
        artifacts=(),
        findings=(),
        attempts=(
            ProgramAttempt(
                number=1,
                status=ProgramAttemptStatus.QUEUED,
                queue=spec.queue,
                queued_at=created_at,
            ),
        ),
        failures=(),
        checkpoint=None,
        cancel_request=None,
        created_at=created_at,
        started_at=None,
        finished_at=None,
        updated_at=created_at,
        lock_version=1,
    )


def create_or_reuse_program_run(
    spec: ProgramRunCreateSpec,
    *,
    existing: ProgramRun | None,
    run_id: str,
    created_at: datetime,
) -> ProgramRun:
    """解析同一幂等身份；repository 应按 namespace/key 查询 existing。"""

    if existing is None:
        return _new_program_run(spec, run_id=run_id, created_at=created_at)
    if (
        existing.idempotency_namespace != spec.idempotency_namespace
        or existing.idempotency_key != spec.idempotency_key
    ):
        raise ValueError("existing ProgramRun 不属于请求的幂等身份。")
    if existing.fingerprint != spec.fingerprint:
        raise IdempotencyConflictError("相同 idempotency key 对应不同 fingerprint。")
    return existing


__all__ = (
    "PROGRAM_RUN_TRANSITIONS",
    "ArtifactReference",
    "CancelRequest",
    "FailureCategory",
    "FindingSeverity",
    "IdempotencyConflictError",
    "InputSnapshotRef",
    "Lease",
    "LogLevel",
    "ProgramAttempt",
    "ProgramAttemptStatus",
    "ProgramRun",
    "ProgramRunConcurrencyError",
    "ProgramRunCreateSpec",
    "ProgramRunStatus",
    "ProgramRunTransitionError",
    "QueueSpec",
    "RunCheckpoint",
    "RunFailure",
    "RunFinding",
    "RunLogEntry",
    "RunProgress",
    "RunnerRef",
    "RunnerType",
    "create_or_reuse_program_run",
)
