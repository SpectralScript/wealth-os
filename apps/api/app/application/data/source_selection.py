"""来源候选执行结果的确定性选择、降级与交叉校验决策。"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.source_selection import (
    SourceSelectionPolicy,
    SourceSelectionPolicyEntry,
    SourceSelectionRole,
)

_ERROR_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


class SourceSelectionError(RuntimeError):
    """来源选择执行决策的稳定错误基类。"""


class SourceSelectionOutcomeError(SourceSelectionError):
    """候选执行结果缺失、重复或与冻结政策不一致。"""


class SourceSelectionUnavailableError(SourceSelectionError):
    """没有可用于物化目标分区的 primary/fallback 候选。"""


class SourceCrossCheckBlockedError(SourceSelectionError):
    """交叉校验发现 canonical 事实不一致，必须阻断发布。"""

    def __init__(self, comparison: CrossCheckComparison) -> None:
        super().__init__("cross-check 与选中来源的 canonical 事实不一致，已阻断发布。")
        self.comparison = comparison


class SourceCandidateStatus(StrEnum):
    """一个政策候选在当前选择单元中的执行终态。"""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class SourceCandidateOutcome:
    """与政策 priority 一一对应、可审计且不含密钥的候选执行证据。"""

    policy_entry_priority: int
    role: SourceSelectionRole
    materialization_definition_id: str
    source_id: str
    source_stream_id: str | None
    status: SourceCandidateStatus
    canonical_output_hash: ContentHash | None = None
    canonical_schema_hash: ContentHash | None = None
    row_count: int | None = None
    failure_code: str | None = None
    failure_evidence: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (
            isinstance(self.policy_entry_priority, bool)
            or not isinstance(self.policy_entry_priority, int)
            or self.policy_entry_priority < 1
        ):
            raise ValueError("policy_entry_priority 必须是正整数。")
        if not isinstance(self.role, SourceSelectionRole):
            raise TypeError("candidate_outcome.role 必须是 SourceSelectionRole。")
        if not isinstance(self.status, SourceCandidateStatus):
            raise TypeError("candidate_outcome.status 必须是 SourceCandidateStatus。")
        evidence = freeze_non_secret_json(
            self.failure_evidence,
            field="candidate_outcome.failure_evidence",
        )
        object.__setattr__(self, "failure_evidence", evidence)

        if self.status is SourceCandidateStatus.SUCCEEDED:
            if (
                not isinstance(self.canonical_output_hash, ContentHash)
                or not isinstance(self.canonical_schema_hash, ContentHash)
                or isinstance(self.row_count, bool)
                or not isinstance(self.row_count, int)
                or self.row_count < 0
            ):
                raise ValueError(
                    "succeeded 候选必须保存 output/schema hash 与非负 row_count。"
                )
            if self.failure_code is not None or evidence:
                raise ValueError("succeeded 候选不能保存失败证据。")
            return

        if (
            self.canonical_output_hash is not None
            or self.canonical_schema_hash is not None
            or self.row_count is not None
        ):
            raise ValueError("未成功候选不能声明 canonical 输出证据。")
        if (
            not isinstance(self.failure_code, str)
            or _ERROR_CODE_PATTERN.fullmatch(self.failure_code) is None
        ):
            raise ValueError("failed/skipped 候选必须保存 snake_case failure_code。")
        if not evidence:
            raise ValueError("failed/skipped 候选必须保存非空 failure_evidence。")

    def evidence(self) -> Mapping[str, object]:
        """返回适合写入 Run/Snapshot manifest 的非敏感候选证据。"""

        return MappingProxyType(
            {
                "policy_entry_priority": self.policy_entry_priority,
                "role": self.role,
                "materialization_definition_id": self.materialization_definition_id,
                "source_id": self.source_id,
                "source_stream_id": self.source_stream_id,
                "status": self.status,
                "canonical_output_hash": self.canonical_output_hash,
                "canonical_schema_hash": self.canonical_schema_hash,
                "row_count": self.row_count,
                "failure_code": self.failure_code,
                "failure_evidence": self.failure_evidence,
            }
        )


@dataclass(frozen=True, slots=True)
class CrossCheckComparison:
    """cross-check 与最终选中候选的 exact canonical 比较结论。"""

    candidate_priority: int
    candidate_source_id: str
    status: SourceCandidateStatus
    matched: bool | None
    differences: tuple[str, ...]
    evidence: Mapping[str, object]

    def __post_init__(self) -> None:
        differences = tuple(self.differences)
        if len(differences) != len(set(differences)):
            raise ValueError("cross-check differences 不能重复。")
        object.__setattr__(self, "differences", differences)
        object.__setattr__(
            self,
            "evidence",
            freeze_non_secret_json(
                self.evidence,
                field="cross_check_comparison.evidence",
            ),
        )
        if self.status is SourceCandidateStatus.SUCCEEDED:
            if self.matched is None or self.matched is (bool(differences)):
                raise ValueError("成功 cross-check 的 matched 与 differences 不一致。")
        elif self.matched is not None or differences:
            raise ValueError("未成功 cross-check 只能记录不可比较状态。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "candidate_priority": self.candidate_priority,
                "candidate_source_id": self.candidate_source_id,
                "status": self.status,
                "matched": self.matched,
                "differences": self.differences,
                "evidence": self.evidence,
            }
        )


@dataclass(frozen=True, slots=True)
class SourceSelectionDecision:
    """一个 selection granularity 单元的不可变选择结论。"""

    policy_id: str
    policy_definition_hash: ContentHash
    selected: SourceCandidateOutcome
    degraded: bool
    degradation_reasons: tuple[str, ...]
    fallback_details: Mapping[str, object]
    cross_checks: tuple[CrossCheckComparison, ...]
    decision_hash: ContentHash | None = None

    def __post_init__(self) -> None:
        reasons = tuple(self.degradation_reasons)
        if len(reasons) != len(set(reasons)):
            raise ValueError("degradation_reasons 不能重复。")
        fallback = freeze_non_secret_json(
            self.fallback_details,
            field="source_selection_decision.fallback_details",
        )
        checks = tuple(self.cross_checks)
        if self.degraded != bool(reasons) or self.degraded != bool(fallback):
            raise ValueError("degraded、degradation_reasons 与 fallback_details 必须一致。")
        if self.selected.status is not SourceCandidateStatus.SUCCEEDED:
            raise ValueError("selected 候选必须成功。")
        if any(not isinstance(item, CrossCheckComparison) for item in checks):
            raise TypeError("cross_checks 只能包含 CrossCheckComparison。")
        object.__setattr__(self, "degradation_reasons", reasons)
        object.__setattr__(self, "fallback_details", fallback)
        object.__setattr__(self, "cross_checks", checks)
        expected = stable_hash(self.decision_payload())
        if self.decision_hash is not None and self.decision_hash != expected:
            raise ValueError("decision_hash 与 canonical 来源选择结论不一致。")
        object.__setattr__(self, "decision_hash", expected)

    def decision_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "policy_id": self.policy_id,
                "policy_definition_hash": self.policy_definition_hash,
                "selected": self.selected.evidence(),
                "degraded": self.degraded,
                "degradation_reasons": self.degradation_reasons,
                "fallback_details": self.fallback_details,
                "cross_checks": tuple(
                    item.to_canonical_value() for item in self.cross_checks
                ),
            }
        )


class SourceSelectionDecisionEngine:
    """根据冻结政策和完整候选终态生成唯一、确定性的选择结论。"""

    def evaluate(
        self,
        *,
        policy: SourceSelectionPolicy,
        outcomes: Iterable[SourceCandidateOutcome],
        eligible_priorities: Iterable[int] | None = None,
    ) -> SourceSelectionDecision:
        entries = tuple(entry for entry in policy.entries if entry.enabled)
        if eligible_priorities is not None:
            eligible = frozenset(eligible_priorities)
            entries = tuple(entry for entry in entries if entry.priority in eligible)
        if not entries:
            raise SourceSelectionOutcomeError("当前选择单元没有 eligible 政策候选。")
        if not any(entry.role is SourceSelectionRole.PRIMARY for entry in entries):
            raise SourceSelectionOutcomeError("eligible 政策候选缺少 primary。")

        values = tuple(outcomes)
        by_priority = {item.policy_entry_priority: item for item in values}
        if len(by_priority) != len(values):
            raise SourceSelectionOutcomeError("候选执行结果 priority 重复。")
        expected_priorities = {entry.priority for entry in entries}
        if set(by_priority) != expected_priorities:
            raise SourceSelectionOutcomeError(
                "候选执行结果必须与 eligible enabled 政策候选完整对应。"
            )
        for entry in entries:
            self._validate_outcome_identity(entry, by_priority[entry.priority])

        ordered = tuple(by_priority[entry.priority] for entry in entries)
        primary = next(
            item for item in ordered if item.role is SourceSelectionRole.PRIMARY
        )
        fallback_candidates = tuple(
            item for item in ordered if item.role is SourceSelectionRole.FALLBACK
        )
        selected: SourceCandidateOutcome | None = None
        fallback_used = False
        if primary.status is SourceCandidateStatus.SUCCEEDED:
            selected = primary
        else:
            if (
                policy.quality_thresholds.get(
                    "fallback_requires_primary_failure",
                    False,
                )
                is True
                and primary.status is not SourceCandidateStatus.FAILED
            ):
                raise SourceSelectionOutcomeError(
                    "政策要求 primary 保存 failed 终态后才可选择 fallback。"
                )
            selected = next(
                (
                    item
                    for item in fallback_candidates
                    if item.status is SourceCandidateStatus.SUCCEEDED
                ),
                None,
            )
            fallback_used = selected is not None
        if selected is None:
            raise SourceSelectionUnavailableError(
                "primary 失败且没有成功的 fallback 候选。"
            )

        comparisons = tuple(
            self._compare_cross_check(selected, item)
            for item in ordered
            if item.role is SourceSelectionRole.CROSS_CHECK
        )
        mismatch = next(
            (item for item in comparisons if item.matched is False),
            None,
        )
        if mismatch is not None:
            raise SourceCrossCheckBlockedError(mismatch)

        reasons: list[str] = []
        if fallback_used:
            reasons.append("primary_unavailable_fallback_selected")
        if any(item.status is not SourceCandidateStatus.SUCCEEDED for item in comparisons):
            reasons.append("cross_check_unavailable")
        degraded = bool(reasons)
        fallback_details: Mapping[str, object] = {}
        if degraded:
            fallback_details = MappingProxyType(
                {
                    "selection_policy_id": policy.id,
                    "selected_candidate": selected.evidence(),
                    "primary_candidate": primary.evidence(),
                    "cross_checks": tuple(
                        item.to_canonical_value() for item in comparisons
                    ),
                    "degradation_reasons": tuple(reasons),
                }
            )

        assert policy.definition_hash is not None
        return SourceSelectionDecision(
            policy_id=policy.id,
            policy_definition_hash=policy.definition_hash,
            selected=selected,
            degraded=degraded,
            degradation_reasons=tuple(reasons),
            fallback_details=fallback_details,
            cross_checks=comparisons,
        )

    @staticmethod
    def _validate_outcome_identity(
        entry: SourceSelectionPolicyEntry,
        outcome: SourceCandidateOutcome,
    ) -> None:
        if (
            outcome.role is not entry.role
            or outcome.materialization_definition_id
            != entry.materialization_definition_id
            or outcome.source_id != entry.source_id
            or outcome.source_stream_id != entry.source_stream_id
        ):
            raise SourceSelectionOutcomeError(
                f"priority={entry.priority} 的候选执行结果与冻结政策不一致。"
            )

    @staticmethod
    def _compare_cross_check(
        selected: SourceCandidateOutcome,
        candidate: SourceCandidateOutcome,
    ) -> CrossCheckComparison:
        if candidate.status is not SourceCandidateStatus.SUCCEEDED:
            return CrossCheckComparison(
                candidate_priority=candidate.policy_entry_priority,
                candidate_source_id=candidate.source_id,
                status=candidate.status,
                matched=None,
                differences=(),
                evidence={
                    "failure_code": candidate.failure_code,
                    "failure_evidence": candidate.failure_evidence,
                },
            )
        differences = tuple(
            name
            for name, left, right in (
                (
                    "canonical_output_hash",
                    selected.canonical_output_hash,
                    candidate.canonical_output_hash,
                ),
                (
                    "canonical_schema_hash",
                    selected.canonical_schema_hash,
                    candidate.canonical_schema_hash,
                ),
                ("row_count", selected.row_count, candidate.row_count),
            )
            if left != right
        )
        return CrossCheckComparison(
            candidate_priority=candidate.policy_entry_priority,
            candidate_source_id=candidate.source_id,
            status=candidate.status,
            matched=not differences,
            differences=differences,
            evidence={
                "selected_output_hash": selected.canonical_output_hash,
                "candidate_output_hash": candidate.canonical_output_hash,
                "selected_schema_hash": selected.canonical_schema_hash,
                "candidate_schema_hash": candidate.canonical_schema_hash,
                "selected_row_count": selected.row_count,
                "candidate_row_count": candidate.row_count,
            },
        )
