"""七维 AssetHealth 投影与带完整上下文的 FitnessEvaluation。"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.application.data.querying import (
    ResolvedSnapshot,
    SnapshotResolutionError,
    SnapshotResolver,
    SnapshotSelector,
    scope_within,
)
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    AssetHealth,
    AssetHealthFacet,
    AssetHealthStatus,
    AssetKey,
    AssetRelease,
    AssetReleaseHead,
    AssetStatus,
    ContractVersion,
    DataRun,
    DataScope,
    DatasetSnapshot,
    FitnessDecision,
    FitnessEvaluation,
    FitnessFinding,
    FitnessFindingSeverity,
    Purpose,
    ReleaseChannel,
    RunStatus,
    SourceHealthStatus,
)
from app.domain.data.configuration import freeze_non_secret_json

_ISO_DURATION_PATTERN = re.compile(
    r"P(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?"
)
_PRODUCTION_PURPOSES = frozenset({Purpose.RISK, Purpose.PERFORMANCE, Purpose.TRADING})


class FitnessError(RuntimeError):
    """健康或适用性评估无法形成可靠结果。"""


class ProductionDataBlockedError(FitnessError):
    """ProductionDataGate 拒绝不满足交易级约束的数据。"""


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")


def _parse_max_lag(policy: Mapping[str, object]) -> timedelta | None:
    raw = policy.get("max_lag")
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise FitnessError("freshness_policy.max_lag 必须是 ISO 8601 duration。")
    matched = _ISO_DURATION_PATTERN.fullmatch(raw)
    if matched is None or not any(matched.groupdict().values()):
        raise FitnessError("freshness_policy.max_lag 必须是非零 ISO 8601 duration。")
    duration = timedelta(
        days=int(matched.group("days") or 0),
        hours=int(matched.group("hours") or 0),
        minutes=int(matched.group("minutes") or 0),
        seconds=int(matched.group("seconds") or 0),
    )
    if duration <= timedelta(0):
        raise FitnessError("freshness_policy.max_lag 必须大于零。")
    return duration


def _aggregate_health(facets: tuple[AssetHealthFacet, ...]) -> AssetHealthStatus:
    statuses = {item.status for item in facets}
    if AssetHealthStatus.UNHEALTHY in statuses:
        return AssetHealthStatus.UNHEALTHY
    if AssetHealthStatus.DEGRADED in statuses:
        return AssetHealthStatus.DEGRADED
    if AssetHealthStatus.UNKNOWN in statuses:
        return AssetHealthStatus.UNKNOWN
    return AssetHealthStatus.HEALTHY


class AssetHealthProjector:
    """从当前定义、来源、发布和运行事实确定性生成七维健康读模型。"""

    def __init__(self, *, uow_factory: DataPlatformUnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    def project(
        self,
        *,
        asset_key: AssetKey,
        release_channel: ReleaseChannel,
        required_scope: DataScope,
        evaluated_at: datetime,
    ) -> AssetHealth:
        if not isinstance(asset_key, AssetKey):
            raise TypeError("asset_key 必须是 AssetKey。")
        if not isinstance(release_channel, ReleaseChannel):
            raise TypeError("release_channel 必须是 ReleaseChannel。")
        if not isinstance(required_scope, DataScope):
            raise TypeError("required_scope 必须是 DataScope。")
        _validate_aware(evaluated_at, field_name="evaluated_at")
        with self._uow_factory() as uow:
            asset = uow.data_assets.get_by_key(asset_key)
            if asset is None:
                raise FitnessError("DataAsset 不存在。")
            contract = uow.data_contracts.get_active(asset_key)
            definitions = (
                ()
                if contract is None
                else tuple(uow.materialization_definitions.list_active_for_contract(contract.id))
            )
            runs = tuple(uow.data_runs.list_for_asset(asset.id, limit=10))
            latest_run = max(runs, key=lambda item: item.created_at, default=None)
            source_states: list[tuple[bool, SourceHealthStatus]] = []
            if latest_run is not None:
                for binding in latest_run.frozen_source_bindings:
                    source = uow.sources.get(binding.source_id)
                    if source is None:
                        source_states.append((False, SourceHealthStatus.UNHEALTHY))
                        continue
                    source_states.append((source.enabled, source.health_status))
                    if binding.source_stream_id is not None:
                        stream = uow.source_streams.get(binding.source_stream_id)
                        if stream is None:
                            source_states.append((False, SourceHealthStatus.UNHEALTHY))
                        else:
                            source_states.append((stream.enabled, stream.health_status))
            head = uow.asset_release_heads.get(asset.id, release_channel)
            release = None if head is None else uow.asset_releases.get(head.asset_release_id)
            snapshot = None if release is None else uow.dataset_snapshots.get(release.snapshot_id)

        contract_facet = self._contract_facet(
            asset_active=asset.status is AssetStatus.ACTIVE,
            contract_exists=contract is not None,
            active_definition_count=len(definitions),
        )
        source_facet = self._source_facet(
            has_run=latest_run is not None,
            states=tuple(source_states),
        )
        freshness_facet = self._freshness_facet(
            contract_policy={} if contract is None else contract.freshness_policy,
            snapshot=snapshot,
            evaluated_at=evaluated_at,
        )
        coverage_facet = self._coverage_facet(
            snapshot=snapshot,
            required_scope=required_scope,
        )
        quality_facet = self._quality_facet(snapshot=snapshot)
        release_facet = self._release_facet(
            head=head,
            release=release,
            snapshot=snapshot,
            release_channel=release_channel,
        )
        pipeline_facet = self._pipeline_facet(runs=runs)
        facets = (
            contract_facet,
            source_facet,
            freshness_facet,
            coverage_facet,
            quality_facet,
            release_facet,
            pipeline_facet,
        )
        return AssetHealth(
            data_asset_id=asset.id,
            status=_aggregate_health(facets),
            facets=facets,
            release_channel=release_channel,
            required_scope=required_scope,
            evaluated_at=evaluated_at,
        )

    @staticmethod
    def _contract_facet(
        *,
        asset_active: bool,
        contract_exists: bool,
        active_definition_count: int,
    ) -> AssetHealthFacet:
        healthy = asset_active and contract_exists and active_definition_count > 0
        return AssetHealthFacet(
            code="contract",
            status=(AssetHealthStatus.HEALTHY if healthy else AssetHealthStatus.UNHEALTHY),
            summary=(
                "资产、DataContract 与 MaterializationDefinition 均可用。"
                if healthy
                else "资产生命周期、DataContract 或 MaterializationDefinition 不可用。"
            ),
            evidence={
                "asset_active": asset_active,
                "contract_exists": contract_exists,
                "active_definition_count": active_definition_count,
            },
        )

    @staticmethod
    def _source_facet(
        *,
        has_run: bool,
        states: tuple[tuple[bool, SourceHealthStatus], ...],
    ) -> AssetHealthFacet:
        if not has_run or not states:
            status = AssetHealthStatus.UNKNOWN
            summary = "尚无 Run 来源绑定可用于当前健康判断。"
        elif any(not enabled or state is SourceHealthStatus.UNHEALTHY for enabled, state in states):
            status = AssetHealthStatus.UNHEALTHY
            summary = "至少一个绑定 Source/SourceStream 已禁用或不健康。"
        elif any(state is SourceHealthStatus.DEGRADED for _, state in states):
            status = AssetHealthStatus.DEGRADED
            summary = "至少一个绑定 Source/SourceStream 处于降级状态。"
        elif any(state is SourceHealthStatus.UNKNOWN for _, state in states):
            status = AssetHealthStatus.UNKNOWN
            summary = "至少一个绑定 Source/SourceStream 尚无健康结论。"
        else:
            status = AssetHealthStatus.HEALTHY
            summary = "最近 Run 的全部绑定来源均已启用且健康。"
        return AssetHealthFacet(
            code="source",
            status=status,
            summary=summary,
            evidence={"binding_fact_count": len(states)},
        )

    @staticmethod
    def _freshness_facet(
        *,
        contract_policy: Mapping[str, object],
        snapshot: DatasetSnapshot | None,
        evaluated_at: datetime,
    ) -> AssetHealthFacet:
        max_lag = _parse_max_lag(contract_policy)
        if max_lag is None:
            return AssetHealthFacet(
                code="freshness",
                status=AssetHealthStatus.UNKNOWN,
                summary="DataContract 未声明 freshness_policy.max_lag。",
            )
        if snapshot is None:
            return AssetHealthFacet(
                code="freshness",
                status=AssetHealthStatus.UNHEALTHY,
                summary="不存在可用于新鲜度评估的已发布 Snapshot。",
                evidence={"max_lag_seconds": int(max_lag.total_seconds())},
            )
        as_of = snapshot.as_of
        age = evaluated_at - as_of
        healthy = timedelta(0) <= age <= max_lag
        return AssetHealthFacet(
            code="freshness",
            status=(AssetHealthStatus.HEALTHY if healthy else AssetHealthStatus.UNHEALTHY),
            summary=(
                "最近发布 Snapshot 满足新鲜度 SLA。"
                if healthy
                else "最近发布 Snapshot 已超过新鲜度 SLA。"
            ),
            evidence={
                "snapshot_id": snapshot.id,
                "snapshot_as_of": as_of,
                "age_seconds": int(age.total_seconds()),
                "max_lag_seconds": int(max_lag.total_seconds()),
            },
        )

    @staticmethod
    def _coverage_facet(
        *,
        snapshot: DatasetSnapshot | None,
        required_scope: DataScope,
    ) -> AssetHealthFacet:
        covered = snapshot is not None and scope_within(required_scope, snapshot.coverage)
        return AssetHealthFacet(
            code="coverage",
            status=(AssetHealthStatus.HEALTHY if covered else AssetHealthStatus.UNHEALTHY),
            summary=(
                "当前发布 Snapshot 完整覆盖默认观察范围。"
                if covered
                else "当前发布 Snapshot 不覆盖默认观察范围。"
            ),
            evidence={"snapshot_id": None if snapshot is None else snapshot.id},
        )

    @staticmethod
    def _quality_facet(*, snapshot: DatasetSnapshot | None) -> AssetHealthFacet:
        if snapshot is None:
            return AssetHealthFacet(
                code="quality",
                status=AssetHealthStatus.UNKNOWN,
                summary="不存在可评估质量的已发布 Snapshot。",
            )
        blocked = snapshot.quality_summary.get("blocked") is True
        degraded = snapshot.degraded
        status = (
            AssetHealthStatus.UNHEALTHY
            if blocked
            else AssetHealthStatus.DEGRADED
            if degraded
            else AssetHealthStatus.HEALTHY
        )
        return AssetHealthFacet(
            code="quality",
            status=status,
            summary=(
                "Snapshot 质量门被阻断。"
                if blocked
                else "Snapshot 带降级质量证据。"
                if degraded
                else "Snapshot 质量证据未阻断且未降级。"
            ),
            evidence={
                "snapshot_id": snapshot.id,
                "degraded": degraded,
                "quality_summary": snapshot.quality_summary,
            },
        )

    @staticmethod
    def _release_facet(
        *,
        head: AssetReleaseHead | None,
        release: AssetRelease | None,
        snapshot: DatasetSnapshot | None,
        release_channel: ReleaseChannel,
    ) -> AssetHealthFacet:
        valid = (
            head is not None
            and release is not None
            and snapshot is not None
            and head.asset_release_id == release.id
            and head.snapshot_id == snapshot.id
            and head.generation == release.generation
            and release.channel is release_channel
            and not (release_channel is ReleaseChannel.PRODUCTION and snapshot.degraded)
        )
        return AssetHealthFacet(
            code="release",
            status=(AssetHealthStatus.HEALTHY if valid else AssetHealthStatus.UNHEALTHY),
            summary=(
                "目标用途发布头闭合到有效 Release/Snapshot。"
                if valid
                else "目标用途发布头缺失、漂移或引用了 production 不允许的降级版本。"
            ),
            evidence={
                "channel": release_channel.value,
                "release_id": None if release is None else release.id,
                "snapshot_id": None if snapshot is None else snapshot.id,
            },
        )

    @staticmethod
    def _pipeline_facet(*, runs: tuple[DataRun, ...]) -> AssetHealthFacet:
        if not runs:
            return AssetHealthFacet(
                code="pipeline",
                status=AssetHealthStatus.UNKNOWN,
                summary="尚无运行事实。",
                evidence={"run_count": 0},
            )
        ordered = tuple(sorted(runs, key=lambda item: item.created_at, reverse=True))
        failure_statuses = {
            RunStatus.FAILED,
            RunStatus.QUALITY_BLOCKED,
        }
        consecutive_failures = 0
        for run in ordered:
            if run.status not in failure_statuses:
                break
            consecutive_failures += 1
        latest = ordered[0]
        if consecutive_failures >= 2:
            status = AssetHealthStatus.UNHEALTHY
            summary = "Pipeline 最近发生连续失败或质量阻断。"
        elif latest.status in failure_statuses | {RunStatus.CANCELLED}:
            status = AssetHealthStatus.DEGRADED
            summary = "Pipeline 最近一次运行未成功。"
        elif latest.status is RunStatus.SUCCEEDED:
            status = AssetHealthStatus.HEALTHY
            summary = "Pipeline 最近一次运行成功。"
        else:
            status = AssetHealthStatus.DEGRADED
            summary = "Pipeline 当前存在排队或执行中的工作。"
        return AssetHealthFacet(
            code="pipeline",
            status=status,
            summary=summary,
            evidence={
                "latest_run_id": latest.id,
                "latest_status": latest.status.value,
                "consecutive_failures": consecutive_failures,
            },
        )


@dataclass(frozen=True, slots=True)
class FitnessEvaluationRequest:
    asset_key: AssetKey
    purpose: Purpose
    required_scope: DataScope
    decision_time: datetime
    requested_semantics: Mapping[str, object]
    release_id: str | None = None
    snapshot_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("fitness_request.asset_key 必须是 AssetKey。")
        if not isinstance(self.purpose, Purpose):
            raise TypeError("fitness_request.purpose 必须是 Purpose。")
        if not isinstance(self.required_scope, DataScope):
            raise TypeError("fitness_request.required_scope 必须是 DataScope。")
        _validate_aware(self.decision_time, field_name="fitness_request.decision_time")
        semantics = freeze_non_secret_json(
            self.requested_semantics,
            field="fitness_request.requested_semantics",
        )
        if not semantics:
            raise ValueError("fitness_request.requested_semantics 不能为空。")
        object.__setattr__(self, "requested_semantics", semantics)
        if self.release_id is not None and self.snapshot_id is not None:
            raise ValueError("fitness_request 不能同时指定 release_id 和 snapshot_id。")


class FitnessEvaluator(Protocol):
    def evaluate(self, request: FitnessEvaluationRequest) -> FitnessEvaluation: ...


class CandidateSnapshotFitnessEvaluator:
    """在发布前直接评估候选 Snapshot，不依赖尚未存在的 Release。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock or (lambda: datetime.now(UTC))

    def evaluate(self, request: FitnessEvaluationRequest) -> FitnessEvaluation:
        if request.snapshot_id is None or request.release_id is not None:
            raise FitnessError("候选 Snapshot 评估必须且只能指定 snapshot_id。")
        required_channel = (
            ReleaseChannel.PRODUCTION
            if request.purpose in _PRODUCTION_PURPOSES
            else ReleaseChannel.RESEARCH
        )
        with self._uow_factory() as uow:
            asset = uow.data_assets.get_by_key(request.asset_key)
            snapshot = uow.dataset_snapshots.get(request.snapshot_id)
            contract = (
                None
                if asset is None or snapshot is None
                else uow.data_contracts.get_revision(
                    request.asset_key,
                    ContractVersion(snapshot.data_contract_version),
                )
            )
        if asset is None:
            raise FitnessError("DataAsset 不存在。")
        if snapshot is None or snapshot.data_asset_id != asset.id:
            raise FitnessError("候选 DatasetSnapshot 不存在或不属于目标资产。")
        if contract is None or contract.id != snapshot.data_contract_id:
            raise FitnessError("候选 DatasetSnapshot 的 DataContract revision 不存在。")

        findings: list[FitnessFinding] = []

        def add(
            code: str,
            severity: FitnessFindingSeverity,
            message: str,
            evidence: Mapping[str, object] | None = None,
        ) -> None:
            findings.append(
                FitnessFinding(
                    code=code,
                    severity=severity,
                    message=message,
                    evidence=evidence or {},
                )
            )

        purposes = contract.access_policy.get("purposes")
        if isinstance(purposes, tuple) and request.purpose.value not in purposes:
            add(
                "purpose_not_allowed",
                FitnessFindingSeverity.ERROR,
                "DataContract access_policy 不允许当前用途。",
            )
        if not scope_within(request.required_scope, snapshot.coverage):
            add(
                "scope_not_covered",
                FitnessFindingSeverity.ERROR,
                "DatasetSnapshot 不完整覆盖请求范围。",
            )
        mismatched_semantics = {
            key
            for key, value in request.requested_semantics.items()
            if key not in contract.normalization_semantics
            or contract.normalization_semantics[key] != value
        }
        if mismatched_semantics:
            add(
                "semantics_not_supported",
                FitnessFindingSeverity.ERROR,
                "DataContract 不支持请求的数据语义。",
                {"keys": sorted(mismatched_semantics)},
            )
        if snapshot.quality_summary.get("blocked") is not False:
            add(
                "quality_not_explicitly_passed",
                FitnessFindingSeverity.ERROR,
                "Snapshot 缺少 blocked=false 的明确质量结论。",
            )
        if snapshot.degraded:
            add(
                "snapshot_degraded",
                (
                    FitnessFindingSeverity.ERROR
                    if required_channel is ReleaseChannel.PRODUCTION
                    else FitnessFindingSeverity.WARNING
                ),
                "DatasetSnapshot 带有降级或 fallback 证据。",
                {"reasons": snapshot.degradation_reasons},
            )

        if any(item.severity is FitnessFindingSeverity.ERROR for item in findings):
            decision = FitnessDecision.BLOCKED
        elif findings:
            decision = FitnessDecision.REVIEW
        else:
            decision = FitnessDecision.ALLOWED
        evaluated_at = self._clock()
        _validate_aware(evaluated_at, field_name="fitness.evaluated_at")
        manifest_hash = snapshot.manifest_hash
        if manifest_hash is None:
            raise FitnessError("DatasetSnapshot 缺少 manifest_hash。")
        return FitnessEvaluation(
            data_asset_id=asset.id,
            purpose=request.purpose,
            required_scope=request.required_scope,
            decision_time=request.decision_time,
            requested_semantics=request.requested_semantics,
            decision=decision,
            findings=tuple(findings),
            snapshot_id=snapshot.id,
            release_id=None,
            release_channel=required_channel,
            release_generation=None,
            manifest_hash=manifest_hash,
            degraded=snapshot.degraded,
            evaluated_at=evaluated_at,
        )


