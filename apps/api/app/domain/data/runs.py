"""编排 Run、TaskRun、ExecutionAttempt、RunPartition 与安全检查点。"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.assets import DataAsset, DataContract
from app.domain.data.automation import AutomationPolicy, AutomationPolicyStatus
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import DefinitionCode, TaskKey
from app.domain.data.materializations import MaterializationDefinition
from app.domain.data.orchestration import RunTarget, SelectionMode, TriggerOrigin
from app.domain.data.quality import QualityPolicyVersion
from app.domain.data.scope import DataScope, PartitionKey
from app.domain.data.source_selection import SourceSelectionPolicy
from app.domain.data.sources import Source, SourceStream
from app.domain.data.state_machines import (
    ExecutionAttemptState,
    ExecutionAttemptStatus,
    RunState,
    RunStatus,
    TaskState,
    TaskStatus,
)

_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_IDEMPOTENCY_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")
_REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#?=&%+-]*")


class RunErrorCode(StrEnum):
    AUTHENTICATION_FAILED = "authentication_failed"
    PERMISSION_DENIED = "permission_denied"
    QUOTA_EXHAUSTED = "quota_exhausted"
    RATE_LIMITED = "rate_limited"
    SOURCE_UNAVAILABLE = "source_unavailable"
    SOURCE_SCHEMA_CHANGED = "source_schema_changed"
    INVALID_REQUEST = "invalid_request"
    PARTIAL_RESPONSE = "partial_response"
    RAW_PERSIST_FAILED = "raw_persist_failed"
    IDENTITY_UNRESOLVED = "identity_unresolved"
    TRANSFORM_FAILED = "transform_failed"
    CONTRACT_VIOLATION = "contract_violation"
    QUALITY_BLOCKED = "quality_blocked"
    CANONICAL_COMMIT_FAILED = "canonical_commit_failed"
    RELEASE_CONFLICT = "release_conflict"
    EXECUTION_TIMED_OUT = "execution_timed_out"
    WORKER_LEASE_EXPIRED = "worker_lease_expired"
    CANCELLED = "cancelled"
    INTERNAL_ERROR = "internal_error"


class DataTaskKind(StrEnum):
    RESOLVE_CONTRACT = "resolve_contract"
    RESOLVE_SOURCE_SELECTION = "resolve_source_selection"
    PLAN_PARTITIONS = "plan_partitions"
    ACQUIRE_QUOTA = "acquire_quota"
    EXTRACT_RAW = "extract_raw"
    COMMIT_RAW = "commit_raw"
    TRANSFORM = "transform"
    RUN_ASSET_CHECKS = "run_asset_checks"
    COMMIT_CANONICAL = "commit_canonical"
    ASSEMBLE_SNAPSHOT = "assemble_snapshot"
    PUBLISH_ASSET_RELEASE = "publish_asset_release"
    REBUILD_PROJECTION = "rebuild_projection"
    ADVANCE_WATERMARK = "advance_watermark"


class RunPartitionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"
    QUALITY_BLOCKED = "quality_blocked"


_PARTITION_TRANSITIONS: Mapping[
    RunPartitionStatus,
    frozenset[RunPartitionStatus],
] = MappingProxyType(
    {
        RunPartitionStatus.PENDING: frozenset(
            {
                RunPartitionStatus.RUNNING,
                RunPartitionStatus.FAILED,
                RunPartitionStatus.CANCELLED,
                RunPartitionStatus.SKIPPED,
            }
        ),
        RunPartitionStatus.RUNNING: frozenset(
            {
                RunPartitionStatus.SUCCEEDED,
                RunPartitionStatus.FAILED,
                RunPartitionStatus.CANCELLED,
                RunPartitionStatus.QUALITY_BLOCKED,
            }
        ),
        RunPartitionStatus.SUCCEEDED: frozenset(),
        RunPartitionStatus.FAILED: frozenset(),
        RunPartitionStatus.CANCELLED: frozenset(),
        RunPartitionStatus.SKIPPED: frozenset(),
        RunPartitionStatus.QUALITY_BLOCKED: frozenset(),
    }
)


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_positive_int(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field_name} 必须是正整数。")


def _validate_non_negative_int(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} 必须是非负整数。")


def _validate_aware_datetime(value: datetime | None, *, field_name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须为空或带明确时区。")


def _validate_actor_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


def _validate_reference(value: str, *, field_name: str, max_length: int = 1000) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= max_length
        or _REFERENCE_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是稳定且不超过 {max_length} 字符的引用。")


def _freeze_reference_tuple(
    values: tuple[str, ...],
    *,
    field_name: str,
    allow_empty: bool,
) -> tuple[str, ...]:
    normalized = tuple(values)
    if not allow_empty and not normalized:
        raise ValueError(f"{field_name} 不能为空。")
    if len(normalized) != len(set(normalized)):
        raise ValueError(f"{field_name} 不能重复。")
    for value in normalized:
        _validate_reference(value, field_name=field_name)
    return normalized


@dataclass(frozen=True, slots=True)
class FrozenMaterializationDefinition:
    id: str
    code: DefinitionCode
    version: int
    definition_hash: ContentHash

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="materialization_definition.id")
        if not isinstance(self.code, DefinitionCode):
            raise TypeError("materialization_definition.code 必须是 DefinitionCode。")
        _validate_positive_int(self.version, field_name="materialization_definition.version")
        if not isinstance(self.definition_hash, ContentHash):
            raise TypeError("materialization_definition.definition_hash 必须是 ContentHash。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "id": self.id,
                "code": self.code,
                "version": self.version,
                "definition_hash": self.definition_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class FrozenSourceBinding:
    """Run 创建时冻结的来源候选与配置版本，不包含 vault 引用或配置值。"""

    policy_entry_priority: int
    materialization_definition_id: str
    source_id: str
    source_lock_version: int
    source_stream_id: str | None
    source_stream_lock_version: int | None

    def __post_init__(self) -> None:
        _validate_positive_int(
            self.policy_entry_priority,
            field_name="source_binding.policy_entry_priority",
        )
        _validate_uuid(
            self.materialization_definition_id,
            field_name="source_binding.materialization_definition_id",
        )
        _validate_uuid(self.source_id, field_name="source_binding.source_id")
        _validate_positive_int(
            self.source_lock_version,
            field_name="source_binding.source_lock_version",
        )
        if (self.source_stream_id is None) != (self.source_stream_lock_version is None):
            raise ValueError(
                "source_binding 的 source_stream_id 与 lock_version 必须同时为空或存在。"
            )
        if self.source_stream_id is not None:
            _validate_uuid(
                self.source_stream_id,
                field_name="source_binding.source_stream_id",
            )
            assert self.source_stream_lock_version is not None
            _validate_positive_int(
                self.source_stream_lock_version,
                field_name="source_binding.source_stream_lock_version",
            )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "policy_entry_priority": self.policy_entry_priority,
                "materialization_definition_id": self.materialization_definition_id,
                "source_id": self.source_id,
                "source_lock_version": self.source_lock_version,
                "source_stream_id": self.source_stream_id,
                "source_stream_lock_version": self.source_stream_lock_version,
            }
        )


@dataclass(frozen=True, slots=True)
class CommittedCheckpoint:
    """只有持久化证据已提交后才能形成的单调 checkpoint 链。"""

    version: int
    cursor: Mapping[str, object]
    committed_evidence_refs: tuple[str, ...]
    committed_at: datetime
    previous_checkpoint_hash: ContentHash | None
    checkpoint_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_positive_int(self.version, field_name="checkpoint.version")
        _validate_aware_datetime(self.committed_at, field_name="checkpoint.committed_at")
        if self.committed_at is None:
            raise ValueError("checkpoint.committed_at 必须带明确时区。")
        cursor = freeze_non_secret_json(self.cursor, field="checkpoint.cursor")
        refs = _freeze_reference_tuple(
            self.committed_evidence_refs,
            field_name="checkpoint.committed_evidence_refs",
            allow_empty=False,
        )
        if self.version == 1:
            if self.previous_checkpoint_hash is not None:
                raise ValueError("首个 checkpoint 不能声明 previous_checkpoint_hash。")
        elif not isinstance(self.previous_checkpoint_hash, ContentHash):
            raise ValueError("第二版及后续 checkpoint 必须链接前一 checkpoint hash。")
        object.__setattr__(self, "cursor", cursor)
        object.__setattr__(self, "committed_evidence_refs", refs)
        expected_hash = stable_hash(self.payload())
        if self.checkpoint_hash is not None and self.checkpoint_hash != expected_hash:
            raise ValueError("checkpoint_hash 与 canonical checkpoint 不一致。")
        object.__setattr__(self, "checkpoint_hash", expected_hash)

    def payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "version": self.version,
                "cursor": self.cursor,
                "committed_evidence_refs": self.committed_evidence_refs,
                "committed_at": self.committed_at,
                "previous_checkpoint_hash": self.previous_checkpoint_hash,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                **self.payload(),
                "checkpoint_hash": self.checkpoint_hash,
            }
        )


def validate_checkpoint_successor(
    previous: CommittedCheckpoint | None,
    candidate: CommittedCheckpoint,
) -> None:
    if previous is None:
        if candidate.version != 1 or candidate.previous_checkpoint_hash is not None:
            raise ValueError("首个 checkpoint 必须从 version=1 且无 previous hash 开始。")
        return
    if candidate.version != previous.version + 1:
        raise ValueError("checkpoint version 必须严格加一。")
    if candidate.previous_checkpoint_hash != previous.checkpoint_hash:
        raise ValueError("checkpoint previous hash 与前一提交不一致。")
    if candidate.committed_at < previous.committed_at:
        raise ValueError("checkpoint committed_at 不能倒退。")


@dataclass(frozen=True, slots=True)
class DataRun:
    """用户可见的唯一编排运行，冻结全部定义、输入范围与触发证据。"""

    id: str
    data_asset_id: str
    data_contract_id: str
    source_selection_policy_id: str
    quality_policy_version_id: str
    automation_policy_id: str | None
    automation_policy_revision: int | None
    firing_key: str | None
    trigger_origin: TriggerOrigin
    selection_mode: SelectionMode
    run_target: RunTarget
    scope: DataScope
    frozen_materializations: tuple[FrozenMaterializationDefinition, ...]
    frozen_source_bindings: tuple[FrozenSourceBinding, ...]
    frozen_input_refs: tuple[str, ...]
    idempotency_namespace: str
    idempotency_key: str
    request_hash: ContentHash
    parent_run_id: str | None
    status: RunStatus
    degraded: bool
    degradation_reasons: tuple[str, ...]
    trigger_context: Mapping[str, object]
    summary: Mapping[str, object]
    error_code: RunErrorCode | None
    error_message: str | None
    requested_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lock_version: int
    scope_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "data_asset_id",
            "data_contract_id",
            "source_selection_policy_id",
            "quality_policy_version_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=field_name)
        if (self.automation_policy_id is None) != (self.automation_policy_revision is None):
            raise ValueError("automation_policy_id 和 revision 必须同时为空或同时存在。")
        if self.automation_policy_id is not None:
            _validate_uuid(self.automation_policy_id, field_name="automation_policy_id")
            assert self.automation_policy_revision is not None
            _validate_positive_int(
                self.automation_policy_revision,
                field_name="automation_policy_revision",
            )
        if not isinstance(self.trigger_origin, TriggerOrigin):
            raise TypeError("trigger_origin 必须是 TriggerOrigin。")
        if self.trigger_origin is TriggerOrigin.MANUAL:
            if (
                self.automation_policy_id is not None
                or self.automation_policy_revision is not None
                or self.firing_key is not None
            ):
                raise ValueError("手工 Run 不能绑定 AutomationPolicy 或 firing_key。")
        else:
            if self.automation_policy_id is None or self.firing_key is None:
                raise ValueError("自动 Run 必须冻结 AutomationPolicy revision 和 firing_key。")
            _validate_reference(self.firing_key, field_name="firing_key", max_length=256)
        if not isinstance(self.selection_mode, SelectionMode):
            raise TypeError("selection_mode 必须是 SelectionMode。")
        if not isinstance(self.run_target, RunTarget):
            raise TypeError("run_target 必须是 RunTarget。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        materializations = tuple(self.frozen_materializations)
        if not materializations or any(
            not isinstance(item, FrozenMaterializationDefinition) for item in materializations
        ):
            raise ValueError("DataRun 必须冻结至少一个 MaterializationDefinition。")
        if len({item.id for item in materializations}) != len(materializations):
            raise ValueError("frozen_materializations 不能重复 definition id。")
        source_bindings = tuple(self.frozen_source_bindings)
        if not source_bindings or any(
            not isinstance(item, FrozenSourceBinding) for item in source_bindings
        ):
            raise ValueError("DataRun 必须冻结至少一个 SourceSelectionPolicy 候选。")
        priorities = tuple(item.policy_entry_priority for item in source_bindings)
        if len(priorities) != len(set(priorities)):
            raise ValueError("frozen_source_bindings 不能重复 policy entry priority。")
        definition_ids = {item.id for item in materializations}
        if any(
            item.materialization_definition_id not in definition_ids for item in source_bindings
        ):
            raise ValueError("冻结来源候选必须引用本 Run 冻结的 MaterializationDefinition。")
        inputs = _freeze_reference_tuple(
            self.frozen_input_refs,
            field_name="frozen_input_refs",
            allow_empty=True,
        )
        if (
            self.selection_mode is SelectionMode.REPLAY
            or self.run_target
            in {
                RunTarget.MATERIALIZE_ONLY,
                RunTarget.CHECK_ONLY,
                RunTarget.PUBLISH_EXISTING,
            }
        ) and not inputs:
            raise ValueError("replay/非提取运行必须冻结 RawObject、Snapshot 或发布输入。")
        for field_name, value in (
            ("idempotency_namespace", self.idempotency_namespace),
            ("idempotency_key", self.idempotency_key),
        ):
            if (
                not isinstance(value, str)
                or not 1 <= len(value) <= 256
                or _IDEMPOTENCY_PATTERN.fullmatch(value) is None
            ):
                raise ValueError(f"{field_name} 必须是稳定且不超过 256 字符的幂等引用。")
        if not isinstance(self.request_hash, ContentHash):
            raise TypeError("request_hash 必须是 ContentHash。")
        if self.parent_run_id is not None:
            _validate_uuid(self.parent_run_id, field_name="parent_run_id")
            if self.parent_run_id == self.id:
                raise ValueError("Run 不能把自己作为 parent_run_id。")
        if not isinstance(self.status, RunStatus):
            raise TypeError("status 必须是 RunStatus。")
        RunState(
            status=self.status,
            degraded=self.degraded,
            degradation_reasons=self.degradation_reasons,
        )
        trigger_context = freeze_non_secret_json(
            self.trigger_context,
            field="data_run.trigger_context",
        )
        summary = freeze_non_secret_json(self.summary, field="data_run.summary")
        if self.error_code is not None and not isinstance(self.error_code, RunErrorCode):
            raise TypeError("error_code 必须为空或 RunErrorCode。")
        if self.error_message is not None and (
            not self.error_message
            or self.error_message != self.error_message.strip()
            or len(self.error_message) > 4000
        ):
            raise ValueError("error_message 必须非空、无首尾空白且不超过 4000 字符。")
        if self.status is RunStatus.FAILED:
            if self.error_code in {None, RunErrorCode.CANCELLED, RunErrorCode.QUALITY_BLOCKED}:
                raise ValueError("failed Run 必须保存实际失败 error_code。")
        elif self.status is RunStatus.CANCELLED:
            if self.error_code is not RunErrorCode.CANCELLED:
                raise ValueError("cancelled Run 必须使用 cancelled error_code。")
        elif self.status is RunStatus.QUALITY_BLOCKED:
            if self.error_code is not RunErrorCode.QUALITY_BLOCKED:
                raise ValueError("quality_blocked Run 必须使用 quality_blocked error_code。")
        elif self.error_code is not None or self.error_message is not None:
            raise ValueError("非失败、取消或质量阻断 Run 不能保存 error。")
        _validate_actor_ref(self.requested_by, field_name="requested_by")
        for field_name in ("created_at", "started_at", "finished_at"):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.created_at is None:
            raise ValueError("DataRun.created_at 必须带明确时区。")
        terminal = (
            not bool(
                {
                    RunStatus.PLANNING,
                    RunStatus.WAITING_QUOTA,
                    RunStatus.RUNNING,
                    RunStatus.VALIDATING,
                    RunStatus.PUBLISHING,
                }
                & {self.status}
            )
            and self.status is not RunStatus.QUEUED
        )
        if terminal != (self.finished_at is not None):
            raise ValueError("Run 终态必须保存 finished_at，活动状态不得保存。")
        if (
            self.status
            in {
                RunStatus.PLANNING,
                RunStatus.WAITING_QUOTA,
                RunStatus.RUNNING,
                RunStatus.VALIDATING,
                RunStatus.PUBLISHING,
            }
            and self.started_at is None
        ):
            raise ValueError("活动 Run 必须保存 started_at。")
        if self.started_at is not None and self.started_at < self.created_at:
            raise ValueError("started_at 不能早于 created_at。")
        if self.finished_at is not None and self.finished_at < self.created_at:
            raise ValueError("finished_at 不能早于 created_at。")
        if (
            self.finished_at is not None
            and self.started_at is not None
            and self.finished_at < self.started_at
        ):
            raise ValueError("finished_at 不能早于 started_at。")
        _validate_positive_int(self.lock_version, field_name="lock_version")
        object.__setattr__(self, "frozen_materializations", materializations)
        object.__setattr__(self, "frozen_source_bindings", source_bindings)
        object.__setattr__(self, "frozen_input_refs", inputs)
        object.__setattr__(self, "trigger_context", trigger_context)
        object.__setattr__(self, "summary", summary)
        expected_scope_hash = stable_hash(self.scope)
        if self.scope_hash is not None and self.scope_hash != expected_scope_hash:
            raise ValueError("scope_hash 与 canonical DataScope 不一致。")
        object.__setattr__(self, "scope_hash", expected_scope_hash)

    def transition(
        self,
        target: RunStatus,
        *,
        occurred_at: datetime,
        error_code: RunErrorCode | None = None,
        error_message: str | None = None,
        summary: Mapping[str, object] | None = None,
        degraded: bool = False,
        degradation_reasons: tuple[str, ...] = (),
    ) -> DataRun:
        state = RunState(
            status=self.status,
            degraded=self.degraded,
            degradation_reasons=self.degradation_reasons,
        ).transition(
            target,
            degraded=degraded,
            degradation_reasons=degradation_reasons,
        )
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        started_at = self.started_at
        if target is RunStatus.PLANNING and started_at is None:
            started_at = occurred_at
        finished_at = occurred_at if state.terminal else None
        return replace(
            self,
            status=state.status,
            degraded=state.degraded,
            degradation_reasons=state.degradation_reasons,
            error_code=error_code,
            error_message=error_message,
            summary=summary if summary is not None else self.summary,
            started_at=started_at,
            finished_at=finished_at,
            lock_version=self.lock_version + 1,
        )


@dataclass(frozen=True, slots=True)
class RunPartition:
    id: str
    run_id: str
    data_contract_id: str
    source_selection_policy_id: str
    logical_partition_key: str
    partition_key: PartitionKey
    scope: DataScope
    status: RunPartitionStatus
    selected_policy_entry_priority: int | None
    selected_materialization_definition_id: str | None
    source_id: str | None
    source_stream_id: str | None
    checkpoint: CommittedCheckpoint | None
    attempt_count: int
    raw_count: int
    row_count: int
    byte_count: int
    error_code: RunErrorCode | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lock_version: int
    partition_key_hash: ContentHash | None = field(default=None)
    scope_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "run_id",
            "data_contract_id",
            "source_selection_policy_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=field_name)
        if not isinstance(self.partition_key, PartitionKey):
            raise TypeError("partition_key 必须是 PartitionKey。")
        if self.logical_partition_key != str(self.partition_key):
            raise ValueError("logical_partition_key 必须等于 canonical PartitionKey 字符串。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        if self.scope.partitions and self.partition_key not in self.scope.partitions:
            raise ValueError("RunPartition.partition_key 必须包含在 scope.partitions 中。")
        if not isinstance(self.status, RunPartitionStatus):
            raise TypeError("run_partition.status 必须是 RunPartitionStatus。")
        selection = (
            self.selected_policy_entry_priority,
            self.selected_materialization_definition_id,
            self.source_id,
        )
        if any(value is None for value in selection) and any(
            value is not None for value in selection
        ):
            raise ValueError("分区选择的 policy entry、definition 和 source 必须同时存在。")
        if self.selected_policy_entry_priority is not None:
            _validate_positive_int(
                self.selected_policy_entry_priority,
                field_name="selected_policy_entry_priority",
            )
            assert self.selected_materialization_definition_id is not None
            assert self.source_id is not None
            _validate_uuid(
                self.selected_materialization_definition_id,
                field_name="selected_materialization_definition_id",
            )
            _validate_uuid(self.source_id, field_name="source_id")
        if self.source_stream_id is not None:
            if self.source_id is None:
                raise ValueError("source_stream_id 必须与 source_id 一起保存。")
            _validate_uuid(self.source_stream_id, field_name="source_stream_id")
        if (
            self.status
            in {
                RunPartitionStatus.RUNNING,
                RunPartitionStatus.SUCCEEDED,
                RunPartitionStatus.QUALITY_BLOCKED,
            }
            and self.selected_policy_entry_priority is None
        ):
            raise ValueError("已执行分区必须冻结来源选择政策候选。")
        if self.checkpoint is not None and not isinstance(
            self.checkpoint,
            CommittedCheckpoint,
        ):
            raise TypeError("checkpoint 必须为空或 CommittedCheckpoint。")
        for field_name in ("attempt_count", "raw_count", "row_count", "byte_count"):
            _validate_non_negative_int(getattr(self, field_name), field_name=field_name)
        if self.error_code is not None and not isinstance(self.error_code, RunErrorCode):
            raise TypeError("partition.error_code 必须为空或 RunErrorCode。")
        if self.status is RunPartitionStatus.FAILED and self.error_code in {
            None,
            RunErrorCode.CANCELLED,
            RunErrorCode.QUALITY_BLOCKED,
        }:
            raise ValueError("failed partition 必须保存实际 error_code。")
        if self.status is RunPartitionStatus.CANCELLED:
            if self.error_code is not RunErrorCode.CANCELLED:
                raise ValueError("cancelled partition 必须使用 cancelled error_code。")
        if self.status is RunPartitionStatus.QUALITY_BLOCKED:
            if self.error_code is not RunErrorCode.QUALITY_BLOCKED:
                raise ValueError("quality_blocked partition 必须使用 quality_blocked code。")
        if (
            self.status
            in {
                RunPartitionStatus.PENDING,
                RunPartitionStatus.RUNNING,
                RunPartitionStatus.SUCCEEDED,
                RunPartitionStatus.SKIPPED,
            }
            and self.error_code is not None
        ):
            raise ValueError("正常或跳过分区不能保存 error_code。")
        if self.error_message is not None and (
            not self.error_message
            or self.error_message != self.error_message.strip()
            or len(self.error_message) > 4000
        ):
            raise ValueError("partition.error_message 格式无效。")
        for field_name in ("created_at", "started_at", "finished_at"):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.created_at is None:
            raise ValueError("RunPartition.created_at 必须带明确时区。")
        terminal = not _PARTITION_TRANSITIONS[self.status]
        if terminal != (self.finished_at is not None):
            raise ValueError("分区终态必须保存 finished_at，活动状态不得保存。")
        if self.status is RunPartitionStatus.RUNNING and self.started_at is None:
            raise ValueError("running partition 必须保存 started_at。")
        if self.finished_at is not None and self.finished_at < self.created_at:
            raise ValueError("partition.finished_at 不能早于 created_at。")
        _validate_positive_int(self.lock_version, field_name="lock_version")
        expected_partition_hash = stable_hash(self.partition_key)
        expected_scope_hash = stable_hash(self.scope)
        if (
            self.partition_key_hash is not None
            and self.partition_key_hash != expected_partition_hash
        ):
            raise ValueError("partition_key_hash 与 canonical PartitionKey 不一致。")
        if self.scope_hash is not None and self.scope_hash != expected_scope_hash:
            raise ValueError("scope_hash 与 canonical DataScope 不一致。")
        object.__setattr__(self, "partition_key_hash", expected_partition_hash)
        object.__setattr__(self, "scope_hash", expected_scope_hash)

    def transition(
        self,
        target: RunPartitionStatus,
        *,
        occurred_at: datetime,
        error_code: RunErrorCode | None = None,
        error_message: str | None = None,
    ) -> RunPartition:
        if target not in _PARTITION_TRANSITIONS[self.status]:
            raise ValueError(f"RunPartition 不允许从 {self.status.value} 转移到 {target.value}。")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        started_at = self.started_at
        if target is RunPartitionStatus.RUNNING:
            started_at = occurred_at
        finished_at = occurred_at if not _PARTITION_TRANSITIONS[target] else None
        return replace(
            self,
            status=target,
            error_code=error_code,
            error_message=error_message,
            started_at=started_at,
            finished_at=finished_at,
            lock_version=self.lock_version + 1,
        )

    def advance_checkpoint(self, checkpoint: CommittedCheckpoint) -> RunPartition:
        if self.status is not RunPartitionStatus.RUNNING:
            raise ValueError("只有 running RunPartition 可以推进 checkpoint。")
        validate_checkpoint_successor(self.checkpoint, checkpoint)
        return replace(
            self,
            checkpoint=checkpoint,
            lock_version=self.lock_version + 1,
        )


@dataclass(frozen=True, slots=True)
class DataTaskRun:
    id: str
    run_id: str
    run_partition_id: str | None
    task_key: TaskKey
    task_kind: DataTaskKind
    sequence: int
    idempotency_key: str
    dependency_keys: tuple[TaskKey, ...]
    input_refs: tuple[str, ...]
    output_refs: tuple[str, ...]
    checkpoint: CommittedCheckpoint | None
    status: TaskStatus
    error_code: RunErrorCode | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    next_retry_at: datetime | None
    lock_version: int

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="task_run.id")
        _validate_uuid(self.run_id, field_name="task_run.run_id")
        if self.run_partition_id is not None:
            _validate_uuid(self.run_partition_id, field_name="run_partition_id")
        if not isinstance(self.task_key, TaskKey):
            raise TypeError("task_key 必须是 TaskKey。")
        if not isinstance(self.task_kind, DataTaskKind):
            raise TypeError("task_kind 必须是 DataTaskKind。")
        _validate_positive_int(self.sequence, field_name="task_run.sequence")
        if (
            not isinstance(self.idempotency_key, str)
            or not 1 <= len(self.idempotency_key) <= 256
            or _IDEMPOTENCY_PATTERN.fullmatch(self.idempotency_key) is None
        ):
            raise ValueError("task idempotency_key 格式无效或超过 256 字符。")
        dependencies = tuple(self.dependency_keys)
        if any(not isinstance(item, TaskKey) for item in dependencies):
            raise TypeError("dependency_keys 必须由 TaskKey 组成。")
        if len(dependencies) != len(set(dependencies)) or self.task_key in dependencies:
            raise ValueError("dependency_keys 不能重复或包含任务自身。")
        inputs = _freeze_reference_tuple(
            self.input_refs,
            field_name="task_run.input_refs",
            allow_empty=True,
        )
        outputs = _freeze_reference_tuple(
            self.output_refs,
            field_name="task_run.output_refs",
            allow_empty=True,
        )
        if self.checkpoint is not None and not isinstance(
            self.checkpoint,
            CommittedCheckpoint,
        ):
            raise TypeError("task checkpoint 必须为空或 CommittedCheckpoint。")
        if not isinstance(self.status, TaskStatus):
            raise TypeError("task status 必须是 TaskStatus。")
        TaskState(status=self.status)
        if self.error_code is not None and not isinstance(self.error_code, RunErrorCode):
            raise TypeError("task error_code 必须为空或 RunErrorCode。")
        if self.status is TaskStatus.FAILED and self.error_code in {
            None,
            RunErrorCode.CANCELLED,
        }:
            raise ValueError("failed TaskRun 必须保存实际 error_code。")
        if self.status is TaskStatus.CANCELLED:
            if self.error_code is not RunErrorCode.CANCELLED:
                raise ValueError("cancelled TaskRun 必须使用 cancelled error_code。")
        if self.status not in {TaskStatus.FAILED, TaskStatus.CANCELLED}:
            if self.error_code is not None or self.error_message is not None:
                raise ValueError("非 failed/cancelled TaskRun 不能保存 error。")
        if self.error_message is not None and (
            not self.error_message
            or self.error_message != self.error_message.strip()
            or len(self.error_message) > 4000
        ):
            raise ValueError("task error_message 格式无效。")
        for field_name in (
            "created_at",
            "started_at",
            "finished_at",
            "next_retry_at",
        ):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.created_at is None:
            raise ValueError("DataTaskRun.created_at 必须带明确时区。")
        terminal = TaskState(status=self.status).terminal
        if terminal != (self.finished_at is not None):
            raise ValueError("TaskRun 终态必须保存 finished_at，活动状态不得保存。")
        if self.status in {TaskStatus.RUNNING, TaskStatus.WAITING_RETRY}:
            if self.started_at is None:
                raise ValueError("已开始 TaskRun 必须保存 started_at。")
        if self.started_at is not None and self.started_at < self.created_at:
            raise ValueError("task.started_at 不能早于 created_at。")
        if self.finished_at is not None and self.finished_at < self.created_at:
            raise ValueError("task.finished_at 不能早于 created_at。")
        if self.status is TaskStatus.WAITING_RETRY:
            if self.next_retry_at is None:
                raise ValueError("waiting_retry TaskRun 必须保存 next_retry_at。")
            if self.started_at is not None and self.next_retry_at < self.started_at:
                raise ValueError("next_retry_at 不能早于 task.started_at。")
        elif self.next_retry_at is not None:
            raise ValueError("只有 waiting_retry TaskRun 可以保存 next_retry_at。")
        _validate_positive_int(self.lock_version, field_name="lock_version")
        object.__setattr__(self, "dependency_keys", dependencies)
        object.__setattr__(self, "input_refs", inputs)
        object.__setattr__(self, "output_refs", outputs)

    def transition(
        self,
        target: TaskStatus,
        *,
        occurred_at: datetime,
        error_code: RunErrorCode | None = None,
        error_message: str | None = None,
        output_refs: tuple[str, ...] | None = None,
        next_retry_at: datetime | None = None,
    ) -> DataTaskRun:
        state = TaskState(status=self.status).transition(target)
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        if occurred_at < self.created_at or (
            self.started_at is not None and occurred_at < self.started_at
        ):
            raise ValueError("TaskRun 状态时间不能早于创建或开始时间。")
        started_at = self.started_at
        if target is TaskStatus.RUNNING and started_at is None:
            started_at = occurred_at
        return replace(
            self,
            status=state.status,
            error_code=error_code,
            error_message=error_message,
            output_refs=output_refs if output_refs is not None else self.output_refs,
            started_at=started_at,
            finished_at=occurred_at if state.terminal else None,
            next_retry_at=next_retry_at,
            lock_version=self.lock_version + 1,
        )

    def advance_checkpoint(self, checkpoint: CommittedCheckpoint) -> DataTaskRun:
        if self.status is not TaskStatus.RUNNING:
            raise ValueError("只有 running TaskRun 可以推进 checkpoint。")
        validate_checkpoint_successor(self.checkpoint, checkpoint)
        return replace(
            self,
            checkpoint=checkpoint,
            lock_version=self.lock_version + 1,
        )


@dataclass(frozen=True, slots=True)
class DataExecutionAttempt:
    id: str
    task_run_id: str
    attempt_number: int
    status: ExecutionAttemptStatus
    queue_name: str
    worker_id: str
    lease_token_hash: ContentHash
    lease_acquired_at: datetime
    lease_expires_at: datetime
    heartbeat_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    exit_code: int | None
    exit_reason: str | None
    error_code: RunErrorCode | None
    error_message: str | None
    resource_usage: Mapping[str, object]
    created_at: datetime
    lock_version: int

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="execution_attempt.id")
        _validate_uuid(self.task_run_id, field_name="task_run_id")
        _validate_positive_int(self.attempt_number, field_name="attempt_number")
        if not isinstance(self.status, ExecutionAttemptStatus):
            raise TypeError("attempt status 必须是 ExecutionAttemptStatus。")
        ExecutionAttemptState(status=self.status)
        for field_name, value in (
            ("queue_name", self.queue_name),
            ("worker_id", self.worker_id),
        ):
            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
                or len(value) > 160
            ):
                raise ValueError(f"{field_name} 必须非空、无首尾空白且不超过 160 字符。")
        if not isinstance(self.lease_token_hash, ContentHash):
            raise TypeError("lease_token_hash 必须是 ContentHash，不能保存原始 lease token。")
        for field_name in (
            "lease_acquired_at",
            "lease_expires_at",
            "heartbeat_at",
            "started_at",
            "finished_at",
            "created_at",
        ):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.lease_expires_at <= self.lease_acquired_at:
            raise ValueError("lease_expires_at 必须晚于 lease_acquired_at。")
        if not self.lease_acquired_at <= self.heartbeat_at:
            raise ValueError("heartbeat_at 不能早于 lease_acquired_at。")
        if self.heartbeat_at > self.lease_expires_at:
            raise ValueError("heartbeat_at 不能晚于 lease_expires_at。")
        if self.started_at is not None and self.started_at < self.lease_acquired_at:
            raise ValueError("attempt.started_at 不能早于 lease_acquired_at。")
        terminal = ExecutionAttemptState(status=self.status).terminal
        if terminal != (self.finished_at is not None):
            raise ValueError("ExecutionAttempt 终态必须保存 finished_at。")
        if self.status is ExecutionAttemptStatus.RUNNING and self.started_at is None:
            raise ValueError("running attempt 必须保存 started_at。")
        if self.finished_at is not None and self.finished_at < self.lease_acquired_at:
            raise ValueError("attempt.finished_at 不能早于 lease_acquired_at。")
        if self.exit_code is not None and (
            isinstance(self.exit_code, bool)
            or not isinstance(self.exit_code, int)
            or not -255 <= self.exit_code <= 255
        ):
            raise ValueError("exit_code 必须为空或在 -255 到 255 之间。")
        if self.exit_reason is not None and (
            not self.exit_reason
            or self.exit_reason != self.exit_reason.strip()
            or len(self.exit_reason) > 1000
        ):
            raise ValueError("exit_reason 格式无效。")
        if self.error_code is not None and not isinstance(self.error_code, RunErrorCode):
            raise TypeError("attempt error_code 必须为空或 RunErrorCode。")
        if self.status is ExecutionAttemptStatus.SUCCEEDED:
            if self.exit_code != 0 or self.error_code is not None:
                raise ValueError("succeeded attempt 必须 exit_code=0 且无 error_code。")
        elif terminal and self.status is not ExecutionAttemptStatus.CANCELLED:
            if self.error_code is None:
                raise ValueError("非成功终态 attempt 必须保存 error_code。")
        if self.status is ExecutionAttemptStatus.CANCELLED:
            if self.error_code is not RunErrorCode.CANCELLED:
                raise ValueError("cancelled attempt 必须使用 cancelled error_code。")
        if not terminal and (
            self.exit_code is not None
            or self.exit_reason is not None
            or self.error_code is not None
            or self.error_message is not None
        ):
            raise ValueError("活动 ExecutionAttempt 不能预填退出或错误字段。")
        if self.error_message is not None and (
            not self.error_message
            or self.error_message != self.error_message.strip()
            or len(self.error_message) > 4000
        ):
            raise ValueError("attempt error_message 格式无效。")
        object.__setattr__(
            self,
            "resource_usage",
            freeze_non_secret_json(
                self.resource_usage,
                field="execution_attempt.resource_usage",
            ),
        )
        _validate_positive_int(self.lock_version, field_name="lock_version")

    def transition(
        self,
        target: ExecutionAttemptStatus,
        *,
        occurred_at: datetime,
        exit_code: int | None = None,
        exit_reason: str | None = None,
        error_code: RunErrorCode | None = None,
        error_message: str | None = None,
        resource_usage: Mapping[str, object] | None = None,
    ) -> DataExecutionAttempt:
        state = ExecutionAttemptState(status=self.status).transition(target)
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        if occurred_at < self.heartbeat_at:
            raise ValueError("ExecutionAttempt 状态时间不能早于最近 heartbeat。")
        if target is ExecutionAttemptStatus.LEASE_EXPIRED and occurred_at < self.lease_expires_at:
            raise ValueError("lease 尚未到期，不能标记为 lease_expired。")
        started_at = self.started_at
        if target is ExecutionAttemptStatus.RUNNING:
            started_at = occurred_at
        return replace(
            self,
            status=state.status,
            started_at=started_at,
            finished_at=occurred_at if state.terminal else None,
            exit_code=exit_code,
            exit_reason=exit_reason,
            error_code=error_code,
            error_message=error_message,
            resource_usage=resource_usage if resource_usage is not None else self.resource_usage,
            lock_version=self.lock_version + 1,
        )

    def heartbeat(
        self,
        *,
        occurred_at: datetime,
        lease_expires_at: datetime,
    ) -> DataExecutionAttempt:
        if self.status not in {
            ExecutionAttemptStatus.CLAIMED,
            ExecutionAttemptStatus.RUNNING,
        }:
            raise ValueError("只有 active ExecutionAttempt 可以 heartbeat。")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        _validate_aware_datetime(lease_expires_at, field_name="lease_expires_at")
        if occurred_at <= self.heartbeat_at:
            raise ValueError("heartbeat_at 必须严格前进。")
        if occurred_at >= self.lease_expires_at:
            raise ValueError("已经到期的 lease 不能续租。")
        if lease_expires_at <= occurred_at:
            raise ValueError("续租后的 lease_expires_at 必须晚于 heartbeat。")
        if lease_expires_at <= self.lease_expires_at:
            raise ValueError("续租后的 lease_expires_at 必须严格前进。")
        return replace(
            self,
            heartbeat_at=occurred_at,
            lease_expires_at=lease_expires_at,
            lock_version=self.lock_version + 1,
        )


def validate_run_references(
    run: DataRun,
    *,
    asset: DataAsset,
    contract: DataContract,
    source_selection_policy: SourceSelectionPolicy,
    quality_policy: QualityPolicyVersion,
    materializations: Mapping[str, MaterializationDefinition],
    automation_policy: AutomationPolicy | None,
    parent_run: DataRun | None,
) -> None:
    if run.data_asset_id != asset.id:
        raise ValueError("DataRun 引用了不同的 DataAsset。")
    if run.data_contract_id != contract.id or contract.data_asset_id != asset.id:
        raise ValueError("DataRun 的 DataContract 不属于目标 DataAsset。")
    if (
        run.source_selection_policy_id != source_selection_policy.id
        or source_selection_policy.data_contract_id != contract.id
    ):
        raise ValueError("DataRun 的 SourceSelectionPolicy 不属于目标契约。")
    if (
        run.quality_policy_version_id != quality_policy.id
        or quality_policy.data_contract_id != contract.id
    ):
        raise ValueError("DataRun 的 QualityPolicyVersion 不属于目标契约。")
    for frozen in run.frozen_materializations:
        actual = materializations.get(frozen.id)
        if (
            actual is None
            or actual.data_contract_id != contract.id
            or actual.code != frozen.code
            or actual.version != frozen.version
            or actual.definition_hash != frozen.definition_hash
        ):
            raise ValueError("DataRun 冻结的 MaterializationDefinition 与目录修订不一致。")
    if run.trigger_origin is TriggerOrigin.AUTOMATION:
        if automation_policy is None:
            raise ValueError("自动 DataRun 缺少实际 AutomationPolicy revision。")
        if (
            run.automation_policy_id != automation_policy.id
            or run.automation_policy_revision != automation_policy.revision
            or automation_policy.data_asset_id != asset.id
            or automation_policy.data_contract_id != contract.id
            or automation_policy.source_selection_policy_id != source_selection_policy.id
            or automation_policy.quality_policy_version_id != quality_policy.id
            or automation_policy.status is not AutomationPolicyStatus.ENABLED
        ):
            raise ValueError("自动 DataRun 冻结的 AutomationPolicy 上下文不一致。")
    elif automation_policy is not None:
        raise ValueError("手工 DataRun 不得解析 AutomationPolicy。")
    if run.parent_run_id is not None:
        if (
            parent_run is None
            or parent_run.id != run.parent_run_id
            or parent_run.data_asset_id != asset.id
            or not RunState(
                status=parent_run.status,
                degraded=parent_run.degraded,
                degradation_reasons=parent_run.degradation_reasons,
            ).can_rerun
        ):
            raise ValueError("parent_run_id 必须引用同一资产且允许重跑的终态 Run。")
    elif parent_run is not None:
        raise ValueError("未声明 parent_run_id 时不能注入 parent Run。")


def validate_run_partition_selection(
    partition: RunPartition,
    *,
    run: DataRun,
    policy: SourceSelectionPolicy,
    definition: MaterializationDefinition | None,
    source: Source | None,
    source_stream: SourceStream | None,
) -> None:
    if partition.run_id != run.id:
        raise ValueError("RunPartition 不属于目标 DataRun。")
    if (
        partition.data_contract_id != run.data_contract_id
        or partition.source_selection_policy_id != run.source_selection_policy_id
        or policy.id != run.source_selection_policy_id
    ):
        raise ValueError("RunPartition 冻结的契约或来源政策与 Run 不一致。")
    if partition.selected_policy_entry_priority is None:
        if any(item is not None for item in (definition, source, source_stream)):
            raise ValueError("未选择 policy entry 的分区不能注入来源对象。")
        return
    entries = {entry.priority: entry for entry in policy.entries}
    entry = entries.get(partition.selected_policy_entry_priority)
    if entry is None or not entry.enabled:
        raise ValueError("RunPartition 引用了不存在或 disabled 的来源候选。")
    if (
        definition is None
        or source is None
        or partition.selected_materialization_definition_id != definition.id
        or entry.materialization_definition_id != definition.id
        or partition.source_id != source.id
        or entry.source_id != source.id
    ):
        raise ValueError("RunPartition 的 definition/source 与来源政策候选不一致。")
    if entry.source_stream_id != partition.source_stream_id:
        raise ValueError("RunPartition 的 SourceStream 与来源政策候选不一致。")
    if entry.source_stream_id is not None:
        if (
            source_stream is None
            or source_stream.id != entry.source_stream_id
            or source_stream.source_id != source.id
        ):
            raise ValueError("RunPartition 的 SourceStream 不属于所选 Source。")
    elif source_stream is not None:
        raise ValueError("来源政策未选择 SourceStream 时不能注入 stream。")
    dimensions = dict(partition.partition_key.dimensions)
    if any(
        dimension not in dimensions or dimensions[dimension] not in allowed
        for dimension, allowed in entry.coverage_filter.dimensions.items()
    ):
        raise ValueError("RunPartition 不在所选来源候选的 coverage_filter 范围内。")


def validate_attempt_sequence(
    task: DataTaskRun,
    attempts: Sequence[DataExecutionAttempt],
) -> None:
    ordered = sorted(attempts, key=lambda item: item.attempt_number)
    if any(attempt.task_run_id != task.id for attempt in ordered):
        raise ValueError("ExecutionAttempt 不属于目标 TaskRun。")
    if [item.attempt_number for item in ordered] != list(range(1, len(ordered) + 1)):
        raise ValueError("ExecutionAttempt.attempt_number 必须从 1 连续递增。")
    active = [item for item in ordered if not ExecutionAttemptState(status=item.status).terminal]
    if len(active) > 1:
        raise ValueError("同一 TaskRun 同时最多有一个 active ExecutionAttempt。")
    if active and task.status is not TaskStatus.RUNNING:
        raise ValueError("存在 active Attempt 时 TaskRun 必须处于 running。")
    if len(ordered) > 1 and any(
        not ExecutionAttemptState(status=item.status).terminal for item in ordered[:-1]
    ):
        raise ValueError("追加重试 Attempt 前，旧 Attempt 必须已经终止。")
