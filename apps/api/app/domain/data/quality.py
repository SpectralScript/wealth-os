"""版本化质量定义、用途门禁、不可变检查事实与独立处置工作流。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.assets import AssetStatus, DataAsset, DataContract
from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetCheckCode, AssetCheckEvaluatorRef
from app.domain.data.materializations import MaterializationDefinition
from app.domain.data.scope import PartitionKey, Purpose, ReleaseChannel
from app.domain.data.source_selection import SourceSelectionPolicy
from app.domain.data.sources import Source, SourceStream
from app.domain.data.state_machines import (
    DefinitionLifecycle,
    DefinitionStatus,
    DefinitionValidationMode,
)

_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_FINDING_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#?=&%+-]*")


class AssetCheckTargetKind(StrEnum):
    ASSET = "asset"
    MATERIALIZATION = "materialization"
    SOURCE = "source"
    CROSS_SOURCE = "cross_source"
    SERVING = "serving"


class AssetCheckExecutionPhase(StrEnum):
    PRE_TRANSFORM = "pre_transform"
    POST_TRANSFORM = "post_transform"
    PRE_RELEASE = "pre_release"
    SCHEDULED = "scheduled"


class QualityDimension(StrEnum):
    VALIDITY = "validity"
    COMPLETENESS = "completeness"
    UNIQUENESS = "uniqueness"
    FRESHNESS = "freshness"
    COVERAGE = "coverage"
    IDENTITY = "identity"
    CONSISTENCY = "consistency"
    CROSS_SOURCE = "cross_source"
    BUSINESS_RULE = "business_rule"


class QualitySeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AssetCheckResultStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"


class QualityIssueStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    WAIVED = "waived"


class QualityEvidenceKind(StrEnum):
    RAW_OBJECT = "raw_object"
    CANONICAL_PARTITION = "canonical_partition"
    QUERY = "query"
    METRIC = "metric"
    ARTIFACT = "artifact"


_SEVERITY_RANK = {
    QualitySeverity.INFO: 0,
    QualitySeverity.WARNING: 1,
    QualitySeverity.ERROR: 2,
    QualitySeverity.CRITICAL: 3,
}


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_revision(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field_name} 必须在 1 到 2147483647 之间。")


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


def _validate_text(
    value: str | None,
    *,
    field_name: str,
    max_length: int,
    required: bool,
) -> None:
    if value is None:
        if required:
            raise ValueError(f"{field_name} 不能为空。")
        return
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    if value != value.strip() or len(value) > max_length or (required and not value):
        raise ValueError(f"{field_name} 必须无首尾空白且不超过 {max_length} 字符。")


def _freeze_json_value(value: object, *, field_name: str) -> object:
    wrapper = freeze_non_secret_json({"value": value}, field=field_name)
    return wrapper["value"]


def _normalize_target_ref(
    target_kind: AssetCheckTargetKind,
    target_ref: Mapping[str, object],
) -> Mapping[str, object]:
    frozen = freeze_non_secret_json(target_ref, field="asset_check_definition.target_ref")
    required_and_optional = {
        AssetCheckTargetKind.ASSET: ({"data_asset_id"}, set()),
        AssetCheckTargetKind.MATERIALIZATION: (
            {"materialization_definition_id"},
            set(),
        ),
        AssetCheckTargetKind.SOURCE: ({"source_id"}, {"source_stream_id"}),
        AssetCheckTargetKind.CROSS_SOURCE: (
            {"source_selection_policy_id"},
            set(),
        ),
        AssetCheckTargetKind.SERVING: (
            {"data_asset_id", "release_channel"},
            set(),
        ),
    }
    required, optional = required_and_optional[target_kind]
    if not required <= set(frozen) or set(frozen) - required - optional:
        raise ValueError(
            f"{target_kind.value} target_ref 必须包含 {', '.join(sorted(required))}"
            "，且不能包含未声明字段。"
        )
    for key in required | (optional & set(frozen)):
        value = frozen[key]
        if key == "release_channel":
            if not isinstance(value, str):
                raise TypeError("target_ref.release_channel 必须是字符串。")
            ReleaseChannel(value)
        else:
            if not isinstance(value, str):
                raise TypeError(f"target_ref.{key} 必须是字符串。")
            _validate_uuid(value, field_name=f"target_ref.{key}")
    return frozen


@dataclass(frozen=True, slots=True)
class QualityGate:
    """某一发布用途对 finding 数量、比例及必备质量维度的门禁。"""

    max_warning_count: int
    max_warning_ratio: float
    max_error_count: int
    max_error_ratio: float
    required_dimensions: tuple[QualityDimension, ...]
    block_on_critical: bool = True

    def __post_init__(self) -> None:
        for field_name in ("max_warning_count", "max_error_count"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"quality_gate.{field_name} 必须是非负整数。")
        for field_name in ("max_warning_ratio", "max_error_ratio"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"quality_gate.{field_name} 必须是数值。")
            if not 0 <= float(value) <= 1:
                raise ValueError(f"quality_gate.{field_name} 必须在 0 到 1 之间。")
            object.__setattr__(self, field_name, float(value))
        dimensions = tuple(self.required_dimensions)
        if any(not isinstance(item, QualityDimension) for item in dimensions):
            raise TypeError("required_dimensions 必须由 QualityDimension 组成。")
        if not dimensions or len(dimensions) != len(set(dimensions)):
            raise ValueError("required_dimensions 必须非空且不能重复。")
        if not isinstance(self.block_on_critical, bool):
            raise TypeError("block_on_critical 必须是 bool。")
        object.__setattr__(
            self,
            "required_dimensions",
            tuple(sorted(dimensions, key=lambda item: item.value)),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "max_warning_count": self.max_warning_count,
                "max_warning_ratio": self.max_warning_ratio,
                "max_error_count": self.max_error_count,
                "max_error_ratio": self.max_error_ratio,
                "required_dimensions": self.required_dimensions,
                "block_on_critical": self.block_on_critical,
            }
        )


@dataclass(frozen=True, slots=True)
class QualityWaiverPolicy:
    """质量问题豁免的权限、用途、最长时间和双人审批约束。"""

    enabled: bool
    allowed_approver_roles: tuple[str, ...]
    allowed_purposes: tuple[Purpose, ...]
    max_duration_seconds: int
    approval_required: bool = True
    distinct_approver_required: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise TypeError("quality_waiver_policy.enabled 必须是 bool。")
        roles = tuple(self.allowed_approver_roles)
        if any(
            not isinstance(role, str)
            or not role
            or role != role.strip()
            or len(role) > 96
            or _ACTOR_REF_PATTERN.fullmatch(role) is None
            for role in roles
        ):
            raise ValueError("allowed_approver_roles 必须是稳定且不超过 96 字符的角色引用。")
        purposes = tuple(self.allowed_purposes)
        if any(not isinstance(purpose, Purpose) for purpose in purposes):
            raise TypeError("allowed_purposes 必须由 Purpose 组成。")
        if len(roles) != len(set(roles)) or len(purposes) != len(set(purposes)):
            raise ValueError("waiver 角色和用途不能重复。")
        if (
            isinstance(self.max_duration_seconds, bool)
            or not isinstance(self.max_duration_seconds, int)
            or not 0 <= self.max_duration_seconds <= 31_536_000
        ):
            raise ValueError("max_duration_seconds 必须在 0 到 31536000 之间。")
        if not isinstance(self.approval_required, bool) or not isinstance(
            self.distinct_approver_required,
            bool,
        ):
            raise TypeError("waiver 审批开关必须是 bool。")
        if self.enabled:
            if (
                not roles
                or not purposes
                or self.max_duration_seconds < 1
                or not self.approval_required
            ):
                raise ValueError("启用 waive 必须声明审批角色、用途、有效期且强制审批。")
        elif (
            roles
            or purposes
            or self.max_duration_seconds != 0
            or self.approval_required
            or self.distinct_approver_required
        ):
            raise ValueError("禁用 waive 时权限、用途、期限和审批开关必须清空。")
        object.__setattr__(self, "allowed_approver_roles", tuple(sorted(roles)))
        object.__setattr__(
            self,
            "allowed_purposes",
            tuple(sorted(purposes, key=lambda item: item.value)),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "enabled": self.enabled,
                "allowed_approver_roles": self.allowed_approver_roles,
                "allowed_purposes": self.allowed_purposes,
                "max_duration_seconds": self.max_duration_seconds,
                "approval_required": self.approval_required,
                "distinct_approver_required": self.distinct_approver_required,
            }
        )


@dataclass(frozen=True, slots=True)
class AssetCheckDefinition:
    """与结构契约分离的版本化内容质量检查定义。"""

    id: str
    code: AssetCheckCode
    version: int
    status: DefinitionStatus
    target_kind: AssetCheckTargetKind
    target_ref: Mapping[str, object]
    quality_dimension: QualityDimension
    evaluator_ref: AssetCheckEvaluatorRef
    parameters: Mapping[str, object]
    default_severity: QualitySeverity
    execution_phase: AssetCheckExecutionPhase
    evidence_schema: Mapping[str, object]
    created_by: str
    created_at: datetime
    activated_at: datetime | None
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="asset_check_definition.id")
        if not isinstance(self.code, AssetCheckCode):
            raise TypeError("asset_check_definition.code 必须是 AssetCheckCode。")
        _validate_revision(self.version, field_name="asset_check_definition.version")
        if not isinstance(self.status, DefinitionStatus):
            raise TypeError("asset_check_definition.status 必须是 DefinitionStatus。")
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        )
        if not isinstance(self.target_kind, AssetCheckTargetKind):
            raise TypeError("target_kind 必须是 AssetCheckTargetKind。")
        if not isinstance(self.quality_dimension, QualityDimension):
            raise TypeError("quality_dimension 必须是 QualityDimension。")
        if not isinstance(self.evaluator_ref, AssetCheckEvaluatorRef):
            raise TypeError("evaluator_ref 必须是 AssetCheckEvaluatorRef。")
        if not isinstance(self.default_severity, QualitySeverity):
            raise TypeError("default_severity 必须是 QualitySeverity。")
        if self.default_severity is QualitySeverity.INFO:
            raise ValueError("资产检查的 default_severity 至少为 warning。")
        if not isinstance(self.execution_phase, AssetCheckExecutionPhase):
            raise TypeError("execution_phase 必须是 AssetCheckExecutionPhase。")
        _validate_actor_ref(self.created_by, field_name="asset_check_definition.created_by")
        if self.created_at is None:
            raise ValueError("asset_check_definition.created_at 必须带明确时区。")
        _validate_aware_datetime(self.created_at, field_name="created_at")
        _validate_aware_datetime(self.activated_at, field_name="activated_at")
        published = self.status in {
            DefinitionStatus.ACTIVE,
            DefinitionStatus.DEPRECATED,
            DefinitionStatus.RETIRED,
        }
        if published != (self.activated_at is not None):
            raise ValueError("AssetCheckDefinition 的 status 与 activated_at 不一致。")
        object.__setattr__(
            self,
            "target_ref",
            _normalize_target_ref(self.target_kind, self.target_ref),
        )
        object.__setattr__(
            self,
            "parameters",
            freeze_non_secret_json(
                self.parameters,
                field="asset_check_definition.parameters",
            ),
        )
        object.__setattr__(
            self,
            "evidence_schema",
            freeze_non_secret_json(
                self.evidence_schema,
                field="asset_check_definition.evidence_schema",
            ),
        )
        expected_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_hash:
            raise ValueError("definition_hash 与 canonical AssetCheckDefinition 不一致。")
        object.__setattr__(self, "definition_hash", expected_hash)

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "code": self.code,
                "version": self.version,
                "target_kind": self.target_kind,
                "target_ref": self.target_ref,
                "quality_dimension": self.quality_dimension,
                "evaluator_ref": self.evaluator_ref,
                "parameters": self.parameters,
                "default_severity": self.default_severity,
                "execution_phase": self.execution_phase,
                "evidence_schema": self.evidence_schema,
            }
        )

    def transition(
        self,
        target: DefinitionStatus,
        *,
        occurred_at: datetime,
    ) -> AssetCheckDefinition:
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        lifecycle = DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        ).transition(target)
        activated_at = self.activated_at
        if lifecycle.status is DefinitionStatus.ACTIVE:
            activated_at = occurred_at
        return replace(self, status=lifecycle.status, activated_at=activated_at)


@dataclass(frozen=True, slots=True)
class QualityPolicyCheckSpec:
    """QualityPolicy 中冻结并排序的具体检查定义版本引用。"""

    sequence: int
    asset_check_definition_id: str
    asset_check_code: AssetCheckCode
    asset_check_version: int
    required: bool
    severity_override: QualitySeverity | None = None

    def __post_init__(self) -> None:
        _validate_revision(self.sequence, field_name="quality_policy_check_spec.sequence")
        _validate_uuid(
            self.asset_check_definition_id,
            field_name="asset_check_definition_id",
        )
        if not isinstance(self.asset_check_code, AssetCheckCode):
            raise TypeError("asset_check_code 必须是 AssetCheckCode。")
        _validate_revision(
            self.asset_check_version,
            field_name="asset_check_version",
        )
        if not isinstance(self.required, bool):
            raise TypeError("quality_policy_check_spec.required 必须是 bool。")
        if self.severity_override is not None and not isinstance(
            self.severity_override,
            QualitySeverity,
        ):
            raise TypeError("severity_override 必须为空或 QualitySeverity。")
        if self.severity_override is QualitySeverity.INFO:
            raise ValueError("severity_override 不能把检查降为 info。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "sequence": self.sequence,
                "asset_check_definition_id": self.asset_check_definition_id,
                "asset_check_code": self.asset_check_code,
                "asset_check_version": self.asset_check_version,
                "required": self.required,
                "severity_override": self.severity_override,
            }
        )


@dataclass(frozen=True, slots=True)
class QualityPolicyVersion:
    """按 DataContract 版本化的 research/production 质量用途门禁。"""

    id: str
    data_contract_id: str
    version: int
    status: DefinitionStatus
    check_specs: tuple[QualityPolicyCheckSpec, ...]
    research_gate: QualityGate
    production_gate: QualityGate
    waiver_policy: QualityWaiverPolicy
    created_by: str
    created_at: datetime
    activated_at: datetime | None
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="quality_policy_version.id")
        _validate_uuid(self.data_contract_id, field_name="data_contract_id")
        _validate_revision(self.version, field_name="quality_policy_version.version")
        if not isinstance(self.status, DefinitionStatus):
            raise TypeError("quality_policy_version.status 必须是 DefinitionStatus。")
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        )
        specs = tuple(self.check_specs)
        if not specs or any(not isinstance(spec, QualityPolicyCheckSpec) for spec in specs):
            raise ValueError("QualityPolicyVersion 必须包含至少一个检查版本。")
        if tuple(spec.sequence for spec in specs) != tuple(range(1, len(specs) + 1)):
            raise ValueError("质量检查必须按 sequence=1..N 排序且连续。")
        if len({spec.asset_check_definition_id for spec in specs}) != len(specs):
            raise ValueError("同一 QualityPolicyVersion 不能重复引用检查定义。")
        if len({spec.asset_check_code for spec in specs}) != len(specs):
            raise ValueError("同一 QualityPolicyVersion 不能重复引用同一 check code。")
        if not isinstance(self.research_gate, QualityGate) or not isinstance(
            self.production_gate,
            QualityGate,
        ):
            raise TypeError("research_gate 和 production_gate 必须是 QualityGate。")
        if not isinstance(self.waiver_policy, QualityWaiverPolicy):
            raise TypeError("waiver_policy 必须是 QualityWaiverPolicy。")
        if (
            self.production_gate.max_warning_count > self.research_gate.max_warning_count
            or self.production_gate.max_warning_ratio > self.research_gate.max_warning_ratio
            or self.production_gate.max_error_count > self.research_gate.max_error_count
            or self.production_gate.max_error_ratio > self.research_gate.max_error_ratio
            or not set(self.research_gate.required_dimensions)
            <= set(self.production_gate.required_dimensions)
            or (self.research_gate.block_on_critical and not self.production_gate.block_on_critical)
        ):
            raise ValueError("production_gate 不得比 research_gate 更宽松。")
        _validate_actor_ref(self.created_by, field_name="quality_policy_version.created_by")
        if self.created_at is None:
            raise ValueError("quality_policy_version.created_at 必须带明确时区。")
        _validate_aware_datetime(self.created_at, field_name="created_at")
        _validate_aware_datetime(self.activated_at, field_name="activated_at")
        published = self.status in {
            DefinitionStatus.ACTIVE,
            DefinitionStatus.DEPRECATED,
            DefinitionStatus.RETIRED,
        }
        if published != (self.activated_at is not None):
            raise ValueError("QualityPolicyVersion 的 status 与 activated_at 不一致。")
        object.__setattr__(self, "check_specs", specs)
        expected_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_hash:
            raise ValueError("definition_hash 与 canonical QualityPolicyVersion 不一致。")
        object.__setattr__(self, "definition_hash", expected_hash)

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_contract_id": self.data_contract_id,
                "version": self.version,
                "check_specs": self.check_specs,
                "research_gate": self.research_gate,
                "production_gate": self.production_gate,
                "waiver_policy": self.waiver_policy,
            }
        )

    def transition(
        self,
        target: DefinitionStatus,
        *,
        occurred_at: datetime,
    ) -> QualityPolicyVersion:
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        lifecycle = DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        ).transition(target)
        activated_at = self.activated_at
        if lifecycle.status is DefinitionStatus.ACTIVE:
            activated_at = occurred_at
        return replace(self, status=lifecycle.status, activated_at=activated_at)


@dataclass(frozen=True, slots=True)
class QualityFinding:
    code: str
    severity: QualitySeverity
    message: str
    location: Mapping[str, object]
    observed_value: object = None
    expected_value: object = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.code, str)
            or len(self.code) > 96
            or _FINDING_CODE_PATTERN.fullmatch(self.code) is None
        ):
            raise ValueError("quality_finding.code 必须是长度不超过 96 的小写 snake_case。")
        if not isinstance(self.severity, QualitySeverity):
            raise TypeError("quality_finding.severity 必须是 QualitySeverity。")
        _validate_text(
            self.message,
            field_name="quality_finding.message",
            max_length=2000,
            required=True,
        )
        object.__setattr__(
            self,
            "location",
            freeze_non_secret_json(
                self.location,
                field="quality_finding.location",
            ),
        )
        object.__setattr__(
            self,
            "observed_value",
            _freeze_json_value(
                self.observed_value,
                field_name="quality_finding.observed_value",
            ),
        )
        object.__setattr__(
            self,
            "expected_value",
            _freeze_json_value(
                self.expected_value,
                field_name="quality_finding.expected_value",
            ),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "code": self.code,
                "severity": self.severity,
                "message": self.message,
                "location": self.location,
                "observed_value": self.observed_value,
                "expected_value": self.expected_value,
            }
        )


@dataclass(frozen=True, slots=True)
class QualityEvidenceRef:
    kind: QualityEvidenceKind
    reference: str
    content_hash: ContentHash | None
    metadata: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.kind, QualityEvidenceKind):
            raise TypeError("quality_evidence.kind 必须是 QualityEvidenceKind。")
        if (
            not isinstance(self.reference, str)
            or len(self.reference) > 1000
            or _REFERENCE_PATTERN.fullmatch(self.reference) is None
        ):
            raise ValueError("quality_evidence.reference 必须是稳定且不超过 1000 字符的引用。")
        if self.content_hash is not None and not isinstance(self.content_hash, ContentHash):
            raise TypeError("quality_evidence.content_hash 必须为空或 ContentHash。")
        object.__setattr__(
            self,
            "metadata",
            freeze_non_secret_json(
                self.metadata,
                field="quality_evidence.metadata",
            ),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "kind": self.kind,
                "reference": self.reference,
                "content_hash": self.content_hash,
                "metadata": self.metadata,
            }
        )


@dataclass(frozen=True, slots=True)
class AssetCheckResult:
    """一次检查的不可变事实；重检必须创建新 id。"""

    id: str
    asset_check_definition_id: str
    quality_policy_version_id: str
    data_asset_id: str
    data_contract_id: str
    run_id: str
    asset_materialization_id: str
    partition_key: PartitionKey | None
    status: AssetCheckResultStatus
    severity: QualitySeverity
    metrics: Mapping[str, object]
    findings: tuple[QualityFinding, ...]
    evidence_refs: tuple[QualityEvidenceRef, ...]
    result_message: str | None
    started_at: datetime
    completed_at: datetime
    result_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in (
            "id",
            "asset_check_definition_id",
            "quality_policy_version_id",
            "data_asset_id",
            "data_contract_id",
            "run_id",
            "asset_materialization_id",
        ):
            _validate_uuid(getattr(self, field_name), field_name=field_name)
        if self.partition_key is not None and not isinstance(
            self.partition_key,
            PartitionKey,
        ):
            raise TypeError("partition_key 必须为空或 PartitionKey。")
        if not isinstance(self.status, AssetCheckResultStatus):
            raise TypeError("asset_check_result.status 必须是 AssetCheckResultStatus。")
        if not isinstance(self.severity, QualitySeverity):
            raise TypeError("asset_check_result.severity 必须是 QualitySeverity。")
        _validate_text(
            self.result_message,
            field_name="asset_check_result.result_message",
            max_length=4000,
            required=False,
        )
        _validate_aware_datetime(self.started_at, field_name="started_at")
        _validate_aware_datetime(self.completed_at, field_name="completed_at")
        if self.started_at is None or self.completed_at is None:
            raise ValueError("AssetCheckResult 必须保存开始和完成时间。")
        if self.completed_at < self.started_at:
            raise ValueError("completed_at 不能早于 started_at。")
        object.__setattr__(
            self,
            "metrics",
            freeze_non_secret_json(
                self.metrics,
                field="asset_check_result.metrics",
            ),
        )
        findings = tuple(self.findings)
        evidence_refs = tuple(self.evidence_refs)
        if any(not isinstance(item, QualityFinding) for item in findings):
            raise TypeError("findings 必须由 QualityFinding 组成。")
        if any(not isinstance(item, QualityEvidenceRef) for item in evidence_refs):
            raise TypeError("evidence_refs 必须由 QualityEvidenceRef 组成。")
        if len({(item.code, stable_hash(item.location).value) for item in findings}) != len(
            findings
        ):
            raise ValueError("同一结果不能重复记录相同 code 和 location 的 finding。")
        if len({(item.kind, item.reference, item.content_hash) for item in evidence_refs}) != len(
            evidence_refs
        ):
            raise ValueError("同一结果不能重复记录相同证据引用。")
        max_finding_severity = max(
            (item.severity for item in findings),
            key=lambda item: _SEVERITY_RANK[item],
            default=QualitySeverity.INFO,
        )
        if self.status is AssetCheckResultStatus.PASSED:
            if self.severity is not QualitySeverity.INFO or any(
                _SEVERITY_RANK[item.severity] >= _SEVERITY_RANK[QualitySeverity.WARNING]
                for item in findings
            ):
                raise ValueError("passed 结果只能包含 info finding，且 severity 必须为 info。")
        elif self.status is AssetCheckResultStatus.FAILED:
            if not findings or self.severity is not max_finding_severity:
                raise ValueError("failed 结果必须有 finding，且 severity 等于最高 finding 级别。")
            if self.severity is QualitySeverity.INFO:
                raise ValueError("failed 结果的 severity 至少为 warning。")
        elif self.status is AssetCheckResultStatus.ERROR:
            if not self.result_message or self.severity not in {
                QualitySeverity.ERROR,
                QualitySeverity.CRITICAL,
            }:
                raise ValueError("error 结果必须有说明，且 severity 为 error/critical。")
        elif not self.result_message or findings or self.severity is not QualitySeverity.INFO:
            raise ValueError("skipped 结果必须有说明、无 finding，且 severity 为 info。")
        object.__setattr__(self, "findings", findings)
        object.__setattr__(self, "evidence_refs", evidence_refs)
        expected_hash = stable_hash(self.result_payload())
        if self.result_hash is not None and self.result_hash != expected_hash:
            raise ValueError("result_hash 与 canonical AssetCheckResult 不一致。")
        object.__setattr__(self, "result_hash", expected_hash)

    def result_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "asset_check_definition_id": self.asset_check_definition_id,
                "quality_policy_version_id": self.quality_policy_version_id,
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "run_id": self.run_id,
                "asset_materialization_id": self.asset_materialization_id,
                "partition_key": self.partition_key,
                "status": self.status,
                "severity": self.severity,
                "metrics": self.metrics,
                "findings": self.findings,
                "evidence_refs": self.evidence_refs,
                "result_message": self.result_message,
                "started_at": self.started_at,
                "completed_at": self.completed_at,
            }
        )


@dataclass(frozen=True, slots=True)
class QualityIssue:
    """质量异常的人工工作项；其状态变化不改写关联检查结果。"""

    id: str
    data_asset_id: str
    data_contract_id: str
    result_ids: tuple[str, ...]
    status: QualityIssueStatus
    title: str
    description: str
    owner: str | None
    resolution: str | None
    approved_by: str | None
    applicable_purposes: tuple[Purpose, ...]
    waiver_expires_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    waived_at: datetime | None
    lock_version: int = 1

    def __post_init__(self) -> None:
        for field_name in ("id", "data_asset_id", "data_contract_id"):
            _validate_uuid(getattr(self, field_name), field_name=field_name)
        result_ids = tuple(sorted(self.result_ids))
        if not result_ids or len(result_ids) != len(set(result_ids)):
            raise ValueError("QualityIssue 必须关联至少一个且不重复的 AssetCheckResult。")
        for result_id in result_ids:
            _validate_uuid(result_id, field_name="quality_issue.result_id")
        if not isinstance(self.status, QualityIssueStatus):
            raise TypeError("quality_issue.status 必须是 QualityIssueStatus。")
        _validate_text(self.title, field_name="quality_issue.title", max_length=240, required=True)
        _validate_text(
            self.description,
            field_name="quality_issue.description",
            max_length=8000,
            required=True,
        )
        if self.owner is not None:
            _validate_actor_ref(self.owner, field_name="quality_issue.owner")
        _validate_text(
            self.resolution,
            field_name="quality_issue.resolution",
            max_length=8000,
            required=False,
        )
        if self.approved_by is not None:
            _validate_actor_ref(self.approved_by, field_name="quality_issue.approved_by")
        purposes = tuple(self.applicable_purposes)
        if any(not isinstance(item, Purpose) for item in purposes):
            raise TypeError("applicable_purposes 必须由 Purpose 组成。")
        if len(purposes) != len(set(purposes)):
            raise ValueError("applicable_purposes 不能重复。")
        _validate_actor_ref(self.created_by, field_name="quality_issue.created_by")
        for field_name in (
            "created_at",
            "updated_at",
            "acknowledged_at",
            "resolved_at",
            "waived_at",
            "waiver_expires_at",
        ):
            _validate_aware_datetime(getattr(self, field_name), field_name=field_name)
        if self.created_at is None or self.updated_at is None:
            raise ValueError("QualityIssue 必须保存 created_at 和 updated_at。")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at 不能早于 created_at。")
        if (
            isinstance(self.lock_version, bool)
            or not isinstance(self.lock_version, int)
            or self.lock_version < 1
        ):
            raise ValueError("quality_issue.lock_version 必须是正整数。")
        if self.status is QualityIssueStatus.OPEN:
            if (
                any(
                    value is not None
                    for value in (
                        self.owner,
                        self.resolution,
                        self.approved_by,
                        self.acknowledged_at,
                        self.resolved_at,
                        self.waived_at,
                        self.waiver_expires_at,
                    )
                )
                or purposes
            ):
                raise ValueError("open QualityIssue 不能预填处置、审批或关闭字段。")
        elif self.status is QualityIssueStatus.ACKNOWLEDGED:
            if self.owner is None or self.acknowledged_at is None:
                raise ValueError("acknowledged QualityIssue 必须保存 owner 和 acknowledged_at。")
            if (
                any(
                    value is not None
                    for value in (
                        self.resolution,
                        self.approved_by,
                        self.resolved_at,
                        self.waived_at,
                        self.waiver_expires_at,
                    )
                )
                or purposes
            ):
                raise ValueError("acknowledged QualityIssue 不能预填解决或豁免字段。")
        elif self.status is QualityIssueStatus.RESOLVED:
            if self.owner is None or not self.resolution or self.resolved_at is None:
                raise ValueError(
                    "resolved QualityIssue 必须保存 owner、resolution 和 resolved_at。"
                )
            if (
                any(
                    value is not None
                    for value in (
                        self.approved_by,
                        self.waived_at,
                        self.waiver_expires_at,
                    )
                )
                or purposes
            ):
                raise ValueError("resolved QualityIssue 不能保存豁免字段。")
        elif (
            self.owner is None
            or not self.resolution
            or self.approved_by is None
            or not purposes
            or self.waived_at is None
            or self.waiver_expires_at is None
        ):
            raise ValueError("waived QualityIssue 必须保存 owner、理由、批准人、用途和有效期。")
        elif self.resolved_at is not None or self.waiver_expires_at <= self.waived_at:
            raise ValueError("waived QualityIssue 的过期时间必须晚于 waived_at，且不能 resolved。")
        object.__setattr__(self, "result_ids", result_ids)
        object.__setattr__(
            self,
            "applicable_purposes",
            tuple(sorted(purposes, key=lambda item: item.value)),
        )

    def acknowledge(
        self,
        *,
        owner: str,
        occurred_at: datetime,
    ) -> QualityIssue:
        if self.status is not QualityIssueStatus.OPEN:
            raise ValueError("只有 open QualityIssue 可以被 acknowledged。")
        return replace(
            self,
            status=QualityIssueStatus.ACKNOWLEDGED,
            owner=owner,
            acknowledged_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def resolve(
        self,
        *,
        owner: str,
        resolution: str,
        occurred_at: datetime,
    ) -> QualityIssue:
        if self.status not in {
            QualityIssueStatus.OPEN,
            QualityIssueStatus.ACKNOWLEDGED,
        }:
            raise ValueError("只有 open/acknowledged QualityIssue 可以被 resolved。")
        return replace(
            self,
            status=QualityIssueStatus.RESOLVED,
            owner=owner,
            resolution=resolution,
            acknowledged_at=self.acknowledged_at,
            resolved_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def waive(
        self,
        *,
        owner: str,
        resolution: str,
        approved_by: str,
        applicable_purposes: tuple[Purpose, ...],
        waiver_expires_at: datetime,
        occurred_at: datetime,
    ) -> QualityIssue:
        if self.status not in {
            QualityIssueStatus.OPEN,
            QualityIssueStatus.ACKNOWLEDGED,
        }:
            raise ValueError("只有 open/acknowledged QualityIssue 可以被 waived。")
        return replace(
            self,
            status=QualityIssueStatus.WAIVED,
            owner=owner,
            resolution=resolution,
            approved_by=approved_by,
            applicable_purposes=applicable_purposes,
            waiver_expires_at=waiver_expires_at,
            waived_at=occurred_at,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )

    def reopen(self, *, occurred_at: datetime) -> QualityIssue:
        if self.status not in {
            QualityIssueStatus.RESOLVED,
            QualityIssueStatus.WAIVED,
        }:
            raise ValueError("只有 resolved/waived QualityIssue 可以重新打开。")
        return replace(
            self,
            status=QualityIssueStatus.OPEN,
            owner=None,
            resolution=None,
            approved_by=None,
            applicable_purposes=(),
            waiver_expires_at=None,
            acknowledged_at=None,
            resolved_at=None,
            waived_at=None,
            updated_at=occurred_at,
            lock_version=self.lock_version + 1,
        )


def validate_asset_check_definition_target(
    definition: AssetCheckDefinition,
    *,
    assets: Mapping[str, DataAsset],
    materializations: Mapping[str, MaterializationDefinition],
    sources: Mapping[str, Source],
    source_streams: Mapping[str, SourceStream],
    source_selection_policies: Mapping[str, SourceSelectionPolicy],
) -> None:
    """激活前验证多态 target_ref 指向存在且可用的目标聚合。"""

    target = definition.target_ref
    referenced: object
    if definition.target_kind in {
        AssetCheckTargetKind.ASSET,
        AssetCheckTargetKind.SERVING,
    }:
        referenced = assets.get(str(target["data_asset_id"]))
        active = isinstance(referenced, DataAsset) and referenced.status is AssetStatus.ACTIVE
    elif definition.target_kind is AssetCheckTargetKind.MATERIALIZATION:
        referenced = materializations.get(str(target["materialization_definition_id"]))
        active = (
            isinstance(referenced, MaterializationDefinition)
            and referenced.status is DefinitionStatus.ACTIVE
        )
    elif definition.target_kind is AssetCheckTargetKind.CROSS_SOURCE:
        referenced = source_selection_policies.get(str(target["source_selection_policy_id"]))
        active = (
            isinstance(referenced, SourceSelectionPolicy)
            and referenced.status is DefinitionStatus.ACTIVE
        )
    else:
        source = sources.get(str(target["source_id"]))
        referenced = source
        active = isinstance(source, Source) and not source.is_retired
        stream_id = target.get("source_stream_id")
        if stream_id is not None:
            stream = source_streams.get(str(stream_id))
            if (
                not isinstance(source, Source)
                or not isinstance(stream, SourceStream)
                or stream.source_id != source.id
            ):
                raise ValueError("AssetCheckDefinition 的 SourceStream 不属于目标 Source。")
            active = active and stream.enabled
    if referenced is None:
        raise ValueError("AssetCheckDefinition target_ref 引用了不存在的目标。")
    if definition.status is DefinitionStatus.ACTIVE and not active:
        raise ValueError("active AssetCheckDefinition 只能引用 active/enabled 目标。")


def validate_quality_policy_references(
    policy: QualityPolicyVersion,
    *,
    contract: DataContract,
    definitions: Mapping[str, AssetCheckDefinition],
) -> None:
    """验证政策引用的检查版本、契约默认政策和必备质量维度。"""

    if policy.data_contract_id != contract.id:
        raise ValueError("QualityPolicyVersion 引用了不同的 DataContract。")
    if policy.status is DefinitionStatus.ACTIVE:
        if contract.status is not DefinitionStatus.ACTIVE:
            raise ValueError("active QualityPolicyVersion 只能绑定 active DataContract。")
        if contract.default_quality_policy_version_id != policy.id:
            raise ValueError("active DataContract 必须把当前 QualityPolicyVersion 设为默认政策。")
    resolved: list[tuple[QualityPolicyCheckSpec, AssetCheckDefinition]] = []
    for spec in policy.check_specs:
        definition = definitions.get(spec.asset_check_definition_id)
        if definition is None:
            raise ValueError("QualityPolicyVersion 引用了不存在的 AssetCheckDefinition。")
        if (
            definition.code != spec.asset_check_code
            or definition.version != spec.asset_check_version
        ):
            raise ValueError("QualityPolicyVersion 冻结的 check code/version 与定义不一致。")
        if (
            policy.status is DefinitionStatus.ACTIVE
            and definition.status is not DefinitionStatus.ACTIVE
        ):
            raise ValueError("active QualityPolicyVersion 只能引用 active 检查定义。")
        resolved.append((spec, definition))
    required_dimensions = {
        definition.quality_dimension for spec, definition in resolved if spec.required
    }
    gate_dimensions = set(policy.research_gate.required_dimensions) | set(
        policy.production_gate.required_dimensions
    )
    missing = gate_dimensions - required_dimensions
    if missing:
        raise ValueError(
            "质量政策门禁声明了没有 required check 覆盖的维度："
            + ", ".join(sorted(item.value for item in missing))
            + "。"
        )


def validate_asset_check_result_references(
    result: AssetCheckResult,
    *,
    asset: DataAsset,
    contract: DataContract,
    definition: AssetCheckDefinition,
    policy: QualityPolicyVersion,
) -> None:
    """证明检查事实冻结了真实资产、契约、检查与政策版本。"""

    if result.data_asset_id != asset.id:
        raise ValueError("AssetCheckResult 引用了不同的 DataAsset。")
    if result.data_contract_id != contract.id or contract.data_asset_id != asset.id:
        raise ValueError("AssetCheckResult 的 DataContract 不属于目标 DataAsset。")
    if result.asset_check_definition_id != definition.id:
        raise ValueError("AssetCheckResult 引用了不同的 AssetCheckDefinition。")
    if result.quality_policy_version_id != policy.id or policy.data_contract_id != contract.id:
        raise ValueError("AssetCheckResult 的 QualityPolicyVersion 不属于目标契约。")
    if not any(
        spec.asset_check_definition_id == definition.id
        and spec.asset_check_code == definition.code
        and spec.asset_check_version == definition.version
        for spec in policy.check_specs
    ):
        raise ValueError("AssetCheckResult 的检查定义未被实际政策版本引用。")


def validate_quality_issue_results(
    issue: QualityIssue,
    *,
    results: Mapping[str, AssetCheckResult],
) -> None:
    """保证一个问题只聚合同一资产契约的现有检查事实。"""

    for result_id in issue.result_ids:
        result = results.get(result_id)
        if result is None:
            raise ValueError("QualityIssue 引用了不存在的 AssetCheckResult。")
        if (
            result.data_asset_id != issue.data_asset_id
            or result.data_contract_id != issue.data_contract_id
        ):
            raise ValueError("QualityIssue 不能关联其他资产或契约的检查结果。")


def validate_quality_issue_waiver(
    issue: QualityIssue,
    *,
    policy: QualityPolicyVersion,
    approver_roles: tuple[str, ...],
) -> None:
    """按实际政策验证 waived issue 的权限、用途、期限与职责分离。"""

    if issue.status is not QualityIssueStatus.WAIVED:
        raise ValueError("只有 waived QualityIssue 需要执行豁免政策校验。")
    waiver = policy.waiver_policy
    if not waiver.enabled:
        raise ValueError("当前 QualityPolicyVersion 不允许 waive。")
    if issue.approved_by is None or issue.waived_at is None or issue.waiver_expires_at is None:
        raise AssertionError("waived QualityIssue 缺少领域构造时应保证的审批证据。")
    if not set(approver_roles) & set(waiver.allowed_approver_roles):
        raise ValueError("批准人不具备 QualityPolicyVersion 允许的 waive 角色。")
    if not set(issue.applicable_purposes) <= set(waiver.allowed_purposes):
        raise ValueError("QualityIssue 的 waive 用途超出政策允许范围。")
    duration = (issue.waiver_expires_at - issue.waived_at).total_seconds()
    if duration > waiver.max_duration_seconds:
        raise ValueError("QualityIssue 的 waive 有效期超过政策上限。")
    if waiver.distinct_approver_required and issue.approved_by in {
        issue.created_by,
        issue.owner,
    }:
        raise ValueError("waive 批准人必须与问题创建人和负责人职责分离。")