class ContextualFitnessEvaluator:
    """每次按真实 purpose/scope/decision_time/semantics 重新评估。"""

    def __init__(
        self,
        *,
        resolver: SnapshotResolver,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._resolver = resolver
        self._clock = clock or (lambda: datetime.now(UTC))

    def evaluate(self, request: FitnessEvaluationRequest) -> FitnessEvaluation:
        required_channel = (
            ReleaseChannel.PRODUCTION
            if request.purpose in _PRODUCTION_PURPOSES
            else ReleaseChannel.RESEARCH
        )
        selector = (
            SnapshotSelector(
                asset_key=request.asset_key,
                release_id=request.release_id,
            )
            if request.release_id is not None
            else SnapshotSelector(
                asset_key=request.asset_key,
                snapshot_id=request.snapshot_id,
                channel=required_channel,
            )
        )
        try:
            resolved = self._resolver.resolve(
                selector,
                decision_time=request.decision_time,
            )
        except SnapshotResolutionError as error:
            raise FitnessError("无法为适用性评估解析固定 Snapshot。") from error
        findings = self._findings(
            request=request,
            resolved=resolved,
            required_channel=required_channel,
        )
        if any(item.severity is FitnessFindingSeverity.ERROR for item in findings):
            decision = FitnessDecision.BLOCKED
        elif findings:
            decision = FitnessDecision.REVIEW
        else:
            decision = FitnessDecision.ALLOWED
        evaluated_at = self._clock()
        _validate_aware(evaluated_at, field_name="fitness.evaluated_at")
        manifest_hash = resolved.snapshot.manifest_hash
        if manifest_hash is None:
            raise FitnessError("DatasetSnapshot 缺少 manifest_hash。")
        return FitnessEvaluation(
            data_asset_id=resolved.asset.id,
            purpose=request.purpose,
            required_scope=request.required_scope,
            decision_time=request.decision_time,
            requested_semantics=request.requested_semantics,
            decision=decision,
            findings=findings,
            snapshot_id=resolved.snapshot.id,
            release_id=resolved.release.id,
            release_channel=resolved.release.channel,
            release_generation=resolved.release.generation,
            manifest_hash=manifest_hash,
            degraded=resolved.snapshot.degraded,
            evaluated_at=evaluated_at,
        )

    @staticmethod
    def _findings(
        *,
        request: FitnessEvaluationRequest,
        resolved: ResolvedSnapshot,
        required_channel: ReleaseChannel,
    ) -> tuple[FitnessFinding, ...]:
        findings: list[FitnessFinding] = []

        def add(
            code: str,
            severity: FitnessFindingSeverity,
            message: str,
            evidence: Mapping[str, object] | None = None,
        ) -> None:
            findings.append(
                FitnessFinding(
                    code=code,
                    severity=severity,
                    message=message,
                    evidence=evidence or {},
                )
            )

        if resolved.release.channel is not required_channel:
            add(
                "release_channel_mismatch",
                FitnessFindingSeverity.ERROR,
                "用途要求的 Release channel 与实际解析结果不一致。",
                {
                    "required": required_channel.value,
                    "actual": resolved.release.channel.value,
                },
            )
        purposes = resolved.contract.access_policy.get("purposes")
        if isinstance(purposes, tuple) and request.purpose.value not in purposes:
            add(
                "purpose_not_allowed",
                FitnessFindingSeverity.ERROR,
                "DataContract access_policy 不允许当前用途。",
            )
        if not scope_within(request.required_scope, resolved.snapshot.coverage):
            add(
                "scope_not_covered",
                FitnessFindingSeverity.ERROR,
                "DatasetSnapshot 不完整覆盖请求范围。",
            )
        mismatched_semantics = {
            key
            for key, value in request.requested_semantics.items()
            if key not in resolved.contract.normalization_semantics
            or resolved.contract.normalization_semantics[key] != value
        }
        if mismatched_semantics:
            add(
                "semantics_not_supported",
                FitnessFindingSeverity.ERROR,
                "DataContract 不支持请求的数据语义。",
                {"keys": sorted(mismatched_semantics)},
            )
        quality_blocked = resolved.snapshot.quality_summary.get("blocked") is True
        release_blocked = resolved.release.fitness_evidence.get(
            "blocked"
        ) is True or resolved.release.fitness_evidence.get("decision") in {"deny", "blocked"}
        if quality_blocked or release_blocked:
            add(
                "quality_blocked",
                FitnessFindingSeverity.ERROR,
                "Snapshot 或 Release 的质量/适用性证据已阻断。",
            )
        if resolved.snapshot.degraded:
            add(
                "snapshot_degraded",
                (
                    FitnessFindingSeverity.ERROR
                    if required_channel is ReleaseChannel.PRODUCTION
                    else FitnessFindingSeverity.WARNING
                ),
                "DatasetSnapshot 带有降级或 fallback 证据。",
                {"reasons": resolved.snapshot.degradation_reasons},
            )
        return tuple(findings)


class ProductionDataGate(Protocol):
    def require(self, evaluation: FitnessEvaluation) -> FitnessEvaluation: ...


class StrictProductionDataGate:
    """交易级调用方只接受明确 allowed 的 production 非降级评估。"""

    def require(self, evaluation: FitnessEvaluation) -> FitnessEvaluation:
        if not isinstance(evaluation, FitnessEvaluation):
            raise TypeError("evaluation 必须是 FitnessEvaluation。")
        if (
            evaluation.release_channel is not ReleaseChannel.PRODUCTION
            or evaluation.degraded
            or evaluation.decision is not FitnessDecision.ALLOWED
            or evaluation.purpose not in _PRODUCTION_PURPOSES
        ):
            raise ProductionDataBlockedError(
                "ProductionDataGate 只接受 production、非降级且明确 allowed 的评估。"
            )
        return evaluation
