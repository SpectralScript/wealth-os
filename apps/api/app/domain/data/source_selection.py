"""按资产契约生效的版本化来源选择政策。"""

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
from app.domain.data.materializations import MaterializationDefinition
from app.domain.data.sources import Source, SourceStream
from app.domain.data.state_machines import (
    DefinitionLifecycle,
    DefinitionStatus,
    DefinitionValidationMode,
)

_DIMENSION_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


class SelectionGranularity(StrEnum):
    RUN = "run"
    MARKET = "market"
    PARTITION = "partition"
    INSTRUMENT = "instrument"


class SourceSelectionRole(StrEnum):
    PRIMARY = "primary"
    FALLBACK = "fallback"
    CROSS_CHECK = "cross_check"


class MixedSourceMode(StrEnum):
    SINGLE_SOURCE = "single_source"
    PER_PARTITION = "per_partition"


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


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


@dataclass(frozen=True, slots=True)
class SourceCoverageFilter:
    """维度采用 AND、同维度值采用 OR 的可判定覆盖过滤器。"""

    dimensions: Mapping[str, tuple[str, ...]]

    def __post_init__(self) -> None:
        if not isinstance(self.dimensions, Mapping):
            raise TypeError("coverage_filter.dimensions 必须是 object。")
        normalized: dict[str, tuple[str, ...]] = {}
        for dimension, raw_values in sorted(self.dimensions.items()):
            if (
                not isinstance(dimension, str)
                or len(dimension) > 96
                or _DIMENSION_PATTERN.fullmatch(dimension) is None
            ):
                raise ValueError("coverage dimension 必须是长度不超过 96 的小写 snake_case。")
            if not isinstance(raw_values, tuple) or not raw_values:
                raise ValueError(f"coverage_filter.{dimension} 必须是非空 tuple。")
            values = tuple(sorted(set(raw_values)))
            if len(values) != len(raw_values):
                raise ValueError(f"coverage_filter.{dimension} 不能包含重复值。")
            if any(
                not isinstance(value, str)
                or not value
                or value != value.strip()
                or len(value) > 160
                for value in values
            ):
                raise ValueError(
                    f"coverage_filter.{dimension} 的值必须非空、无首尾空白且不超过 160 字符。"
                )
            normalized[dimension] = values
        object.__setattr__(self, "dimensions", MappingProxyType(normalized))

    @property
    def universal(self) -> bool:
        return not self.dimensions

    def overlaps(self, other: SourceCoverageFilter) -> bool:
        if not isinstance(other, SourceCoverageFilter):
            raise TypeError("coverage overlap 只能比较 SourceCoverageFilter。")
        shared_dimensions = set(self.dimensions) & set(other.dimensions)
        return not any(
            set(self.dimensions[dimension]).isdisjoint(other.dimensions[dimension])
            for dimension in shared_dimensions
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "dimensions": self.dimensions,
            }
        )


@dataclass(frozen=True, slots=True)
class FallbackPolicy:
    enabled: bool
    max_candidates_per_partition: int
    mark_degraded: bool
    require_difference_evidence: bool

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise TypeError("fallback_policy.enabled 必须是 bool。")
        if (
            isinstance(self.max_candidates_per_partition, bool)
            or not isinstance(self.max_candidates_per_partition, int)
            or not 0 <= self.max_candidates_per_partition <= 32
        ):
            raise ValueError("max_candidates_per_partition 必须在 0 到 32 之间。")
        if not isinstance(self.mark_degraded, bool) or not isinstance(
            self.require_difference_evidence,
            bool,
        ):
            raise TypeError("fallback 证据开关必须是 bool。")
        if self.enabled:
            if self.max_candidates_per_partition < 1:
                raise ValueError("启用 fallback 时至少允许一个候选。")
            if not self.mark_degraded or not self.require_difference_evidence:
                raise ValueError("fallback 必须标记 degraded 并生成差异或缺口证据。")
        elif self.max_candidates_per_partition != 0:
            raise ValueError("禁用 fallback 时 max_candidates_per_partition 必须为 0。")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "max_candidates_per_partition": self.max_candidates_per_partition,
            "mark_degraded": self.mark_degraded,
            "require_difference_evidence": self.require_difference_evidence,
        }


