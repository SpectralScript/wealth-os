"""DM-49 有界 Dashboard/Research Overview 与跨域影响反查。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.application.data_consumers.foundation import ConsumerArtifact
from app.domain.data import ContentHash


class ConsumerArtifactReadPort(Protocol):
    def list_recent(self, *, limit: int) -> Sequence[ConsumerArtifact]: ...


@dataclass(frozen=True, slots=True)
class ConsumerProjectionItem:
    artifact_id: str
    kind: str
    owner_id: str
    decision_time: datetime
    artifact_hash: ContentHash
    snapshot_ids: tuple[str, ...]
    release_ids: tuple[str, ...]
    receipt_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConsumerDashboardProjection:
    items: tuple[ConsumerProjectionItem, ...]
    research_items: tuple[ConsumerProjectionItem, ...]
    counts_by_kind: Mapping[str, int]
    truncated: bool


@dataclass(frozen=True, slots=True)
class ConsumerImpact:
    reference_kind: str
    reference_id: str
    consumers: tuple[ConsumerProjectionItem, ...]
    truncated: bool


class ConsumerImpactProjector:
    def __init__(self, *, artifacts: ConsumerArtifactReadPort) -> None:
        self._artifacts = artifacts

    def dashboard(self, *, limit: int = 50) -> ConsumerDashboardProjection:
        limit = self._limit(limit)
        loaded = tuple(self._artifacts.list_recent(limit=limit + 1))
        truncated = len(loaded) > limit
        items = tuple(self._item(artifact) for artifact in loaded[:limit])
        counts: dict[str, int] = {}
        for item in items:
            counts[item.kind] = counts.get(item.kind, 0) + 1
        research = tuple(
            item
            for item in items
            if item.kind
            in {
                "research_run_data_manifest",
                "parameter_scan_data_manifest",
                "qlib_data_manifest",
            }
        )
        return ConsumerDashboardProjection(
            items=items,
            research_items=research,
            counts_by_kind=counts,
            truncated=truncated,
        )

    def impacted_by_snapshot(
        self,
        snapshot_id: str,
        *,
        limit: int = 50,
    ) -> ConsumerImpact:
        return self._impact(
            kind="snapshot",
            reference_id=snapshot_id,
            evidence_field="snapshot_id",
            limit=limit,
        )

    def impacted_by_source(
        self,
        source_id: str,
        *,
        limit: int = 50,
    ) -> ConsumerImpact:
        return self._impact(
            kind="source",
            reference_id=source_id,
            evidence_field="source_ids",
            limit=limit,
        )

    def impacted_by_check(
        self,
        check_result_id: str,
        *,
        limit: int = 50,
    ) -> ConsumerImpact:
        return self._impact(
            kind="check_result",
            reference_id=check_result_id,
            evidence_field="check_result_ids",
            limit=limit,
        )

    def _impact(
        self,
        *,
        kind: str,
        reference_id: str,
        evidence_field: str,
        limit: int,
    ) -> ConsumerImpact:
        limit = self._limit(limit)
        candidates = self._artifacts.list_recent(limit=101)
        matches: list[ConsumerProjectionItem] = []
        for artifact in candidates:
            if any(
                self._matches(evidence, evidence_field, reference_id)
                for evidence in artifact.inputs.values()
            ):
                matches.append(self._item(artifact))
        return ConsumerImpact(
            reference_kind=kind,
            reference_id=reference_id,
            consumers=tuple(matches[:limit]),
            truncated=len(matches) > limit or len(candidates) > 100,
        )

    @staticmethod
    def _matches(
        evidence: object,
        field: str,
        reference_id: str,
    ) -> bool:
        if not isinstance(evidence, Mapping):
            return False
        value = evidence.get(field)
        if isinstance(value, str):
            return value == reference_id
        return isinstance(value, (tuple, list)) and reference_id in value

    @staticmethod
    def _item(artifact: ConsumerArtifact) -> ConsumerProjectionItem:
        assert artifact.artifact_hash is not None
        evidences = tuple(artifact.inputs.values())
        return ConsumerProjectionItem(
            artifact_id=artifact.id,
            kind=artifact.kind,
            owner_id=artifact.owner_id,
            decision_time=artifact.decision_time,
            artifact_hash=artifact.artifact_hash,
            snapshot_ids=tuple(
                sorted(
                    {
                        str(evidence["snapshot_id"])
                        for evidence in evidences
                        if "snapshot_id" in evidence
                    }
                )
            ),
            release_ids=tuple(
                sorted(
                    {
                        str(evidence["release_id"])
                        for evidence in evidences
                        if "release_id" in evidence
                    }
                )
            ),
            receipt_ids=tuple(
                sorted(
                    {
                        str(evidence["receipt_id"])
                        for evidence in evidences
                        if "receipt_id" in evidence
                    }
                )
            ),
        )

    @staticmethod
    def _limit(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100:
            raise ValueError("projection limit 必须在 1..100。")
        return value
