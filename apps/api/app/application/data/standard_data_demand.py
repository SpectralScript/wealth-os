"""把一次 L2 调用规划为可复用与待物化的固定自然分区。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.application.data.fixed_partition_planning import plan_fixed_partition_scopes
from app.domain.data import (
    DataScope,
    StandardDataCoverageEvidence,
    StandardDataCoverageExpectation,
    stable_hash,
)


@dataclass(frozen=True, slots=True)
class StandardDataDemandPlan:
    requested_scope: DataScope
    required_scopes: tuple[DataScope, ...]
    reusable_evidence: tuple[StandardDataCoverageEvidence, ...]
    missing_scopes: tuple[DataScope, ...]

    @property
    def is_fully_covered(self) -> bool:
        return not self.missing_scopes


class StandardDataDemandPlanner:
    """按实体与固定分区精确查缺；complete_empty 同样代表完整分区。"""

    def plan(
        self,
        requested_scope: DataScope,
        *,
        granularity: str,
        candidates: tuple[StandardDataCoverageEvidence, ...],
        expectations: tuple[StandardDataCoverageExpectation, ...],
        at: datetime,
    ) -> StandardDataDemandPlan:
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("L2 查缺时点必须带明确时区。")
        required = plan_fixed_partition_scopes(requested_scope, granularity)
        expected_by_scope = {item.scope_hash: item for item in expectations}
        required_hashes = {stable_hash(scope) for scope in required}
        if len(expected_by_scope) != len(expectations) or set(expected_by_scope) != required_hashes:
            raise ValueError("L2 分区期望必须与固定原子分区完全一致且不能重复。")
        reusable_by_scope = {
            evidence.scope_hash: evidence
            for evidence in sorted(candidates, key=lambda value: value.recorded_at)
            if evidence.scope_hash in expected_by_scope
            and evidence.is_reusable(
                at=at,
                input_snapshot_refs=expected_by_scope[evidence.scope_hash].input_snapshot_refs,
                materialization_fingerprint=expected_by_scope[
                    evidence.scope_hash
                ].materialization_fingerprint,
            )
        }
        reusable = tuple(
            reusable_by_scope[stable_hash(scope)]
            for scope in required
            if stable_hash(scope) in reusable_by_scope
        )
        missing = tuple(scope for scope in required if stable_hash(scope) not in reusable_by_scope)
        return StandardDataDemandPlan(
            requested_scope=requested_scope,
            required_scopes=required,
            reusable_evidence=reusable,
            missing_scopes=missing,
        )


__all__ = ("StandardDataDemandPlan", "StandardDataDemandPlanner")