@dataclass(frozen=True, slots=True)
class MixedSourcePolicy:
    mode: MixedSourceMode
    manifest_attribution_required: bool = True
    field_level_mixing_allowed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.mode, MixedSourceMode):
            raise TypeError("mixed_source_policy.mode 必须是 MixedSourceMode。")
        if self.manifest_attribution_required is not True:
            raise ValueError("任何来源选择都必须在 manifest 中逐分区归因。")
        if self.field_level_mixing_allowed is not False:
            raise ValueError("政策不得允许同一主键或字段级静默混源。")

    def to_canonical_value(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "manifest_attribution_required": self.manifest_attribution_required,
            "field_level_mixing_allowed": self.field_level_mixing_allowed,
        }


@dataclass(frozen=True, slots=True)
class SourceSelectionPolicyEntry:
    priority: int
    role: SourceSelectionRole
    materialization_definition_id: str
    source_id: str
    source_stream_id: str | None
    coverage_filter: SourceCoverageFilter
    enabled: bool

    def __post_init__(self) -> None:
        _validate_revision(self.priority, field_name="source_selection_entry.priority")
        if not isinstance(self.role, SourceSelectionRole):
            raise TypeError("source_selection_entry.role 必须是 SourceSelectionRole。")
        _validate_uuid(
            self.materialization_definition_id,
            field_name="materialization_definition_id",
        )
        _validate_uuid(self.source_id, field_name="source_id")
        if self.source_stream_id is not None:
            _validate_uuid(self.source_stream_id, field_name="source_stream_id")
        if not isinstance(self.coverage_filter, SourceCoverageFilter):
            raise TypeError("coverage_filter 必须是 SourceCoverageFilter。")
        if not isinstance(self.enabled, bool):
            raise TypeError("source_selection_entry.enabled 必须是 bool。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "priority": self.priority,
                "role": self.role,
                "materialization_definition_id": self.materialization_definition_id,
                "source_id": self.source_id,
                "source_stream_id": self.source_stream_id,
                "coverage_filter": self.coverage_filter,
                "enabled": self.enabled,
            }
        )


