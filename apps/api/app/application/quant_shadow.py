"""WealthQuant 能力级 shadow、差异证据与切换门禁。"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields, is_dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum, StrEnum
from types import MappingProxyType
from typing import Protocol, TypeVar, cast


class QuantCapability(StrEnum):
    DATA_SNAPSHOT_BUILD = "data.snapshot_build"
    DATA_SNAPSHOT_READ = "data.snapshot_read"
    EXPERIMENT_REGISTRY = "research.experiment_registry"
    ARTIFACT_READ = "research.artifact_read"
    MODEL_TRAINING = "research.model_training"
    RISK_PROJECTION = "risk.projection"
    PORTFOLIO_OPTIMIZATION = "portfolio.optimization"
    FACTOR_RISK = "risk.factor"
    VECTORBT_SCREEN = "backtest.vectorbt_screen"
    EVENT_BACKTEST = "backtest.event"
    LEGACY_IMPORT_PLAN = "compatibility.legacy_readonly"
    QLIB_WORKFLOW = "research.qlib_workflow"


class QuantCapabilityMode(StrEnum):
    LEGACY = "legacy"
    SHADOW = "shadow"
    WEALTH_QUANT = "wealth_quant"


class QuantShadowOutcome(StrEnum):
    NOT_COMPARED = "not_compared"
    MATCHED = "matched"
    MISMATCHED = "mismatched"
    CANDIDATE_FAILED = "candidate_failed"
    LEGACY_FAILED = "legacy_failed"


class QuantExecutionBackend(StrEnum):
    LEGACY = "legacy"
    WEALTH_QUANT = "wealth_quant"


class QuantDifferenceKind(StrEnum):
    MISSING = "missing"
    TYPE = "type"
    VALUE = "value"
    NUMERIC = "numeric"


class QuantProductionInventoryStatus(StrEnum):
    BLOCKED_NO_TARGET = "BLOCKED_NO_TARGET"
    NOT_APPLICABLE_GREENFIELD = "NOT_APPLICABLE_GREENFIELD"
    COMPLETE = "COMPLETE"


class QuantCutoverBlockedError(RuntimeError):
    """能力尚未取得切换授权或证据。"""


class QuantCutoverExecutionError(RuntimeError):
    """已切换能力的 WealthQuant 权威调用失败；不得静默回退。"""


@dataclass(frozen=True, slots=True)
class QuantComparisonPolicy:
    absolute_tolerance: float = 1e-8
    relative_tolerance: float = 1e-6
    ignored_paths: tuple[str, ...] = ()
    maximum_differences: int = 100

    def __post_init__(self) -> None:
        if self.absolute_tolerance < 0 or self.relative_tolerance < 0:
            raise ValueError("shadow 数值容差不能小于 0。")
        if not 1 <= self.maximum_differences <= 1_000:
            raise ValueError("shadow maximum_differences 必须位于 1 到 1000。")
        if any(not path.strip() for path in self.ignored_paths):
            raise ValueError("shadow ignored_paths 不能包含空路径。")


@dataclass(frozen=True, slots=True)
class QuantCapabilityPolicy:
    capability: QuantCapability
    mode: QuantCapabilityMode = QuantCapabilityMode.LEGACY
    comparison: QuantComparisonPolicy = QuantComparisonPolicy()
    required_public_capability: str | None = None
    required_optional_dependencies: tuple[str, ...] = ()
    minimum_shadow_samples: int = 20
    minimum_consecutive_matches: int = 5
    maximum_mismatch_rate: float = 0.0
    production_inventory_status: QuantProductionInventoryStatus = (
        QuantProductionInventoryStatus.BLOCKED_NO_TARGET
    )
    cutover_authorized: bool = False
    approval_reference: str | None = None
    evidence_report_hash: str | None = None
    policy_version: str = "wealth-os.quant-cutover-policy/v1"

    def __post_init__(self) -> None:
        if self.minimum_shadow_samples < 1 or self.minimum_consecutive_matches < 1:
            raise ValueError("shadow 样本数与连续匹配数必须大于 0。")
        if self.minimum_consecutive_matches > self.minimum_shadow_samples:
            raise ValueError("连续匹配数不能超过最小 shadow 样本数。")
        if not 0 <= self.maximum_mismatch_rate <= 1:
            raise ValueError("maximum_mismatch_rate 必须位于 0 到 1。")
        if self.required_public_capability is None:
            object.__setattr__(self, "required_public_capability", self.capability.value)
        object.__setattr__(
            self,
            "required_optional_dependencies",
            tuple(sorted(set(self.required_optional_dependencies))),
        )


@dataclass(frozen=True, slots=True)
class QuantShadowDifference:
    path: str
    kind: QuantDifferenceKind
    absolute_difference: float | None = None
    relative_difference: float | None = None


@dataclass(frozen=True, slots=True)
class QuantShadowEvidence:
    correlation_id: str
    capability: QuantCapability
    mode: QuantCapabilityMode
    selected_backend: QuantExecutionBackend
    outcome: QuantShadowOutcome
    input_hash: str
    legacy_output_hash: str | None
    candidate_output_hash: str | None
    differences: tuple[QuantShadowDifference, ...]
    occurred_at: datetime
    policy_version: str
    package_version: str | None = None
    public_api_version: str | None = None
    error_code: str | None = None
    evidence_hash: str | None = None

    def __post_init__(self) -> None:
        if not self.correlation_id.strip() or len(self.correlation_id) > 256:
            raise ValueError("shadow correlation_id 必须是长度不超过 256 的非空字符串。")
        occurred_at = self.occurred_at
        if occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
            raise ValueError("shadow occurred_at 必须带明确时区。")
        object.__setattr__(self, "occurred_at", occurred_at.astimezone(UTC))
        expected = _content_hash(self.payload())
        if self.evidence_hash is not None and self.evidence_hash != expected:
            raise ValueError("shadow evidence_hash 与证据内容不一致。")
        object.__setattr__(self, "evidence_hash", expected)

    def payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "schema_version": "wealth-os.quant-shadow-evidence/v1",
                "correlation_id": self.correlation_id,
                "capability": self.capability.value,
                "mode": self.mode.value,
                "selected_backend": self.selected_backend.value,
                "outcome": self.outcome.value,
                "input_hash": self.input_hash,
                "legacy_output_hash": self.legacy_output_hash,
                "candidate_output_hash": self.candidate_output_hash,
                "differences": tuple(
                    {
                        "path": item.path,
                        "kind": item.kind.value,
                        "absolute_difference": item.absolute_difference,
                        "relative_difference": item.relative_difference,
                    }
                    for item in self.differences
                ),
                "occurred_at": self.occurred_at,
                "policy_version": self.policy_version,
                "package_version": self.package_version,
                "public_api_version": self.public_api_version,
                "error_code": self.error_code,
            }
        )

    def summary(self) -> dict[str, object]:
        payload = dict(self.payload())
        payload["occurred_at"] = self.occurred_at.isoformat().replace("+00:00", "Z")
        return {
            **payload,
            "evidence_hash": self.evidence_hash,
            "difference_count": len(self.differences),
        }


class QuantShadowEvidenceSink(Protocol):
    def record(self, evidence: QuantShadowEvidence) -> None: ...


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class QuantShadowExecution[T]:
    result: T
    evidence: QuantShadowEvidence


@dataclass(frozen=True, slots=True)
class QuantCompatibilityView:
    compatible: bool
    capabilities: tuple[str, ...]
    optional_dependencies: Mapping[str, bool]
    package_version: str
    public_api_version: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "optional_dependencies",
            MappingProxyType(dict(self.optional_dependencies)),
        )


@dataclass(frozen=True, slots=True)
class QuantCutoverAssessment:
    capability: QuantCapability
    ready: bool
    blockers: tuple[str, ...]
    compared_samples: int
    matched_samples: int
    mismatched_samples: int
    candidate_failures: int
    consecutive_matches: int
    evidence_report_hash: str


class QuantShadowExecutor:
    """按能力执行 legacy、shadow 或 WealthQuant 权威路径。"""

    def __init__(self, sink: QuantShadowEvidenceSink | None = None) -> None:
        self._sink = sink

    def execute(
        self,
        *,
        policy: QuantCapabilityPolicy,
        correlation_id: str,
        input_payload: object,
        legacy: Callable[[], T],
        candidate: Callable[[], T],
        normalize: Callable[[T], object],
        compatibility: QuantCompatibilityView | None = None,
        now: datetime | None = None,
    ) -> QuantShadowExecution[T]:
        occurred_at = (now or datetime.now(UTC)).astimezone(UTC)
        input_hash = _content_hash(input_payload)
        package_version = compatibility.package_version if compatibility else None
        public_api_version = compatibility.public_api_version if compatibility else None

        if policy.mode is QuantCapabilityMode.LEGACY:
            result = legacy()
            evidence = self._evidence(
                policy=policy,
                correlation_id=correlation_id,
                selected_backend=QuantExecutionBackend.LEGACY,
                outcome=QuantShadowOutcome.NOT_COMPARED,
                input_hash=input_hash,
                legacy_output_hash=_content_hash(normalize(result)),
                candidate_output_hash=None,
                differences=(),
                occurred_at=occurred_at,
                package_version=package_version,
                public_api_version=public_api_version,
            )
            return QuantShadowExecution(result, evidence)

        if policy.mode is QuantCapabilityMode.SHADOW:
            try:
                legacy_result = legacy()
            except Exception:
                evidence = self._evidence(
                    policy=policy,
                    correlation_id=correlation_id,
                    selected_backend=QuantExecutionBackend.LEGACY,
                    outcome=QuantShadowOutcome.LEGACY_FAILED,
                    input_hash=input_hash,
                    legacy_output_hash=None,
                    candidate_output_hash=None,
                    differences=(),
                    occurred_at=occurred_at,
                    package_version=package_version,
                    public_api_version=public_api_version,
                    error_code="legacy_failed",
                )
                raise
            legacy_normalized = normalize(legacy_result)
            try:
                candidate_result = candidate()
                candidate_normalized = normalize(candidate_result)
            except Exception:
                evidence = self._evidence(
                    policy=policy,
                    correlation_id=correlation_id,
                    selected_backend=QuantExecutionBackend.LEGACY,
                    outcome=QuantShadowOutcome.CANDIDATE_FAILED,
                    input_hash=input_hash,
                    legacy_output_hash=_content_hash(legacy_normalized),
                    candidate_output_hash=None,
                    differences=(),
                    occurred_at=occurred_at,
                    package_version=package_version,
                    public_api_version=public_api_version,
                    error_code="candidate_failed",
                )
                return QuantShadowExecution(legacy_result, evidence)
            differences = compare_quant_outputs(
                legacy_normalized,
                candidate_normalized,
                policy.comparison,
            )
            evidence = self._evidence(
                policy=policy,
                correlation_id=correlation_id,
                selected_backend=QuantExecutionBackend.LEGACY,
                outcome=(
                    QuantShadowOutcome.MATCHED if not differences else QuantShadowOutcome.MISMATCHED
                ),
                input_hash=input_hash,
                legacy_output_hash=_content_hash(legacy_normalized),
                candidate_output_hash=_content_hash(candidate_normalized),
                differences=differences,
                occurred_at=occurred_at,
                package_version=package_version,
                public_api_version=public_api_version,
            )
            return QuantShadowExecution(legacy_result, evidence)

        self._require_cutover(policy, compatibility)
        try:
            candidate_result = candidate()
        except Exception as error:
            evidence = self._evidence(
                policy=policy,
                correlation_id=correlation_id,
                selected_backend=QuantExecutionBackend.WEALTH_QUANT,
                outcome=QuantShadowOutcome.CANDIDATE_FAILED,
                input_hash=input_hash,
                legacy_output_hash=None,
                candidate_output_hash=None,
                differences=(),
                occurred_at=occurred_at,
                package_version=package_version,
                public_api_version=public_api_version,
                error_code="candidate_failed",
            )
            raise QuantCutoverExecutionError(
                "WealthQuant 权威能力执行失败；不得静默回退，请显式回滚 capability policy。"
            ) from error
        candidate_normalized = normalize(candidate_result)
        try:
            legacy_result = legacy()
            legacy_normalized = normalize(legacy_result)
            differences = compare_quant_outputs(
                legacy_normalized,
                candidate_normalized,
                policy.comparison,
            )
            outcome = (
                QuantShadowOutcome.MATCHED if not differences else QuantShadowOutcome.MISMATCHED
            )
            legacy_hash = _content_hash(legacy_normalized)
        except Exception:
            differences = ()
            outcome = QuantShadowOutcome.LEGACY_FAILED
            legacy_hash = None
        evidence = self._evidence(
            policy=policy,
            correlation_id=correlation_id,
            selected_backend=QuantExecutionBackend.WEALTH_QUANT,
            outcome=outcome,
            input_hash=input_hash,
            legacy_output_hash=legacy_hash,
            candidate_output_hash=_content_hash(candidate_normalized),
            differences=differences,
            occurred_at=occurred_at,
            package_version=package_version,
            public_api_version=public_api_version,
            error_code="legacy_failed" if outcome is QuantShadowOutcome.LEGACY_FAILED else None,
        )
        return QuantShadowExecution(candidate_result, evidence)

    def _evidence(
        self,
        *,
        policy: QuantCapabilityPolicy,
        correlation_id: str,
        selected_backend: QuantExecutionBackend,
        outcome: QuantShadowOutcome,
        input_hash: str,
        legacy_output_hash: str | None,
        candidate_output_hash: str | None,
        differences: tuple[QuantShadowDifference, ...],
        occurred_at: datetime,
        package_version: str | None,
        public_api_version: str | None,
        error_code: str | None = None,
    ) -> QuantShadowEvidence:
        evidence = QuantShadowEvidence(
            correlation_id=correlation_id,
            capability=policy.capability,
            mode=policy.mode,
            selected_backend=selected_backend,
            outcome=outcome,
            input_hash=input_hash,
            legacy_output_hash=legacy_output_hash,
            candidate_output_hash=candidate_output_hash,
            differences=differences,
            occurred_at=occurred_at,
            policy_version=policy.policy_version,
            package_version=package_version,
            public_api_version=public_api_version,
            error_code=error_code,
        )
        self._record(evidence)
        return evidence

    def _record(self, evidence: QuantShadowEvidence) -> None:
        if self._sink is not None:
            self._sink.record(evidence)

    @staticmethod
    def _require_cutover(
        policy: QuantCapabilityPolicy,
        compatibility: QuantCompatibilityView | None,
    ) -> None:
        blockers: list[str] = []
        if not policy.cutover_authorized:
            blockers.append("cutover_not_authorized")
        if policy.production_inventory_status not in {
            QuantProductionInventoryStatus.COMPLETE,
            QuantProductionInventoryStatus.NOT_APPLICABLE_GREENFIELD,
        }:
            blockers.append("production_inventory_incomplete")
        if not policy.approval_reference:
            blockers.append("approval_reference_missing")
        if not _is_sha256(policy.evidence_report_hash):
            blockers.append("evidence_report_hash_missing")
        if compatibility is None or not compatibility.compatible:
            blockers.append("wealth_quant_incompatible")
        elif policy.required_public_capability not in compatibility.capabilities:
            blockers.append("public_capability_missing")
        if compatibility is not None:
            blockers.extend(
                f"optional_dependency_missing:{name}"
                for name in policy.required_optional_dependencies
                if not compatibility.optional_dependencies.get(name, False)
            )
        if blockers:
            raise QuantCutoverBlockedError("能力切换被门禁阻断：" + ",".join(blockers))


def compare_quant_outputs(
    legacy: object,
    candidate: object,
    policy: QuantComparisonPolicy,
) -> tuple[QuantShadowDifference, ...]:
    differences: list[QuantShadowDifference] = []
    _compare(legacy, candidate, path="$", policy=policy, differences=differences)
    return tuple(differences[: policy.maximum_differences])


def assess_quant_cutover(
    policy: QuantCapabilityPolicy,
    evidence: Sequence[QuantShadowEvidence],
    compatibility: QuantCompatibilityView,
) -> QuantCutoverAssessment:
    candidate_samples = tuple(
        item
        for item in evidence
        if item.capability == policy.capability
        and item.mode in {QuantCapabilityMode.SHADOW, QuantCapabilityMode.WEALTH_QUANT}
        and item.outcome
        in {
            QuantShadowOutcome.MATCHED,
            QuantShadowOutcome.MISMATCHED,
            QuantShadowOutcome.CANDIDATE_FAILED,
        }
    )
    unique_samples = {
        item.evidence_hash: item for item in candidate_samples if item.evidence_hash is not None
    }
    samples = tuple(
        sorted(
            unique_samples.values(),
            key=lambda value: (
                value.occurred_at,
                value.correlation_id,
                cast(str, value.evidence_hash),
            ),
        )
    )
    matched = sum(item.outcome is QuantShadowOutcome.MATCHED for item in samples)
    mismatched = sum(item.outcome is QuantShadowOutcome.MISMATCHED for item in samples)
    failures = sum(item.outcome is QuantShadowOutcome.CANDIDATE_FAILED for item in samples)
    consecutive = 0
    for item in reversed(samples):
        if item.outcome is not QuantShadowOutcome.MATCHED:
            break
        consecutive += 1
    mismatch_rate = (mismatched + failures) / len(samples) if samples else 1.0
    blockers: list[str] = []
    if len(samples) < policy.minimum_shadow_samples:
        blockers.append("insufficient_shadow_samples")
    if consecutive < policy.minimum_consecutive_matches:
        blockers.append("insufficient_consecutive_matches")
    if mismatch_rate > policy.maximum_mismatch_rate:
        blockers.append("mismatch_rate_exceeded")
    if policy.production_inventory_status not in {
        QuantProductionInventoryStatus.COMPLETE,
        QuantProductionInventoryStatus.NOT_APPLICABLE_GREENFIELD,
    }:
        blockers.append("production_inventory_incomplete")
    if not compatibility.compatible:
        blockers.append("wealth_quant_incompatible")
    if policy.required_public_capability not in compatibility.capabilities:
        blockers.append("public_capability_missing")
    blockers.extend(
        f"optional_dependency_missing:{name}"
        for name in policy.required_optional_dependencies
        if not compatibility.optional_dependencies.get(name, False)
    )
    report_payload = {
        "schema_version": "wealth-os.quant-cutover-assessment/v1",
        "capability": policy.capability.value,
        "policy": {
            "policy_version": policy.policy_version,
            "absolute_tolerance": policy.comparison.absolute_tolerance,
            "relative_tolerance": policy.comparison.relative_tolerance,
            "ignored_paths": policy.comparison.ignored_paths,
            "maximum_differences": policy.comparison.maximum_differences,
            "minimum_shadow_samples": policy.minimum_shadow_samples,
            "minimum_consecutive_matches": policy.minimum_consecutive_matches,
            "maximum_mismatch_rate": policy.maximum_mismatch_rate,
            "production_inventory_status": policy.production_inventory_status.value,
            "required_public_capability": policy.required_public_capability,
            "required_optional_dependencies": policy.required_optional_dependencies,
        },
        "compatibility": {
            "package_version": compatibility.package_version,
            "public_api_version": compatibility.public_api_version,
            "compatible": compatibility.compatible,
            "required_capability_available": (
                policy.required_public_capability in compatibility.capabilities
            ),
            "required_optional_dependencies": {
                name: compatibility.optional_dependencies.get(name, False)
                for name in policy.required_optional_dependencies
            },
        },
        "evidence_hashes": tuple(item.evidence_hash for item in samples),
        "matched_samples": matched,
        "mismatched_samples": mismatched,
        "candidate_failures": failures,
        "consecutive_matches": consecutive,
        "blockers": tuple(sorted(set(blockers))),
    }
    unique_blockers = tuple(sorted(set(blockers)))
    return QuantCutoverAssessment(
        capability=policy.capability,
        ready=not unique_blockers,
        blockers=unique_blockers,
        compared_samples=len(samples),
        matched_samples=matched,
        mismatched_samples=mismatched,
        candidate_failures=failures,
        consecutive_matches=consecutive,
        evidence_report_hash=_content_hash(report_payload),
    )


def _compare(
    legacy: object,
    candidate: object,
    *,
    path: str,
    policy: QuantComparisonPolicy,
    differences: list[QuantShadowDifference],
) -> None:
    if len(differences) >= policy.maximum_differences or _ignored(path, policy.ignored_paths):
        return
    if _numeric(legacy) and _numeric(candidate):
        left_number = float(cast(int | float | Decimal, legacy))
        right_number = float(cast(int | float | Decimal, candidate))
        absolute = abs(left_number - right_number)
        relative = absolute / max(abs(left_number), abs(right_number), 1e-30)
        if absolute > policy.absolute_tolerance and relative > policy.relative_tolerance:
            differences.append(
                QuantShadowDifference(path, QuantDifferenceKind.NUMERIC, absolute, relative)
            )
        return
    legacy_mapping = _object_mapping(legacy)
    candidate_mapping = _object_mapping(candidate)
    if legacy_mapping is not None or candidate_mapping is not None:
        if legacy_mapping is None or candidate_mapping is None:
            differences.append(QuantShadowDifference(path, QuantDifferenceKind.TYPE))
            return
        keys = tuple(sorted(set(legacy_mapping) | set(candidate_mapping)))
        for key in keys:
            child = f"{path}.{key}"
            if key not in legacy_mapping or key not in candidate_mapping:
                if not _ignored(child, policy.ignored_paths):
                    differences.append(QuantShadowDifference(child, QuantDifferenceKind.MISSING))
                continue
            _compare(
                legacy_mapping[key],
                candidate_mapping[key],
                path=child,
                policy=policy,
                differences=differences,
            )
        return
    if _sequence(legacy) or _sequence(candidate):
        if not _sequence(legacy) or not _sequence(candidate):
            differences.append(QuantShadowDifference(path, QuantDifferenceKind.TYPE))
            return
        left_values = cast(Sequence[object], legacy)
        right_values = cast(Sequence[object], candidate)
        if len(left_values) != len(right_values):
            differences.append(QuantShadowDifference(f"{path}.length", QuantDifferenceKind.VALUE))
        for index, (left, right) in enumerate(zip(left_values, right_values, strict=False)):
            _compare(
                left,
                right,
                path=f"{path}[{index}]",
                policy=policy,
                differences=differences,
            )
        return
    if _scalar(legacy) != _scalar(candidate):
        differences.append(QuantShadowDifference(path, QuantDifferenceKind.VALUE))


def _object_mapping(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items()}
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    return None


def _canonical(value: object) -> object:
    mapping = _object_mapping(value)
    if mapping is not None:
        return {key: _canonical(mapping[key]) for key in sorted(mapping)}
    if isinstance(value, Enum):
        return _canonical(value.value)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("shadow hash 不接受无时区 datetime。")
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("shadow hash 不接受 NaN 或 Infinity。")
        return value
    if _sequence(value):
        return [_canonical(item) for item in cast(Sequence[object], value)]
    if value is None or isinstance(value, (bool, int, str)):
        return value
    raise TypeError(f"shadow hash 不支持类型：{type(value).__name__}。")


def _content_hash(value: object) -> str:
    payload = json.dumps(
        _canonical(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


def _numeric(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float, Decimal))


def _sequence(value: object) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


def _scalar(value: object) -> object:
    return value.value if isinstance(value, Enum) else value


def _ignored(path: str, ignored_paths: Sequence[str]) -> bool:
    normalized = path.removeprefix("$.")
    return any(
        normalized == ignored or normalized.startswith(f"{ignored}.") for ignored in ignored_paths
    )


def _is_sha256(value: str | None) -> bool:
    if value is None or not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    return len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)
