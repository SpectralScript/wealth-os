"""投资数据集的时点、依赖蓝图与冻结证据契约。"""

from __future__ import annotations

import heapq
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetKey
from app.domain.data.scope import DataScope, ReleaseChannel

_STABLE_CODE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
_ACTOR_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")


def _aware_utc(value: datetime, *, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} 必须是 datetime。")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
    return value.astimezone(UTC)


def _validate_uuid(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        parsed = UUID(value)
    except (AttributeError, ValueError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_code(value: str, *, field_name: str, max_length: int = 128) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= max_length
        or _STABLE_CODE.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 {max_length} 的小写 snake_case。")


@dataclass(frozen=True, order=True, slots=True)
class PointInTimeContext:
    """一次历史决策只允许读取当时已经生效、可知且已入库的事实。"""

    as_of: datetime
    decision_time: datetime

    def __post_init__(self) -> None:
        as_of = _aware_utc(self.as_of, field_name="point_in_time.as_of")
        decision_time = _aware_utc(
            self.decision_time,
            field_name="point_in_time.decision_time",
        )
        if as_of > decision_time:
            raise ValueError("as_of 不能晚于 decision_time。")
        object.__setattr__(self, "as_of", as_of)
        object.__setattr__(self, "decision_time", decision_time)

    def includes(
        self,
        *,
        effective_at: datetime,
        known_at: datetime,
        ingested_at: datetime,
    ) -> bool:
        """判断一条带三时间轴的事实能否进入本次决策数据集。"""

        effective = _aware_utc(effective_at, field_name="effective_at")
        known = _aware_utc(known_at, field_name="known_at")
        ingested = _aware_utc(ingested_at, field_name="ingested_at")
        return (
            effective <= self.as_of
            and known <= self.decision_time
            and ingested <= self.decision_time
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "as_of": self.as_of,
                "decision_time": self.decision_time,
            }
        )


@dataclass(frozen=True, order=True, slots=True)
class DatasetComponentSpec:
    """投资数据集蓝图中的一个稳定资产角色。"""

    name: str
    asset_key: AssetKey
    depends_on: tuple[str, ...] = ()
    semantics: Mapping[str, object] = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        _validate_code(self.name, field_name="dataset_component.name", max_length=96)
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("dataset_component.asset_key 必须是 AssetKey。")
        dependencies = tuple(self.depends_on)
        if len(dependencies) != len(set(dependencies)):
            raise ValueError("dataset_component.depends_on 不能重复。")
        for dependency in dependencies:
            _validate_code(
                dependency,
                field_name="dataset_component.depends_on",
                max_length=96,
            )
        if self.name in dependencies:
            raise ValueError("dataset_component 不能依赖自身。")
        object.__setattr__(self, "depends_on", tuple(sorted(dependencies)))
        object.__setattr__(
            self,
            "semantics",
            freeze_non_secret_json(
                self.semantics,
                field=f"dataset_component.{self.name}.semantics",
            ),
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "name": self.name,
                "asset_key": self.asset_key,
                "depends_on": self.depends_on,
                "semantics": self.semantics,
            }
        )


