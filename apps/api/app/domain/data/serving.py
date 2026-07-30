"""数据资产健康与带上下文适用性领域结果。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.scope import DataScope, Purpose, ReleaseChannel

_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_HEALTH_FACETS = frozenset(
    {
        "contract",
        "source",
        "freshness",
        "coverage",
        "quality",
        "release",
        "pipeline",
    }
)


class AssetHealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class FitnessDecision(StrEnum):
    ALLOWED = "allowed"
    REVIEW = "review"
    BLOCKED = "blocked"


class FitnessFindingSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (AttributeError, ValueError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")


def _validate_code(value: str, *, field_name: str, max_length: int = 96) -> None:
    if (
        not isinstance(value, str)
        or len(value) > max_length
        or _CODE_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 {max_length} 的小写 snake_case。")


@dataclass(frozen=True, slots=True)
class AssetHealthFacet:
    code: str
    status: AssetHealthStatus
    summary: str
    evidence: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.code not in _HEALTH_FACETS:
            raise ValueError("AssetHealthFacet.code 必须属于七个标准 facet。")
        if not isinstance(self.status, AssetHealthStatus):
            raise TypeError("AssetHealthFacet.status 必须是 AssetHealthStatus。")
        if (
            not isinstance(self.summary, str)
            or not self.summary
            or self.summary != self.summary.strip()
            or len(self.summary) > 500
        ):
            raise ValueError("AssetHealthFacet.summary 必须非空且不超过 500 字符。")
        object.__setattr__(
            self,
            "evidence",
            freeze_non_secret_json(
                self.evidence,
                field=f"asset_health.{self.code}.evidence",
            ),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "code": self.code,
                "status": self.status,
                "summary": self.summary,
                "evidence": self.evidence,
            }
        )


@dataclass(frozen=True, slots=True)
class AssetHealth:
    data_asset_id: str
    status: AssetHealthStatus
    facets: tuple[AssetHealthFacet, ...]
    release_channel: ReleaseChannel
    required_scope: DataScope
    evaluated_at: datetime

    def __post_init__(self) -> None:
        _validate_uuid(self.data_asset_id, field_name="asset_health.data_asset_id")
        if not isinstance(self.status, AssetHealthStatus):
            raise TypeError("asset_health.status 必须是 AssetHealthStatus。")
        facets = tuple(self.facets)
        if len(facets) != len(_HEALTH_FACETS) or {facet.code for facet in facets} != _HEALTH_FACETS:
            raise ValueError("AssetHealth 必须且只能包含七个标准 facet。")
        if any(not isinstance(facet, AssetHealthFacet) for facet in facets):
            raise TypeError("asset_health.facets 只能包含 AssetHealthFacet。")
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("asset_health.release_channel 必须是 ReleaseChannel。")
        if not isinstance(self.required_scope, DataScope):
            raise TypeError("asset_health.required_scope 必须是 DataScope。")
        _validate_aware(self.evaluated_at, field_name="asset_health.evaluated_at")
        object.__setattr__(self, "facets", tuple(sorted(facets, key=lambda item: item.code)))


@dataclass(frozen=True, slots=True)
class FitnessFinding:
    code: str
    severity: FitnessFindingSeverity
    message: str
    evidence: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validate_code(self.code, field_name="fitness_finding.code")
        if not isinstance(self.severity, FitnessFindingSeverity):
            raise TypeError("fitness_finding.severity 必须是 FitnessFindingSeverity。")
        if (
            not isinstance(self.message, str)
            or not self.message
            or self.message != self.message.strip()
            or len(self.message) > 1000
        ):
            raise ValueError("fitness_finding.message 必须非空且不超过 1000 字符。")
        object.__setattr__(
            self,
            "evidence",
            freeze_non_secret_json(
                self.evidence,
                field="fitness_finding.evidence",
            ),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "code": self.code,
                "severity": self.severity,
                "message": self.message,
                "evidence": self.evidence,
            }
        )


@dataclass(frozen=True, slots=True)
class FitnessEvaluation:
    data_asset_id: str
    purpose: Purpose
    required_scope: DataScope
    decision_time: datetime
    requested_semantics: Mapping[str, object]
    decision: FitnessDecision
    findings: tuple[FitnessFinding, ...]
    snapshot_id: str
    release_id: str | None
    release_channel: ReleaseChannel
    release_generation: int | None
    manifest_hash: ContentHash
    degraded: bool
    evaluated_at: datetime
    evaluation_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        for field_name in ("data_asset_id", "snapshot_id"):
            _validate_uuid(
                getattr(self, field_name),
                field_name=f"fitness_evaluation.{field_name}",
            )
        if self.release_id is not None:
            _validate_uuid(
                self.release_id,
                field_name="fitness_evaluation.release_id",
            )
        if not isinstance(self.purpose, Purpose):
            raise TypeError("fitness_evaluation.purpose 必须是 Purpose。")
        if not isinstance(self.required_scope, DataScope):
            raise TypeError("fitness_evaluation.required_scope 必须是 DataScope。")
        for field_name in ("decision_time", "evaluated_at"):
            _validate_aware(
                getattr(self, field_name),
                field_name=f"fitness_evaluation.{field_name}",
            )
        if self.evaluated_at < self.decision_time:
            raise ValueError("FitnessEvaluation.evaluated_at 不能早于 decision_time。")
        semantics = freeze_non_secret_json(
            self.requested_semantics,
            field="fitness_evaluation.requested_semantics",
        )
        if not semantics:
            raise ValueError("FitnessEvaluation 必须冻结非空 requested_semantics。")
        object.__setattr__(self, "requested_semantics", semantics)
        if not isinstance(self.decision, FitnessDecision):
            raise TypeError("fitness_evaluation.decision 必须是 FitnessDecision。")
        findings = tuple(self.findings)
        if any(not isinstance(item, FitnessFinding) for item in findings):
            raise TypeError("fitness_evaluation.findings 只能包含 FitnessFinding。")
        if self.decision is not FitnessDecision.ALLOWED and not findings:
            raise ValueError("review/blocked FitnessEvaluation 必须说明 findings。")
        object.__setattr__(
            self,
            "findings",
            tuple(sorted(findings, key=lambda item: (item.severity.value, item.code))),
        )
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("fitness_evaluation.release_channel 必须是 ReleaseChannel。")
        if (self.release_id is None) != (self.release_generation is None):
            raise ValueError("候选评估的 release_id/release_generation 必须同时为空。")
        if self.release_generation is not None and (
            isinstance(self.release_generation, bool)
            or not isinstance(self.release_generation, int)
            or self.release_generation < 1
        ):
            raise ValueError("fitness_evaluation.release_generation 必须为空或正整数。")
        if not isinstance(self.manifest_hash, ContentHash):
            raise TypeError("fitness_evaluation.manifest_hash 必须是 ContentHash。")
        if not isinstance(self.degraded, bool):
            raise TypeError("fitness_evaluation.degraded 必须是 bool。")
        expected_hash = stable_hash(self.evaluation_payload())
        if self.evaluation_hash is not None and self.evaluation_hash != expected_hash:
            raise ValueError("evaluation_hash 与 FitnessEvaluation canonical payload 不一致。")
        object.__setattr__(self, "evaluation_hash", expected_hash)

    def evaluation_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_asset_id": self.data_asset_id,
                "purpose": self.purpose,
                "required_scope": self.required_scope,
                "decision_time": self.decision_time,
                "requested_semantics": self.requested_semantics,
                "decision": self.decision,
                "findings": self.findings,
                "snapshot_id": self.snapshot_id,
                "release_id": self.release_id,
                "release_channel": self.release_channel,
                "release_generation": self.release_generation,
                "manifest_hash": self.manifest_hash,
                "degraded": self.degraded,
                "evaluated_at": self.evaluated_at,
            }
        )