@dataclass(frozen=True, slots=True)
class SourceSelectionPolicy:
    id: str
    data_asset_id: str
    data_contract_id: str
    version: int
    status: DefinitionStatus
    selection_granularity: SelectionGranularity
    fallback_policy: FallbackPolicy
    mixed_source_policy: MixedSourcePolicy
    quality_thresholds: Mapping[str, object]
    quota_budget: Mapping[str, object]
    manual_approval_rules: Mapping[str, object]
    entries: tuple[SourceSelectionPolicyEntry, ...]
    created_by: str
    created_at: datetime
    activated_at: datetime | None
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="source_selection_policy.id")
        _validate_uuid(self.data_asset_id, field_name="data_asset_id")
        _validate_uuid(self.data_contract_id, field_name="data_contract_id")
        _validate_revision(self.version, field_name="source_selection_policy.version")
        if not isinstance(self.status, DefinitionStatus):
            raise TypeError("source_selection_policy.status 必须是 DefinitionStatus。")
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        )
        if not isinstance(self.selection_granularity, SelectionGranularity):
            raise TypeError("selection_granularity 必须是 SelectionGranularity。")
        if not isinstance(self.fallback_policy, FallbackPolicy):
            raise TypeError("fallback_policy 必须是 FallbackPolicy。")
        if not isinstance(self.mixed_source_policy, MixedSourcePolicy):
            raise TypeError("mixed_source_policy 必须是 MixedSourcePolicy。")
        _validate_actor_ref(self.created_by, field_name="source_selection_policy.created_by")
        if self.created_at is None:
            raise ValueError("source_selection_policy.created_at 必须带明确时区。")
        _validate_aware_datetime(
            self.created_at,
            field_name="source_selection_policy.created_at",
        )
        _validate_aware_datetime(self.activated_at, field_name="activated_at")
        if self.status in {
            DefinitionStatus.ACTIVE,
            DefinitionStatus.DEPRECATED,
            DefinitionStatus.RETIRED,
        }:
            if self.activated_at is None:
                raise ValueError("已激活 SourceSelectionPolicy 必须保存 activated_at。")
        elif self.activated_at is not None:
            raise ValueError("draft/validating SourceSelectionPolicy 不能保存 activated_at。")

        for field_name in (
            "quality_thresholds",
            "quota_budget",
            "manual_approval_rules",
        ):
            object.__setattr__(
                self,
                field_name,
                freeze_non_secret_json(
                    getattr(self, field_name),
                    field=f"source_selection_policy.{field_name}",
                ),
            )

        entries = tuple(self.entries)
        if not entries or any(
            not isinstance(entry, SourceSelectionPolicyEntry) for entry in entries
        ):
            raise ValueError("SourceSelectionPolicy 必须至少包含一个有效候选项。")
        if tuple(entry.priority for entry in entries) != tuple(range(1, len(entries) + 1)):
            raise ValueError("来源候选项必须按 priority=1..N 排序且连续。")
        candidate_keys = {
            (
                entry.materialization_definition_id,
                entry.source_id,
                entry.source_stream_id,
                entry.role,
                stable_hash(entry.coverage_filter).value,
            )
            for entry in entries
        }
        if len(candidate_keys) != len(entries):
            raise ValueError("来源政策不能重复声明相同候选、角色和覆盖范围。")
        enabled_entries = [entry for entry in entries if entry.enabled]
        primary_entries = [
            entry for entry in enabled_entries if entry.role is SourceSelectionRole.PRIMARY
        ]
        if not primary_entries:
            raise ValueError("来源政策必须至少包含一个 enabled primary 候选。")
        for index, left in enumerate(primary_entries):
            for right in primary_entries[index + 1 :]:
                if left.coverage_filter.overlaps(right.coverage_filter):
                    raise ValueError(
                        "enabled primary 的 coverage_filter 必须两两互斥，"
                        "确保同一分区只有一个主定义。"
                    )
        if (
            self.mixed_source_policy.mode is MixedSourceMode.SINGLE_SOURCE
            and len(primary_entries) != 1
        ):
            raise ValueError("single_source 政策只能有一个 enabled primary。")
        fallback_entries = [
            entry for entry in enabled_entries if entry.role is SourceSelectionRole.FALLBACK
        ]
        if bool(fallback_entries) is not self.fallback_policy.enabled:
            raise ValueError("fallback_policy.enabled 必须与 enabled fallback 候选一致。")
        if any(
            sum(
                fallback.coverage_filter.overlaps(primary.coverage_filter)
                for fallback in fallback_entries
            )
            > self.fallback_policy.max_candidates_per_partition
            for primary in primary_entries
        ):
            raise ValueError("enabled fallback 候选数超过每分区政策上限。")
        for entry in enabled_entries:
            if entry.role is SourceSelectionRole.PRIMARY:
                continue
            matching_primary = [
                primary
                for primary in primary_entries
                if primary.coverage_filter.overlaps(entry.coverage_filter)
            ]
            if not matching_primary:
                raise ValueError("fallback/cross_check 必须覆盖至少一个 primary 范围。")
            if min(primary.priority for primary in matching_primary) >= entry.priority:
                raise ValueError("fallback/cross_check priority 必须晚于其 primary。")
        self._validate_granularity(enabled_entries)
        object.__setattr__(self, "entries", entries)

        expected_definition_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_definition_hash:
            raise ValueError("definition_hash 与 canonical SourceSelectionPolicy 不一致。")
        object.__setattr__(self, "definition_hash", expected_definition_hash)

    def _validate_granularity(
        self,
        entries: list[SourceSelectionPolicyEntry],
    ) -> None:
        if self.selection_granularity is SelectionGranularity.RUN:
            if any(not entry.coverage_filter.universal for entry in entries):
                raise ValueError("run 粒度政策不能声明候选覆盖过滤器。")
            return
        required_dimension = {
            SelectionGranularity.MARKET: "market",
            SelectionGranularity.INSTRUMENT: "instrument_id",
        }.get(self.selection_granularity)
        if required_dimension is not None and any(
            not entry.coverage_filter.universal
            and required_dimension not in entry.coverage_filter.dimensions
            for entry in entries
        ):
            raise ValueError(
                f"{self.selection_granularity.value} 粒度过滤器必须包含 {required_dimension} 维度。"
            )

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "data_asset_id": self.data_asset_id,
                "data_contract_id": self.data_contract_id,
                "version": self.version,
                "selection_granularity": self.selection_granularity,
                "fallback_policy": self.fallback_policy,
                "mixed_source_policy": self.mixed_source_policy,
                "quality_thresholds": self.quality_thresholds,
                "quota_budget": self.quota_budget,
                "manual_approval_rules": self.manual_approval_rules,
                "entries": self.entries,
            }
        )

    def transition(
        self,
        target: DefinitionStatus,
        *,
        occurred_at: datetime,
    ) -> SourceSelectionPolicy:
        if occurred_at is None:
            raise ValueError("occurred_at 必须带明确时区。")
        _validate_aware_datetime(occurred_at, field_name="occurred_at")
        lifecycle = DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=self.status,
        ).transition(target)
        activated_at = self.activated_at
        if lifecycle.status is DefinitionStatus.ACTIVE:
            activated_at = occurred_at
        return replace(self, status=lifecycle.status, activated_at=activated_at)