@dataclass(frozen=True, slots=True)
class InvestmentDatasetBlueprint:
    """来源事实到 Universe、Feature 和最终 Dataset 的确定性 DAG。"""

    key: str
    version: int
    components: tuple[DatasetComponentSpec, ...]
    universe_component: str
    feature_components: tuple[str, ...]
    dataset_component: str
    definition_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_code(self.key, field_name="dataset_blueprint.key")
        if isinstance(self.version, bool) or not 1 <= self.version <= 2_147_483_647:
            raise ValueError("dataset_blueprint.version 必须是正整数。")
        components = tuple(self.components)
        if not components or any(not isinstance(item, DatasetComponentSpec) for item in components):
            raise TypeError("dataset_blueprint.components 必须包含 DatasetComponentSpec。")
        names = tuple(item.name for item in components)
        if len(names) != len(set(names)):
            raise ValueError("dataset_blueprint.components 不能包含重复 name。")
        asset_keys = tuple(item.asset_key for item in components)
        if len(asset_keys) != len(set(asset_keys)):
            raise ValueError("dataset_blueprint.components 不能重复使用 asset_key。")

        by_name = {item.name: item for item in components}
        for component in components:
            missing = set(component.depends_on) - set(by_name)
            if missing:
                raise ValueError(
                    f"dataset_component {component.name} 引用了不存在的依赖："
                    f"{', '.join(sorted(missing))}。"
                )

        feature_components = tuple(self.feature_components)
        if not feature_components or len(feature_components) != len(set(feature_components)):
            raise ValueError("feature_components 必须非空且不能重复。")
        role_names = (self.universe_component, *feature_components, self.dataset_component)
        if any(name not in by_name for name in role_names):
            raise ValueError("Universe、Feature 或 Dataset 角色引用了不存在的组件。")
        if len(set(role_names)) != len(role_names):
            raise ValueError("Universe、Feature 和 Dataset 角色必须彼此独立。")
        dataset_dependencies = set(by_name[self.dataset_component].depends_on)
        required_dataset_dependencies = {self.universe_component, *feature_components}
        if not required_dataset_dependencies.issubset(dataset_dependencies):
            raise ValueError("最终 Dataset 必须直接依赖 Universe 和全部 Feature 组件。")

        ordered = self._topological_order(by_name)
        object.__setattr__(self, "components", ordered)
        object.__setattr__(self, "feature_components", tuple(sorted(feature_components)))
        expected_hash = stable_hash(self.definition_payload())
        if self.definition_hash is not None and self.definition_hash != expected_hash:
            raise ValueError("definition_hash 与 canonical Dataset blueprint 不一致。")
        object.__setattr__(self, "definition_hash", expected_hash)

    @staticmethod
    def _topological_order(
        components: Mapping[str, DatasetComponentSpec],
    ) -> tuple[DatasetComponentSpec, ...]:
        dependents: dict[str, list[str]] = {name: [] for name in components}
        pending = {name: len(component.depends_on) for name, component in components.items()}
        for name, component in components.items():
            for dependency in component.depends_on:
                dependents[dependency].append(name)
        ready = [name for name, count in pending.items() if count == 0]
        heapq.heapify(ready)
        ordered: list[DatasetComponentSpec] = []
        while ready:
            name = heapq.heappop(ready)
            ordered.append(components[name])
            for dependent in sorted(dependents[name]):
                pending[dependent] -= 1
                if pending[dependent] == 0:
                    heapq.heappush(ready, dependent)
        if len(ordered) != len(components):
            raise ValueError("dataset_blueprint.components 存在循环依赖。")
        return tuple(ordered)

    def definition_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "key": self.key,
                "version": self.version,
                "components": self.components,
                "universe_component": self.universe_component,
                "feature_components": self.feature_components,
                "dataset_component": self.dataset_component,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                **self.definition_payload(),
                "definition_hash": self.definition_hash,
            }
        )


@dataclass(frozen=True, slots=True)
class DatasetComponentEvidence:
    """一个组件经 Snapshot、Release 和 QueryReceipt 闭合后的冻结证据。"""

    component_name: str
    asset_key: AssetKey
    snapshot_id: str
    release_id: str
    receipt_id: str
    manifest_hash: ContentHash
    release_hash: ContentHash
    receipt_hash: ContentHash
    result_hash: ContentHash
    row_count: int
    decision_time: datetime
    release_channel: ReleaseChannel
    quality_passed: bool
    degraded: bool

    def __post_init__(self) -> None:
        _validate_code(self.component_name, field_name="component_evidence.name", max_length=96)
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("component_evidence.asset_key 必须是 AssetKey。")
        for field_name in ("snapshot_id", "release_id", "receipt_id"):
            _validate_uuid(getattr(self, field_name), field_name=f"component_evidence.{field_name}")
        for field_name in ("manifest_hash", "release_hash", "receipt_hash", "result_hash"):
            if not isinstance(getattr(self, field_name), ContentHash):
                raise TypeError(f"component_evidence.{field_name} 必须是 ContentHash。")
        if (
            isinstance(self.row_count, bool)
            or not isinstance(self.row_count, int)
            or self.row_count < 0
        ):
            raise ValueError("component_evidence.row_count 必须是非负整数。")
        object.__setattr__(
            self,
            "decision_time",
            _aware_utc(self.decision_time, field_name="component_evidence.decision_time"),
        )
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("component_evidence.release_channel 必须是 ReleaseChannel。")
        if not isinstance(self.quality_passed, bool) or not isinstance(self.degraded, bool):
            raise TypeError("quality_passed 和 degraded 必须是 bool。")

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "component_name": self.component_name,
                "asset_key": self.asset_key,
                "snapshot_id": self.snapshot_id,
                "release_id": self.release_id,
                "receipt_id": self.receipt_id,
                "manifest_hash": self.manifest_hash,
                "release_hash": self.release_hash,
                "receipt_hash": self.receipt_hash,
                "result_hash": self.result_hash,
                "row_count": self.row_count,
                "decision_time": self.decision_time,
                "release_channel": self.release_channel,
                "quality_passed": self.quality_passed,
                "degraded": self.degraded,
            }
        )


