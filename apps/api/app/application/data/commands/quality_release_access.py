"""质量、Snapshot、Fitness 与 Release 的 HTTP 无关应用命令/查询边界。"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol, cast
from uuid import uuid4

from app.application.data.catalog_access import (
    CatalogPage,
    CatalogPageRequest,
    CatalogPrincipal,
)
from app.application.data.commands.snapshot_release import (
    AssetReleasePublisher,
    PublishAssetReleaseRequest,
    ReleaseGenerationConflictError,
    ReleaseIdempotencyConflictError,
    ReleaseQualityBlockedError,
    SnapshotContextError,
)
from app.application.data.fitness import (
    CandidateSnapshotFitnessEvaluator,
    FitnessError,
    FitnessEvaluationRequest,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    AssetCheckResult,
    AssetKey,
    AssetRelease,
    DataAsset,
    DataScope,
    DatasetSnapshot,
    FitnessEvaluation,
    PartitionKey,
    Purpose,
    QualityIssue,
    QualityIssueStatus,
    ReleaseChannel,
    TimeRange,
    to_canonical_value,
)

_VIEW_ROLES = frozenset({"viewer", "researcher", "operator", "trader", "admin"})
_QUALITY_WRITE_ROLES = frozenset({"operator", "admin"})
_RELEASE_WRITE_ROLES = frozenset({"operator", "admin"})
_ADMIN_ROLES = frozenset({"admin"})
_FITNESS_MAX_AGE = timedelta(minutes=15)


class DataPublicationAccessError(RuntimeError):
    """质量与发布访问边界的稳定错误基类。"""


class DataPublicationNotFoundError(DataPublicationAccessError):
    """请求资源不存在。"""


class DataPublicationPermissionDeniedError(DataPublicationAccessError):
    """主体没有执行目标操作的权限。"""


class DataPublicationValidationError(DataPublicationAccessError):
    """请求参数或游标无效。"""


class DataPublicationConcurrencyError(DataPublicationAccessError):
    """乐观锁或发布代次发生并发冲突。"""


class DataPublicationBlockedError(DataPublicationAccessError):
    """质量或 Fitness 门禁拒绝发布。"""


class DataPublicationServiceUnavailableError(DataPublicationAccessError):
    """持久化或发布能力暂不可用。"""


@dataclass(frozen=True, slots=True)
class AssetCheckResultRead:
    id: str
    asset_check_definition_id: str
    quality_policy_version_id: str
    data_asset_id: str
    data_contract_id: str
    run_id: str
    asset_materialization_id: str
    partition_key: Mapping[str, str] | None
    status: str
    severity: str
    metrics: Mapping[str, object]
    findings: tuple[Mapping[str, object], ...]
    evidence_refs: tuple[Mapping[str, object], ...]
    result_message: str | None
    started_at: datetime
    completed_at: datetime
    result_hash: str


@dataclass(frozen=True, slots=True)
class QualityIssueRead:
    id: str
    data_asset_id: str
    data_contract_id: str
    result_ids: tuple[str, ...]
    status: str
    title: str
    description: str
    owner: str | None
    resolution: str | None
    approved_by: str | None
    applicable_purposes: tuple[str, ...]
    waiver_expires_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    waived_at: datetime | None
    lock_version: int
    allowed_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DatasetSnapshotRead:
    id: str
    data_asset_id: str
    data_contract_id: str
    data_contract_version: int
    materialization_definition_id: str
    asset_materialization_id: str
    created_by_run_id: str
    coverage: Mapping[str, object]
    row_count: int
    byte_count: int
    file_count: int
    schema_hash: str
    quality_summary: Mapping[str, object]
    degraded: bool
    degradation_reasons: tuple[str, ...]
    as_of: datetime
    manifest_hash: str
    created_at: datetime
    allowed_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FitnessFindingRead:
    code: str
    severity: str
    message: str
    evidence: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class FitnessEvaluationRead:
    data_asset_id: str
    purpose: str
    required_scope: Mapping[str, object]
    decision_time: datetime
    requested_semantics: Mapping[str, object]
    decision: str
    findings: tuple[FitnessFindingRead, ...]
    snapshot_id: str
    release_id: str | None
    release_channel: str
    release_generation: int | None
    manifest_hash: str
    degraded: bool
    evaluated_at: datetime
    evaluation_hash: str


@dataclass(frozen=True, slots=True)
class AssetReleaseRead:
    id: str
    data_asset_id: str
    snapshot_id: str
    channel: str
    generation: int
    previous_release_id: str | None
    previous_generation: int | None
    publication_reason: str
    fitness_evidence: Mapping[str, object]
    requested_by: str
    approved_by: str
    published_by: str
    published_at: datetime


@dataclass(frozen=True, slots=True)
class QualityIssueDispositionRequest:
    action: Literal["acknowledge", "resolve", "waive", "reopen"]
    expected_lock_version: int
    resolution: str | None = None
    applicable_purposes: tuple[str, ...] = ()
    waiver_expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FitnessContextRequest:
    snapshot_id: str
    purpose: str
    scope_start: datetime
    scope_end: datetime
    partitions: tuple[Mapping[str, str], ...]
    entity_ids: tuple[str, ...]
    decision_time: datetime
    requested_semantics: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class PublishReleaseCommand:
    release_id: str | None
    channel: str
    expected_generation: int
    expected_lock_version: int
    publication_reason: str
    confirmation: str | None
    fitness: FitnessContextRequest | None
    expected_fitness_evaluation_hash: str | None
    fitness_evaluated_at: datetime | None


@dataclass(frozen=True, slots=True)
class PublishReleaseRead:
    release: AssetReleaseRead
    head_generation: int
    head_lock_version: int
    idempotent_replay: bool


class DataPublicationService:
    def __init__(
        self,
        uow_factory: DataPlatformUnitOfWorkFactory,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._publisher = AssetReleasePublisher(
            uow_factory=uow_factory,
            clock=self._clock,
        )

    def list_check_results(
        self,
        asset_key: str,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        status: str | None = None,
        severity: str | None = None,
        run_id: str | None = None,
    ) -> CatalogPage[AssetCheckResultRead]:
        self._require(principal, _VIEW_ROLES, "查看资产检查结果")
        if status not in {None, "passed", "failed", "error", "skipped"}:
            raise DataPublicationValidationError("无效的检查结果 status。")
        if severity not in {None, "info", "warning", "error", "critical"}:
            raise DataPublicationValidationError("无效的检查结果 severity。")
        asset = self._asset(asset_key)
        filters = {
            "resource": "check_results",
            "asset_key": asset_key,
            "status": status,
            "severity": severity,
            "run_id": run_id,
        }
        before_at, before_id = _decode_cursor(page.cursor, filters)
        with self._uow_factory() as uow:
            rows = tuple(
                uow.asset_check_results.list_page(
                    data_asset_id=asset.id,
                    status=status,
                    severity=severity,
                    run_id=run_id,
                    before_completed_at=before_at,
                    before_id=before_id,
                    limit=page.limit + 1,
                )
            )
            total = uow.asset_check_results.count_filtered(
                data_asset_id=asset.id,
                status=status,
                severity=severity,
                run_id=run_id,
            )
        result = _page(
            rows,
            page.limit,
            filters,
            _check_result_read,
            lambda row: row.completed_at,
        )
        return CatalogPage(result.items, total, result.next_cursor)

    def list_quality_issues(
        self,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        asset_key: str | None = None,
        status: str | None = None,
        owner: str | None = None,
    ) -> CatalogPage[QualityIssueRead]:
        self._require(principal, _VIEW_ROLES, "查看质量异常")
        if status not in {None, *(item.value for item in QualityIssueStatus)}:
            raise DataPublicationValidationError("无效的质量异常 status。")
        asset_id = None if asset_key is None else self._asset(asset_key).id
        filters = {
            "resource": "quality_issues",
            "asset_key": asset_key,
            "status": status,
            "owner": owner,
        }
        before_at, before_id = _decode_cursor(page.cursor, filters)
        with self._uow_factory() as uow:
            rows = tuple(
                uow.quality_issues.list_page(
                    data_asset_id=asset_id,
                    status=status,
                    owner=owner,
                    before_updated_at=before_at,
                    before_id=before_id,
                    limit=page.limit + 1,
                )
            )
            total = uow.quality_issues.count_filtered(
                data_asset_id=asset_id,
                status=status,
                owner=owner,
            )
        page_result = _page(
            rows,
            page.limit,
            filters,
            lambda issue: self._quality_issue_read(issue, principal),
            lambda row: row.updated_at,
        )
        return CatalogPage(page_result.items, total, page_result.next_cursor)

    def get_quality_issue(
        self,
        issue_id: str,
        principal: CatalogPrincipal,
    ) -> QualityIssueRead:
        self._require(principal, _VIEW_ROLES, "查看质量异常")
        with self._uow_factory() as uow:
            issue = uow.quality_issues.get(issue_id)
        if issue is None:
            raise DataPublicationNotFoundError("QualityIssue 不存在。")
        return self._quality_issue_read(issue, principal)

    def dispose_quality_issue(
        self,
        issue_id: str,
        request: QualityIssueDispositionRequest,
        principal: CatalogPrincipal,
    ) -> QualityIssueRead:
        self._require(principal, _QUALITY_WRITE_ROLES, "处置质量异常")
        if request.expected_lock_version < 1:
            raise DataPublicationValidationError("expected_lock_version 必须为正整数。")
        occurred_at = self._clock()
        try:
            with self._uow_factory() as uow:
                issue = uow.quality_issues.get(issue_id)
                if issue is None:
                    raise DataPublicationNotFoundError("QualityIssue 不存在。")
                if request.action == "acknowledge":
                    updated = issue.acknowledge(
                        owner=principal.subject,
                        occurred_at=occurred_at,
                    )
                elif request.action == "resolve":
                    if not request.resolution:
                        raise DataPublicationValidationError("resolve 必须提供 resolution。")
                    updated = issue.resolve(
                        owner=principal.subject,
                        resolution=request.resolution,
                        occurred_at=occurred_at,
                    )
                elif request.action == "waive":
                    self._require(principal, _ADMIN_ROLES, "批准质量豁免")
                    if issue.created_by == principal.subject:
                        raise DataPublicationPermissionDeniedError(
                            "质量豁免批准人不能是异常创建人。"
                        )
                    if (
                        not request.resolution
                        or not request.applicable_purposes
                        or request.waiver_expires_at is None
                    ):
                        raise DataPublicationValidationError(
                            "waive 必须提供 resolution、applicable_purposes 和有效期。"
                        )
                    try:
                        purposes = tuple(Purpose(value) for value in request.applicable_purposes)
                    except ValueError as error:
                        raise DataPublicationValidationError("无效的适用用途。") from error
                    updated = issue.waive(
                        owner=principal.subject,
                        resolution=request.resolution,
                        approved_by=principal.subject,
                        applicable_purposes=purposes,
                        waiver_expires_at=request.waiver_expires_at,
                        occurred_at=occurred_at,
                    )
                else:
                    updated = issue.reopen(occurred_at=occurred_at)
                if not uow.quality_issues.update(
                    updated,
                    expected_lock_version=request.expected_lock_version,
                ):
                    raise DataPublicationConcurrencyError(
                        "QualityIssue lock_version 已变化。"
                    )
                uow.commit()
        except DataPublicationAccessError:
            raise
        except ValueError as error:
            raise DataPublicationValidationError(str(error)) from error
        except DataConcurrencyError as error:
            raise DataPublicationConcurrencyError(
                "QualityIssue lock_version 已变化。"
            ) from error
        except DataPersistenceError as error:
            raise DataPublicationServiceUnavailableError(
                "质量异常处置暂时不可用。"
            ) from error
        return self._quality_issue_read(updated, principal)

    def list_snapshots(
        self,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        asset_key: str | None = None,
        degraded: bool | None = None,
    ) -> CatalogPage[DatasetSnapshotRead]:
        self._require(principal, _VIEW_ROLES, "查看 DatasetSnapshot")
        asset_id = None if asset_key is None else self._asset(asset_key).id
        filters = {
            "resource": "snapshots",
            "asset_key": asset_key,
            "degraded": degraded,
        }
        before_at, before_id = _decode_cursor(page.cursor, filters)
        with self._uow_factory() as uow:
            rows = tuple(
                uow.dataset_snapshots.list_page(
                    data_asset_id=asset_id,
                    degraded=degraded,
                    before_created_at=before_at,
                    before_id=before_id,
                    limit=page.limit + 1,
                )
            )
            total = uow.dataset_snapshots.count_filtered(
                data_asset_id=asset_id,
                degraded=degraded,
            )
        result = _page(
            rows,
            page.limit,
            filters,
            lambda snapshot: self._snapshot_read(snapshot, principal),
            lambda row: row.created_at,
        )
        return CatalogPage(result.items, total, result.next_cursor)

    def get_snapshot(
        self,
        snapshot_id: str,
        principal: CatalogPrincipal,
    ) -> DatasetSnapshotRead:
        self._require(principal, _VIEW_ROLES, "查看 DatasetSnapshot")
        with self._uow_factory() as uow:
            snapshot = uow.dataset_snapshots.get(snapshot_id)
        if snapshot is None:
            raise DataPublicationNotFoundError("DatasetSnapshot 不存在。")
        return self._snapshot_read(snapshot, principal)

    def evaluate_fitness(
        self,
        asset_key: str,
        request: FitnessContextRequest,
        principal: CatalogPrincipal,
        *,
        evaluated_at: datetime | None = None,
    ) -> FitnessEvaluationRead:
        self._require(principal, _VIEW_ROLES, "评估数据适用性")
        evaluation = self._evaluate(
            asset_key,
            request,
            evaluated_at=evaluated_at or self._clock(),
        )
        return _fitness_read(evaluation)

    def list_releases(
        self,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        asset_key: str | None = None,
        channel: str | None = None,
    ) -> CatalogPage[AssetReleaseRead]:
        self._require(principal, _VIEW_ROLES, "查看 AssetRelease")
        asset_id = None if asset_key is None else self._asset(asset_key).id
        try:
            release_channel = None if channel is None else ReleaseChannel(channel)
        except ValueError as error:
            raise DataPublicationValidationError("无效的 Release channel。") from error
        filters = {
            "resource": "releases",
            "asset_key": asset_key,
            "channel": channel,
        }
        before_at, before_id = _decode_cursor(page.cursor, filters)
        with self._uow_factory() as uow:
            rows = tuple(
                uow.asset_releases.list_page(
                    data_asset_id=asset_id,
                    channel=release_channel,
                    before_published_at=before_at,
                    before_id=before_id,
                    limit=page.limit + 1,
                )
            )
            total = uow.asset_releases.count_filtered(
                data_asset_id=asset_id,
                channel=release_channel,
            )
        result = _page(
            rows,
            page.limit,
            filters,
            _release_read,
            lambda row: row.published_at,
        )
        return CatalogPage(result.items, total, result.next_cursor)

    def publish_release(
        self,
        snapshot_id: str,
        command: PublishReleaseCommand,
        principal: CatalogPrincipal,
    ) -> PublishReleaseRead:
        self._require(principal, _RELEASE_WRITE_ROLES, "发布 AssetRelease")
        try:
            channel = ReleaseChannel(command.channel)
        except ValueError as error:
            raise DataPublicationValidationError("无效的 Release channel。") from error
        evaluation: FitnessEvaluation | None = None
        confirmed = command.confirmation == "publish_production"
        if channel is ReleaseChannel.PRODUCTION:
            self._require(principal, _ADMIN_ROLES, "发布 production AssetRelease")
            if not confirmed:
                raise DataPublicationValidationError(
                    "production 发布必须明确确认 publish_production。"
                )
            if (
                command.fitness is None
                or command.expected_fitness_evaluation_hash is None
                or command.fitness_evaluated_at is None
            ):
                raise DataPublicationValidationError(
                    "production 发布必须携带完整的 FitnessEvaluation 证据。"
                )
            now = self._clock()
            if not (
                command.fitness.decision_time
                <= command.fitness_evaluated_at
                <= now
            ) or now - command.fitness_evaluated_at > _FITNESS_MAX_AGE:
                raise DataPublicationValidationError(
                    "FitnessEvaluation 已过期、来自未来或早于决策时点。"
                )
            evaluation = self._evaluate(
                self._asset_key_for_snapshot(snapshot_id),
                command.fitness,
                evaluated_at=command.fitness_evaluated_at,
            )
            if (
                evaluation.snapshot_id != snapshot_id
                or evaluation.evaluation_hash is None
                or evaluation.evaluation_hash.value
                != command.expected_fitness_evaluation_hash
            ):
                raise DataPublicationBlockedError(
                    "FitnessEvaluation 已失效或与候选 Snapshot 不一致。"
                )
        elif command.confirmation is not None:
            raise DataPublicationValidationError(
                "research 发布不接受 production confirmation。"
            )
        try:
            result = self._publisher.publish(
                PublishAssetReleaseRequest(
                    release_id=command.release_id or str(uuid4()),
                    snapshot_id=snapshot_id,
                    channel=channel,
                    expected_generation=command.expected_generation,
                    expected_lock_version=command.expected_lock_version,
                    publication_reason=command.publication_reason,
                    requested_by=principal.subject,
                    approved_by=principal.subject,
                    published_by=principal.subject,
                    request_evidence={"source": "data_platform_api"},
                    fitness_evaluation=evaluation,
                    production_confirmed=confirmed,
                )
            )
        except (ReleaseGenerationConflictError, ReleaseIdempotencyConflictError) as error:
            raise DataPublicationConcurrencyError(str(error)) from error
        except ReleaseQualityBlockedError as error:
            raise DataPublicationBlockedError(str(error)) from error
        except SnapshotContextError as error:
            raise DataPublicationNotFoundError(str(error)) from error
        except (TypeError, ValueError) as error:
            raise DataPublicationValidationError(str(error)) from error
        except (DataPersistenceError, DataConcurrencyError) as error:
            raise DataPublicationServiceUnavailableError("Release 发布暂时不可用。") from error
        return PublishReleaseRead(
            release=_release_read(result.release),
            head_generation=result.head.generation,
            head_lock_version=result.head.lock_version,
            idempotent_replay=result.idempotent_replay,
        )

    def _evaluate(
        self,
        asset_key: str,
        request: FitnessContextRequest,
        *,
        evaluated_at: datetime,
    ) -> FitnessEvaluation:
        try:
            purpose = Purpose(request.purpose)
            scope = DataScope(
                time_range=TimeRange(request.scope_start, request.scope_end),
                partitions=tuple(PartitionKey(item) for item in request.partitions),
                entity_ids=request.entity_ids,
            )
            return CandidateSnapshotFitnessEvaluator(
                uow_factory=self._uow_factory,
                clock=lambda: evaluated_at,
            ).evaluate(
                FitnessEvaluationRequest(
                    asset_key=AssetKey(asset_key),
                    purpose=purpose,
                    required_scope=scope,
                    decision_time=request.decision_time,
                    requested_semantics=request.requested_semantics,
                    snapshot_id=request.snapshot_id,
                )
            )
        except (FitnessError, TypeError, ValueError) as error:
            raise DataPublicationValidationError(str(error)) from error

    def _asset(self, asset_key: str) -> DataAsset:
        try:
            key = AssetKey(asset_key)
        except (TypeError, ValueError) as error:
            raise DataPublicationValidationError("无效的 asset_key。") from error
        with self._uow_factory() as uow:
            asset = uow.data_assets.get_by_key(key)
        if asset is None:
            raise DataPublicationNotFoundError("DataAsset 不存在。")
        return asset

    def _asset_key_for_snapshot(self, snapshot_id: str) -> str:
        with self._uow_factory() as uow:
            snapshot = uow.dataset_snapshots.get(snapshot_id)
            asset = (
                None
                if snapshot is None
                else uow.data_assets.get(snapshot.data_asset_id)
            )
        if snapshot is None or asset is None:
            raise DataPublicationNotFoundError("DatasetSnapshot 或 DataAsset 不存在。")
        return asset.asset_key.value

    @staticmethod
    def _quality_issue_read(
        issue: QualityIssue,
        principal: CatalogPrincipal,
    ) -> QualityIssueRead:
        actions: list[str] = []
        if principal.roles & _QUALITY_WRITE_ROLES:
            if issue.status is QualityIssueStatus.OPEN:
                actions.extend(("acknowledge", "resolve"))
            elif issue.status is QualityIssueStatus.ACKNOWLEDGED:
                actions.append("resolve")
            elif issue.status in {QualityIssueStatus.RESOLVED, QualityIssueStatus.WAIVED}:
                actions.append("reopen")
        if (
            principal.roles & _ADMIN_ROLES
            and issue.status in {QualityIssueStatus.OPEN, QualityIssueStatus.ACKNOWLEDGED}
            and issue.created_by != principal.subject
        ):
            actions.append("waive")
        return QualityIssueRead(
            id=issue.id,
            data_asset_id=issue.data_asset_id,
            data_contract_id=issue.data_contract_id,
            result_ids=issue.result_ids,
            status=issue.status.value,
            title=issue.title,
            description=issue.description,
            owner=issue.owner,
            resolution=issue.resolution,
            approved_by=issue.approved_by,
            applicable_purposes=tuple(item.value for item in issue.applicable_purposes),
            waiver_expires_at=issue.waiver_expires_at,
            created_by=issue.created_by,
            created_at=issue.created_at,
            updated_at=issue.updated_at,
            acknowledged_at=issue.acknowledged_at,
            resolved_at=issue.resolved_at,
            waived_at=issue.waived_at,
            lock_version=issue.lock_version,
            allowed_actions=tuple(actions),
        )

    @staticmethod
    def _snapshot_read(
        snapshot: DatasetSnapshot,
        principal: CatalogPrincipal,
    ) -> DatasetSnapshotRead:
        actions = (
            ("publish_research", "publish_production")
            if principal.roles & _ADMIN_ROLES
            else ("publish_research",)
            if principal.roles & _RELEASE_WRITE_ROLES
            else ()
        )
        assert snapshot.manifest_hash is not None
        return DatasetSnapshotRead(
            id=snapshot.id,
            data_asset_id=snapshot.data_asset_id,
            data_contract_id=snapshot.data_contract_id,
            data_contract_version=snapshot.data_contract_version,
            materialization_definition_id=snapshot.materialization_definition_id,
            asset_materialization_id=snapshot.asset_materialization_id,
            created_by_run_id=snapshot.created_by_run_id,
            coverage=cast(
                Mapping[str, object],
                to_canonical_value(snapshot.coverage),
            ),
            row_count=snapshot.row_count,
            byte_count=snapshot.byte_count,
            file_count=snapshot.file_count,
            schema_hash=snapshot.schema_hash.value,
            quality_summary=snapshot.quality_summary,
            degraded=snapshot.degraded,
            degradation_reasons=snapshot.degradation_reasons,
            as_of=snapshot.as_of,
            manifest_hash=snapshot.manifest_hash.value,
            created_at=snapshot.created_at,
            allowed_actions=actions,
        )

    @staticmethod
    def _require(
        principal: CatalogPrincipal,
        allowed_roles: frozenset[str],
        action: str,
    ) -> None:
        if not principal.roles & allowed_roles:
            raise DataPublicationPermissionDeniedError(f"无权{action}。")


def _check_result_read(result: AssetCheckResult) -> AssetCheckResultRead:
    assert result.result_hash is not None
    return AssetCheckResultRead(
        id=result.id,
        asset_check_definition_id=result.asset_check_definition_id,
        quality_policy_version_id=result.quality_policy_version_id,
        data_asset_id=result.data_asset_id,
        data_contract_id=result.data_contract_id,
        run_id=result.run_id,
        asset_materialization_id=result.asset_materialization_id,
        partition_key=(
            None
            if result.partition_key is None
            else result.partition_key.to_canonical_value()
        ),
        status=result.status.value,
        severity=result.severity.value,
        metrics=result.metrics,
        findings=tuple(
            cast(Mapping[str, object], to_canonical_value(item))
            for item in result.findings
        ),
        evidence_refs=tuple(
            cast(Mapping[str, object], to_canonical_value(item))
            for item in result.evidence_refs
        ),
        result_message=result.result_message,
        started_at=result.started_at,
        completed_at=result.completed_at,
        result_hash=result.result_hash.value,
    )


def _fitness_read(evaluation: FitnessEvaluation) -> FitnessEvaluationRead:
    assert evaluation.evaluation_hash is not None
    return FitnessEvaluationRead(
        data_asset_id=evaluation.data_asset_id,
        purpose=evaluation.purpose.value,
        required_scope=cast(
            Mapping[str, object],
            to_canonical_value(evaluation.required_scope),
        ),
        decision_time=evaluation.decision_time,
        requested_semantics=evaluation.requested_semantics,
        decision=evaluation.decision.value,
        findings=tuple(
            FitnessFindingRead(
                code=item.code,
                severity=item.severity.value,
                message=item.message,
                evidence=item.evidence,
            )
            for item in evaluation.findings
        ),
        snapshot_id=evaluation.snapshot_id,
        release_id=evaluation.release_id,
        release_channel=evaluation.release_channel.value,
        release_generation=evaluation.release_generation,
        manifest_hash=evaluation.manifest_hash.value,
        degraded=evaluation.degraded,
        evaluated_at=evaluation.evaluated_at,
        evaluation_hash=evaluation.evaluation_hash.value,
    )


def _release_read(release: AssetRelease) -> AssetReleaseRead:
    return AssetReleaseRead(
        id=release.id,
        data_asset_id=release.data_asset_id,
        snapshot_id=release.snapshot_id,
        channel=release.channel.value,
        generation=release.generation,
        previous_release_id=release.previous_release_id,
        previous_generation=release.previous_generation,
        publication_reason=release.publication_reason,
        fitness_evidence=cast(
            Mapping[str, object],
            to_canonical_value(release.fitness_evidence),
        ),
        requested_by=release.requested_by,
        approved_by=release.approved_by,
        published_by=release.published_by,
        published_at=release.published_at,
    )


def _filter_hash(filters: Mapping[str, object]) -> str:
    body = json.dumps(filters, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(body.encode()).hexdigest()


def _encode_cursor(
    occurred_at: datetime,
    resource_id: str,
    filters: Mapping[str, object],
) -> str:
    payload = {
        "v": 1,
        "at": occurred_at.isoformat(),
        "id": resource_id,
        "filter_hash": _filter_hash(filters),
    }
    return base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode()
    ).decode()


def _decode_cursor(
    cursor: str | None,
    filters: Mapping[str, object],
) -> tuple[datetime | None, str | None]:
    if cursor is None:
        return None, None
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        if (
            payload.get("v") != 1
            or payload.get("filter_hash") != _filter_hash(filters)
            or not isinstance(payload.get("id"), str)
        ):
            raise ValueError
        occurred_at = datetime.fromisoformat(payload["at"])
        if occurred_at.tzinfo is None:
            raise ValueError
        return occurred_at, payload["id"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise DataPublicationValidationError(
            "分页游标无效或与当前筛选条件不匹配。"
        ) from error


class _Identified(Protocol):
    @property
    def id(self) -> str: ...


def _page[DomainT: _Identified, ReadT](
    rows: tuple[DomainT, ...],
    limit: int,
    filters: Mapping[str, object],
    mapper: Callable[[DomainT], ReadT],
    occurred_at: Callable[[DomainT], datetime],
) -> CatalogPage[ReadT]:
    visible = rows[:limit]
    next_cursor = (
        None
        if len(rows) <= limit
        else _encode_cursor(
            occurred_at(visible[-1]),
            str(visible[-1].id),
            filters,
        )
    )
    return CatalogPage(
        items=tuple(mapper(item) for item in visible),
        total=0,
        next_cursor=next_cursor,
    )
