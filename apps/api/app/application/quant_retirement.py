"""WealthQuant 迁移后的旧实现与数据退役门禁。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

RetirementTargetKind = Literal["code", "database", "object_storage", "migration_history"]
RetirementDisposition = Literal["retired", "keep", "delete_after_cutover"]
RetirementStatus = Literal["already_retired", "retained", "blocked", "ready"]


@dataclass(frozen=True, slots=True)
class QuantRetirementTarget:
    target_id: str
    kind: RetirementTargetKind
    disposition: RetirementDisposition
    locations: tuple[str, ...]
    capabilities: tuple[str, ...] = ()
    requires_production_inventory: bool = False
    requires_backup: bool = False
    requires_retention_approval: bool = False
    preserve_migration_history: bool = False

    def __post_init__(self) -> None:
        if not self.target_id.startswith("WQM-CLEAN-"):
            raise ValueError("退役目标 ID 必须以 WQM-CLEAN- 开头。")
        if not self.locations or any(not value.strip() for value in self.locations):
            raise ValueError("退役目标必须登记至少一个非空位置。")
        if self.kind == "migration_history" and not self.preserve_migration_history:
            raise ValueError("migration_history 必须永久标记 preserve_migration_history。")


@dataclass(frozen=True, slots=True)
class QuantRetirementEvidence:
    m6_1_status: str
    production_report_hash: str | None
    greenfield_decision_hash: str | None
    capability_modes: Mapping[str, str]
    shadow_assessment_hashes: Mapping[str, str]
    soak_completed: bool
    rollback_verified: bool
    backup_verified: bool
    retention_approved: bool
    deletion_authorized: bool
    writers_stopped: bool
    live_reader_count: int
    live_writer_count: int
    existing_locations: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.live_reader_count < 0 or self.live_writer_count < 0:
            raise ValueError("reader/writer 数量不能小于 0。")
        object.__setattr__(self, "capability_modes", MappingProxyType(dict(self.capability_modes)))
        object.__setattr__(
            self,
            "shadow_assessment_hashes",
            MappingProxyType(dict(self.shadow_assessment_hashes)),
        )
        object.__setattr__(self, "existing_locations", tuple(sorted(set(self.existing_locations))))


@dataclass(frozen=True, slots=True)
class QuantRetirementAssessment:
    target_id: str
    status: RetirementStatus
    cleanup_allowed: bool
    blockers: tuple[str, ...]
    assessment_hash: str


def assess_quant_retirement(
    target: QuantRetirementTarget,
    evidence: QuantRetirementEvidence,
) -> QuantRetirementAssessment:
    """评估单一目标；本函数只产生证据，不执行删除。"""

    blockers: list[str] = []
    existing = set(evidence.existing_locations)
    target_locations = set(target.locations)

    if target.disposition == "retired":
        if existing & target_locations:
            blockers.append("retired_location_still_exists")
        if evidence.live_reader_count or evidence.live_writer_count:
            blockers.append("retired_target_still_referenced")
        status: RetirementStatus = "already_retired" if not blockers else "blocked"
        allowed = False
    elif target.disposition == "keep" or target.preserve_migration_history:
        blockers.append("permanent_keep")
        status = "retained"
        allowed = False
    else:
        missing = target_locations - existing
        if missing:
            blockers.append("source_missing_before_authorized_cleanup")
        for capability in target.capabilities:
            if evidence.capability_modes.get(capability) != "wealth_quant":
                blockers.append(f"capability_not_cut_over:{capability}")
            if not _is_sha256(evidence.shadow_assessment_hashes.get(capability)):
                blockers.append(f"shadow_assessment_missing:{capability}")
        if target.requires_production_inventory:
            production_complete = evidence.m6_1_status == "COMPLETE" and _is_sha256(
                evidence.production_report_hash
            )
            greenfield_not_applicable = (
                evidence.m6_1_status == "NOT_APPLICABLE_GREENFIELD"
                and _is_sha256(evidence.greenfield_decision_hash)
            )
            if not production_complete and not greenfield_not_applicable:
                blockers.append("production_inventory_incomplete")
        if not evidence.soak_completed:
            blockers.append("cutover_soak_incomplete")
        if not evidence.rollback_verified:
            blockers.append("rollback_not_verified")
        if target.requires_backup and not evidence.backup_verified:
            blockers.append("backup_not_verified")
        if target.requires_retention_approval and not evidence.retention_approved:
            blockers.append("retention_not_approved")
        if not evidence.deletion_authorized:
            blockers.append("deletion_not_authorized")
        if not evidence.writers_stopped or evidence.live_writer_count:
            blockers.append("writer_still_active")
        if evidence.live_reader_count:
            blockers.append("reader_still_active")
        blockers = sorted(set(blockers))
        allowed = not blockers
        status = "ready" if allowed else "blocked"

    payload = {
        "schema_version": "wealth-os.quant-retirement-assessment/v1",
        "target_id": target.target_id,
        "kind": target.kind,
        "disposition": target.disposition,
        "locations": target.locations,
        "capabilities": target.capabilities,
        "m6_1_status": evidence.m6_1_status,
        "production_report_hash": evidence.production_report_hash,
        "greenfield_decision_hash": evidence.greenfield_decision_hash,
        "capability_modes": dict(evidence.capability_modes),
        "shadow_assessment_hashes": dict(evidence.shadow_assessment_hashes),
        "soak_completed": evidence.soak_completed,
        "rollback_verified": evidence.rollback_verified,
        "backup_verified": evidence.backup_verified,
        "retention_approved": evidence.retention_approved,
        "deletion_authorized": evidence.deletion_authorized,
        "writers_stopped": evidence.writers_stopped,
        "live_reader_count": evidence.live_reader_count,
        "live_writer_count": evidence.live_writer_count,
        "existing_locations": evidence.existing_locations,
        "status": status,
        "cleanup_allowed": allowed,
        "blockers": tuple(blockers),
    }
    return QuantRetirementAssessment(
        target_id=target.target_id,
        status=status,
        cleanup_allowed=allowed,
        blockers=tuple(blockers),
        assessment_hash=_content_hash(payload),
    )


def _content_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def _is_sha256(value: str | None) -> bool:
    if value is None or not value.startswith("sha256:"):
        return False
    digest = value.removeprefix("sha256:")
    return len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)