@dataclass(frozen=True, slots=True)
class InvestmentDatasetBuild:
    """完整纵向链成功后才允许保存的不可变构建结果。"""

    id: str
    request_hash: ContentHash
    blueprint_key: str
    blueprint_version: int
    blueprint_hash: ContentHash
    temporal_context: PointInTimeContext
    scope: DataScope
    components: tuple[DatasetComponentEvidence, ...]
    universe_component: str
    feature_components: tuple[str, ...]
    dataset_component: str
    requested_by: str
    created_at: datetime
    build_hash: ContentHash | None = field(default=None)

    def __post_init__(self) -> None:
        _validate_uuid(self.id, field_name="investment_dataset_build.id")
        for field_name in ("request_hash", "blueprint_hash"):
            if not isinstance(getattr(self, field_name), ContentHash):
                raise TypeError(f"investment_dataset_build.{field_name} 必须是 ContentHash。")
        _validate_code(self.blueprint_key, field_name="investment_dataset_build.blueprint_key")
        if isinstance(self.blueprint_version, bool) or self.blueprint_version < 1:
            raise ValueError("investment_dataset_build.blueprint_version 必须是正整数。")
        if not isinstance(self.temporal_context, PointInTimeContext):
            raise TypeError("investment_dataset_build.temporal_context 必须是 PointInTimeContext。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("investment_dataset_build.scope 必须是 DataScope。")
        components = tuple(self.components)
        if not components or any(
            not isinstance(item, DatasetComponentEvidence) for item in components
        ):
            raise TypeError("investment_dataset_build.components 必须包含冻结组件证据。")
        names = tuple(item.component_name for item in components)
        if len(names) != len(set(names)):
            raise ValueError("investment_dataset_build.components 不能重复。")
        required = {self.universe_component, *self.feature_components, self.dataset_component}
        if not required.issubset(names):
            raise ValueError("构建结果缺少 Universe、Feature 或 Dataset 证据。")
        if any(item.decision_time != self.temporal_context.decision_time for item in components):
            raise ValueError("所有组件必须使用同一个 decision_time。")
        if any(not item.quality_passed or item.degraded for item in components):
            raise ValueError("质量失败或 degraded 组件不能形成正式投资数据集。")
        if any(item.release_channel is not components[0].release_channel for item in components):
            raise ValueError("所有组件必须来自同一 ReleaseChannel。")
        if (
            not isinstance(self.requested_by, str)
            or len(self.requested_by) > 160
            or _ACTOR_REF.fullmatch(self.requested_by) is None
        ):
            raise ValueError("requested_by 必须是稳定主体引用。")
        created_at = _aware_utc(self.created_at, field_name="investment_dataset_build.created_at")
        if created_at < self.temporal_context.decision_time:
            raise ValueError("构建时间不能早于 decision_time。")
        object.__setattr__(self, "created_at", created_at)
        object.__setattr__(self, "components", components)
        object.__setattr__(self, "feature_components", tuple(sorted(self.feature_components)))
        expected_hash = stable_hash(self.build_payload())
        if self.build_hash is not None and self.build_hash != expected_hash:
            raise ValueError("build_hash 与 canonical 投资数据集构建结果不一致。")
        object.__setattr__(self, "build_hash", expected_hash)

    def build_payload(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "id": self.id,
                "request_hash": self.request_hash,
                "blueprint_key": self.blueprint_key,
                "blueprint_version": self.blueprint_version,
                "blueprint_hash": self.blueprint_hash,
                "temporal_context": self.temporal_context,
                "scope": self.scope,
                "components": self.components,
                "universe_component": self.universe_component,
                "feature_components": self.feature_components,
                "dataset_component": self.dataset_component,
                "requested_by": self.requested_by,
                "created_at": self.created_at,
            }
        )

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType({**self.build_payload(), "build_hash": self.build_hash})
