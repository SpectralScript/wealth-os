"""投资数据集纵向链的 fail-closed 编排骨架。"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from app.domain.data.canonical import ContentHash, stable_hash
from app.domain.data.identifiers import AssetKey
from app.domain.data.investment_datasets import (
    DatasetComponentEvidence,
    DatasetComponentSpec,
    InvestmentDatasetBlueprint,
    InvestmentDatasetBuild,
    PointInTimeContext,
)
from app.domain.data.scope import DataScope, ReleaseChannel


class InvestmentDatasetPipelineError(RuntimeError):
    """投资数据集编排的稳定错误基类。"""


class InvestmentDatasetBuildBlockedError(InvestmentDatasetPipelineError):
    """任一组件失败、降级或未通过质量门时阻断整条构建。"""

    def __init__(self, *, component_name: str, reason: str) -> None:
        super().__init__(f"投资数据集在组件 {component_name} 被阻断：{reason}")
        self.component_name = component_name
        self.reason = reason


class InvestmentDatasetIdempotencyConflictError(InvestmentDatasetPipelineError):
    """同一 build_id 被用于不同构建请求。"""


@dataclass(frozen=True, slots=True)
class BuildInvestmentDatasetCommand:
    build_id: str
    blueprint: InvestmentDatasetBlueprint
    temporal_context: PointInTimeContext
    scope: DataScope
    release_channel: ReleaseChannel
    requested_by: str

    def __post_init__(self) -> None:
        try:
            parsed = UUID(self.build_id)
        except (AttributeError, ValueError):
            raise ValueError("build_id 必须是规范 UUID。") from None
        if str(parsed) != self.build_id.lower():
            raise ValueError("build_id 必须是规范 UUID。")
        if not isinstance(self.blueprint, InvestmentDatasetBlueprint):
            raise TypeError("blueprint 必须是 InvestmentDatasetBlueprint。")
        if not isinstance(self.temporal_context, PointInTimeContext):
            raise TypeError("temporal_context 必须是 PointInTimeContext。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("release_channel 必须是 ReleaseChannel。")
        if (
            not isinstance(self.requested_by, str)
            or len(self.requested_by) > 160
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*", self.requested_by) is None
        ):
            raise ValueError("requested_by 必须是稳定主体引用。")

    @property
    def request_hash(self) -> ContentHash:
        return stable_hash(
            {
                "build_id": self.build_id,
                "blueprint_hash": self.blueprint.definition_hash,
                "temporal_context": self.temporal_context,
                "scope": self.scope,
                "release_channel": self.release_channel,
                "requested_by": self.requested_by,
            }
        )


@dataclass(frozen=True, slots=True)
class MaterializeDatasetComponentCommand:
    build_id: str
    component: DatasetComponentSpec
    temporal_context: PointInTimeContext
    scope: DataScope
    release_channel: ReleaseChannel
    upstreams: tuple[DatasetComponentEvidence, ...]
    requested_by: str


class InvestmentDatasetMaterializer(Protocol):
    """把组件角色解析为现有 DataRun、Snapshot/Release 与 QueryReceipt。"""

    def materialize(
        self,
        command: MaterializeDatasetComponentCommand,
    ) -> DatasetComponentEvidence: ...


class InvestmentDatasetBuildRepository(Protocol):
    """成功结果只追加；失败证据由对应 DataRun 与质量事实承担。"""

    def get(self, build_id: str) -> InvestmentDatasetBuild | None: ...

    def append(self, build: InvestmentDatasetBuild) -> None: ...


class InvestmentDatasetBuilder:
    """按蓝图拓扑顺序执行，只有完整成功才写入最终构建事实。"""

    def __init__(
        self,
        *,
        materializer: InvestmentDatasetMaterializer,
        builds: InvestmentDatasetBuildRepository,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._materializer = materializer
        self._builds = builds
        self._clock = clock or (lambda: datetime.now(UTC))

    def build(self, command: BuildInvestmentDatasetCommand) -> InvestmentDatasetBuild:
        existing = self._builds.get(command.build_id)
        if existing is not None:
            if existing.request_hash != command.request_hash:
                raise InvestmentDatasetIdempotencyConflictError(
                    "相同 build_id 已绑定到不同请求。"
                )
            return existing

        completed: dict[str, DatasetComponentEvidence] = {}
        for component in command.blueprint.components:
            upstreams = tuple(completed[name] for name in component.depends_on)
            materialize_command = MaterializeDatasetComponentCommand(
                build_id=command.build_id,
                component=component,
                temporal_context=command.temporal_context,
                scope=command.scope,
                release_channel=command.release_channel,
                upstreams=upstreams,
                requested_by=command.requested_by,
            )
            try:
                evidence = self._materializer.materialize(materialize_command)
            except Exception as error:
                raise InvestmentDatasetBuildBlockedError(
                    component_name=component.name,
                    reason=str(error) or error.__class__.__name__,
                ) from error
            self._validate_evidence(
                component=component,
                command=command,
                evidence=evidence,
            )
            completed[component.name] = evidence

        blueprint_hash = command.blueprint.definition_hash
        assert blueprint_hash is not None
        result = InvestmentDatasetBuild(
            id=command.build_id,
            request_hash=command.request_hash,
            blueprint_key=command.blueprint.key,
            blueprint_version=command.blueprint.version,
            blueprint_hash=blueprint_hash,
            temporal_context=command.temporal_context,
            scope=command.scope,
            components=tuple(
                completed[component.name] for component in command.blueprint.components
            ),
            universe_component=command.blueprint.universe_component,
            feature_components=command.blueprint.feature_components,
            dataset_component=command.blueprint.dataset_component,
            requested_by=command.requested_by,
            created_at=self._clock(),
        )
        self._builds.append(result)
        return result

    @staticmethod
    def _validate_evidence(
        *,
        component: DatasetComponentSpec,
        command: BuildInvestmentDatasetCommand,
        evidence: DatasetComponentEvidence,
    ) -> None:
        if not isinstance(evidence, DatasetComponentEvidence):
            raise InvestmentDatasetBuildBlockedError(
                component_name=component.name,
                reason="materializer 未返回 DatasetComponentEvidence。",
            )
        if evidence.component_name != component.name or evidence.asset_key != component.asset_key:
            raise InvestmentDatasetBuildBlockedError(
                component_name=component.name,
                reason="返回证据与组件身份不一致。",
            )
        if evidence.decision_time != command.temporal_context.decision_time:
            raise InvestmentDatasetBuildBlockedError(
                component_name=component.name,
                reason="返回证据使用了不同的 decision_time。",
            )
        if evidence.release_channel is not command.release_channel:
            raise InvestmentDatasetBuildBlockedError(
                component_name=component.name,
                reason="返回证据使用了不同的 ReleaseChannel。",
            )
        if not evidence.quality_passed:
            raise InvestmentDatasetBuildBlockedError(
                component_name=component.name,
                reason="质量门未通过。",
            )
        if evidence.degraded:
            raise InvestmentDatasetBuildBlockedError(
                component_name=component.name,
                reason="正式投资数据集禁止使用 degraded 组件。",
            )


def cn_a_investment_dataset_blueprint() -> InvestmentDatasetBlueprint:
    """R01 首个 A 股纵向切片的稳定依赖骨架，不包含具体选股或特征参数。"""

    point_in_time = {"query_mode": "point_in_time", "future_data_guard": "fail_closed"}
    return InvestmentDatasetBlueprint(
        key="cn_a_investment_dataset",
        version=1,
        components=(
            DatasetComponentSpec(
                name="instrument_identities",
                asset_key=AssetKey("cn_a_instruments"),
                semantics=point_in_time,
            ),
            DatasetComponentSpec(
                name="daily_bars",
                asset_key=AssetKey("cn_a_daily_bars"),
                semantics=point_in_time,
            ),
            DatasetComponentSpec(
                name="adjustment_factors",
                asset_key=AssetKey("cn_a_adjustment_factors"),
                semantics=point_in_time,
            ),
            DatasetComponentSpec(
                name="financial_facts",
                asset_key=AssetKey("cn_a_financial_facts"),
                semantics=point_in_time,
            ),
            DatasetComponentSpec(
                name="trading_status",
                asset_key=AssetKey("cn_a_trading_status"),
                depends_on=("instrument_identities",),
                semantics=point_in_time,
            ),
            DatasetComponentSpec(
                name="universe",
                asset_key=AssetKey("cn_a_universe"),
                depends_on=("daily_bars", "instrument_identities", "trading_status"),
                semantics={
                    **point_in_time,
                    "membership": "dynamic_by_session",
                    "identity": "permanent_instrument_id",
                },
            ),
            DatasetComponentSpec(
                name="features",
                asset_key=AssetKey("derived_market_features"),
                depends_on=(
                    "adjustment_factors",
                    "daily_bars",
                    "financial_facts",
                    "trading_status",
                ),
                semantics={
                    **point_in_time,
                    "inputs": "frozen_snapshots_only",
                },
            ),
            DatasetComponentSpec(
                name="dataset",
                asset_key=AssetKey("cn_a_investment_dataset"),
                depends_on=("features", "universe"),
                semantics={
                    **point_in_time,
                    "execution_lag": "t_plus_one",
                    "inputs": "frozen_snapshots_only",
                },
            ),
        ),
        universe_component="universe",
        feature_components=("features",),
        dataset_component="dataset",
    )
__all__ = (
    "BuildInvestmentDatasetCommand",
    "InvestmentDatasetBuildBlockedError",
    "InvestmentDatasetBuilder",
    "InvestmentDatasetBuildRepository",
    "InvestmentDatasetIdempotencyConflictError",
    "InvestmentDatasetMaterializer",
    "InvestmentDatasetPipelineError",
    "MaterializeDatasetComponentCommand",
    "cn_a_investment_dataset_blueprint",
)