def validate_source_selection_references(
    policy: SourceSelectionPolicy,
    *,
    asset: DataAsset,
    contract: DataContract,
    definitions: Mapping[str, MaterializationDefinition],
    sources: Mapping[str, Source],
    source_streams: Mapping[str, SourceStream],
) -> None:
    """激活前验证政策中的跨聚合引用和可选 SourceStream 所属关系。"""

    if policy.data_asset_id != asset.id:
        raise ValueError("SourceSelectionPolicy 引用了不同的 DataAsset。")
    if policy.data_contract_id != contract.id or contract.data_asset_id != asset.id:
        raise ValueError("SourceSelectionPolicy 的 DataContract 不属于目标 DataAsset。")
    if policy.status is DefinitionStatus.ACTIVE:
        if asset.status is not AssetStatus.ACTIVE:
            raise ValueError("active SourceSelectionPolicy 只能绑定 active DataAsset。")
        if contract.status is not DefinitionStatus.ACTIVE:
            raise ValueError("active SourceSelectionPolicy 只能绑定 active DataContract。")
    for entry in policy.entries:
        definition = definitions.get(entry.materialization_definition_id)
        if definition is None or definition.data_contract_id != contract.id:
            raise ValueError("政策候选引用了不存在或属于其他契约的物化定义。")
        source = sources.get(entry.source_id)
        if source is None:
            raise ValueError("政策候选引用了不存在的 Source。")
        if entry.source_stream_id is not None:
            source_stream = source_streams.get(entry.source_stream_id)
            if source_stream is None or source_stream.source_id != source.id:
                raise ValueError("候选 SourceStream 不属于同一 Source。")
        if policy.status is DefinitionStatus.ACTIVE and entry.enabled:
            if definition.status is not DefinitionStatus.ACTIVE:
                raise ValueError("active 政策的 enabled 候选必须引用 active 物化定义。")
            if not source.enabled:
                raise ValueError("active 政策的 enabled 候选不能引用 disabled Source。")
            if (
                entry.source_stream_id is not None
                and not source_streams[entry.source_stream_id].enabled
            ):
                raise ValueError("active 政策的 enabled 候选不能引用 disabled SourceStream。")
