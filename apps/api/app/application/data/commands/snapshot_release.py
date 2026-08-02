"""确定性 DatasetSnapshot manifest 与追加式 AssetRelease 发布命令。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Protocol
from uuid import UUID

from app.application.data.fitness import (
    ProductionDataBlockedError,
    StrictProductionDataGate,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data.canonical import (
    ContentHash,
    canonical_json_bytes,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.materialization_facts import (
    AssetMaterialization,
    CanonicalInputKind,
    CanonicalPartition,
)
from app.domain.data.releases import (
    AssetRelease,
    AssetReleaseHead,
    DatasetSnapshot,
    SnapshotInputRef,
    validate_release_references,
    validate_snapshot_references,
)
from app.domain.data.runs import DataRun
from app.domain.data.scope import DataScope, ReleaseChannel, TimeRange
from app.domain.data.serving import FitnessEvaluation
from app.domain.data.state_machines import AssetMaterializationStatus


class SnapshotReleaseError(RuntimeError):
    """Snapshot/Release 应用命令的稳定错误基类。"""


class SnapshotContextError(SnapshotReleaseError):
    """Snapshot 输入事实不存在、未提交或相互矛盾。"""


class SnapshotStorageError(SnapshotReleaseError):
    """Snapshot manifest 暂存、校验或不可覆盖提交失败。"""


class SnapshotPersistenceError(SnapshotReleaseError):
    """manifest 已提交但 Snapshot 数据库事实尚不可见。"""


class ReleaseQualityBlockedError(SnapshotReleaseError):
    """Snapshot 未通过目标发布通道的质量门。"""


class ReleaseGenerationConflictError(SnapshotReleaseError):
    """发布头 generation 或 lock_version 已变化。"""


class ReleaseIdempotencyConflictError(SnapshotReleaseError):
    """相同 release_id 被用于不同发布意图。"""


@dataclass(frozen=True, slots=True)
class SnapshotManifestStageRequest:
    snapshot_id: str
    body: bytes = field(repr=False)
    expected_hash: ContentHash
    max_bytes: int


@dataclass(frozen=True, slots=True)
class StagedSnapshotManifest:
    staging_key: str
    object_key: str
    object_uri: str
    manifest_hash: ContentHash
    byte_size: int


@dataclass(frozen=True, slots=True)
class CommittedSnapshotManifest:
    object_key: str
    object_uri: str
    reused: bool


class SnapshotManifestStore(Protocol):
    """Snapshot manifest 先暂存，再按 canonical hash 不可覆盖提交。"""

    def stage(
        self,
        request: SnapshotManifestStageRequest,
    ) -> StagedSnapshotManifest: ...

    def commit(
        self,
        staged: StagedSnapshotManifest,
    ) -> CommittedSnapshotManifest: ...

    def abort(self, staging_key: str) -> None: ...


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


def _validate_non_negative_int(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} 必须是非负整数。")


@dataclass(frozen=True, slots=True)
class CreateDatasetSnapshotRequest:
    snapshot_id: str
    asset_materialization_id: str
    watermark_before: Mapping[str, object]
    watermark_after: Mapping[str, object]
    as_of: datetime
    creation_reason: str
    fallback_details: Mapping[str, object] = field(default_factory=dict)
    max_manifest_bytes: int = 4 * 1024 * 1024

    def __post_init__(self) -> None:
        _validate_uuid(self.snapshot_id, field_name="snapshot_id")
        _validate_uuid(
            self.asset_materialization_id,
            field_name="asset_materialization_id",
        )
        _validate_aware(self.as_of, field_name="as_of")
        if (
            not isinstance(self.creation_reason, str)
            or not self.creation_reason
            or self.creation_reason != self.creation_reason.strip()
            or len(self.creation_reason) > 96
        ):
            raise ValueError("creation_reason 必须是非空且不超过 96 字符的稳定原因码。")
        if (
            isinstance(self.max_manifest_bytes, bool)
            or not isinstance(self.max_manifest_bytes, int)
            or self.max_manifest_bytes < 1
        ):
            raise ValueError("max_manifest_bytes 必须是正整数。")
        object.__setattr__(
            self,
            "watermark_before",
            freeze_non_secret_json(
                self.watermark_before,
                field="snapshot_request.watermark_before",
            ),
        )
        object.__setattr__(
            self,
            "watermark_after",
            freeze_non_secret_json(
                self.watermark_after,
                field="snapshot_request.watermark_after",
            ),
        )
        object.__setattr__(
            self,
            "fallback_details",
            freeze_non_secret_json(
                self.fallback_details,
                field="snapshot_request.fallback_details",
            ),
        )


@dataclass(frozen=True, slots=True)
class CreateDatasetSnapshotResult:
    snapshot: DatasetSnapshot
    manifest: CommittedSnapshotManifest
    idempotent_replay: bool


@dataclass(frozen=True, slots=True)
class _SnapshotContext:
    run: DataRun
    materialization: AssetMaterialization
    partitions: tuple[CanonicalPartition, ...]
    input_snapshot_refs: tuple[SnapshotInputRef, ...]


class DatasetSnapshotCreator:
    """从数据库中的冻结事实构造并提交一个确定性 Snapshot。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        manifest_store: SnapshotManifestStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._manifest_store = manifest_store
        self._clock = clock or (lambda: datetime.now(UTC))

    def create(
        self,
        request: CreateDatasetSnapshotRequest,
    ) -> CreateDatasetSnapshotResult:
        replay = self._load_replay(request)
        if replay is not None:
            return replay

        context = self._resolve_context(request)
        created_at = self._clock()
        if created_at < request.as_of:
            raise SnapshotContextError("Snapshot created_at 不能早于 as_of。")
        snapshot = self._build_snapshot(
            request=request,
            context=context,
            created_at=created_at,
            manifest_uri="https://snapshot.pending/manifests/pending.json",
        )
        manifest_hash = snapshot.manifest_hash
        if manifest_hash is None:
            raise SnapshotContextError("DatasetSnapshot 未生成 manifest_hash。")
        body = canonical_json_bytes(snapshot.manifest_payload())
        staged: StagedSnapshotManifest | None = None
        try:
            staged = self._manifest_store.stage(
                SnapshotManifestStageRequest(
                    snapshot_id=request.snapshot_id,
                    body=body,
                    expected_hash=manifest_hash,
                    max_bytes=request.max_manifest_bytes,
                )
            )
            if staged.manifest_hash != manifest_hash or staged.byte_size != len(body):
                raise SnapshotStorageError(
                    "Snapshot manifest 暂存证据与 canonical payload 不一致。"
                )
            committed = self._manifest_store.commit(staged)
            snapshot = replace(snapshot, manifest_uri=committed.object_uri)
            self._persist(snapshot=snapshot, context=context)
            return CreateDatasetSnapshotResult(
                snapshot=snapshot,
                manifest=committed,
                idempotent_replay=False,
            )
        except SnapshotReleaseError:
            raise
        except (DataPersistenceError, OSError) as error:
            replay = self._load_replay(request)
            if replay is not None:
                return replay
            raise SnapshotPersistenceError(
                "Snapshot manifest 已安全保留，但数据库事实尚不可见；可用同一 snapshot_id 重试。"
            ) from error
        finally:
            if staged is not None:
                self._manifest_store.abort(staged.staging_key)

    def _resolve_context(
        self,
        request: CreateDatasetSnapshotRequest,
    ) -> _SnapshotContext:
        with self._uow_factory() as uow:
            materialization = uow.asset_materializations.get(request.asset_materialization_id)
            if materialization is None:
                raise SnapshotContextError("AssetMaterialization 不存在。")
            run = uow.data_runs.get(materialization.run_id)
            if run is None:
                raise SnapshotContextError("AssetMaterialization 引用的 DataRun 不存在。")
            partitions = tuple(
                uow.canonical_partitions.list_for_materialization(materialization.id)
            )
            input_snapshot_refs = self._resolve_input_snapshots(
                partitions=partitions,
                snapshot_id=request.snapshot_id,
                get_snapshot=uow.dataset_snapshots.get,
            )
        self._validate_context(
            request=request,
            run=run,
            materialization=materialization,
            partitions=partitions,
        )
        return _SnapshotContext(
            run=run,
            materialization=materialization,
            partitions=tuple(sorted(partitions, key=lambda item: item.id)),
            input_snapshot_refs=input_snapshot_refs,
        )

    @staticmethod
    def _resolve_input_snapshots(
        *,
        partitions: Sequence[CanonicalPartition],
        snapshot_id: str,
        get_snapshot: Callable[[str], DatasetSnapshot | None],
    ) -> tuple[SnapshotInputRef, ...]:
        resolved: dict[str, SnapshotInputRef] = {}
        for partition in partitions:
            for item in partition.inputs:
                if item.kind is not CanonicalInputKind.DATASET_SNAPSHOT:
                    continue
                if item.object_id == snapshot_id:
                    raise SnapshotContextError("Snapshot 不能通过 canonical input 引用自身。")
                upstream = get_snapshot(item.object_id)
                if upstream is None or upstream.manifest_hash != item.content_hash:
                    raise SnapshotContextError(
                        "canonical input 引用的上游 Snapshot 不存在或 manifest hash 已漂移。"
                    )
                reference = SnapshotInputRef(
                    snapshot_id=upstream.id,
                    data_asset_id=upstream.data_asset_id,
                    manifest_hash=item.content_hash,
                )
                previous = resolved.setdefault(reference.snapshot_id, reference)
                if previous != reference:
                    raise SnapshotContextError("同一上游 Snapshot 出现互相矛盾的内容引用。")
        return tuple(sorted(resolved.values()))

    @staticmethod
    def _validate_context(
        *,
        request: CreateDatasetSnapshotRequest,
        run: DataRun,
        materialization: AssetMaterialization,
        partitions: tuple[CanonicalPartition, ...],
    ) -> None:
        if materialization.status is not AssetMaterializationStatus.COMMITTED:
            raise SnapshotContextError(
                "只有 committed AssetMaterialization 可以创建 DatasetSnapshot。"
            )
        if not partitions:
            raise SnapshotContextError("committed 物化没有 CanonicalPartition。")
        if materialization.coverage is None or materialization.schema_hash is None:
            raise SnapshotContextError("committed 物化缺少 coverage 或 schema hash。")
        if (
            sum(item.row_count for item in partitions) != materialization.row_count
            or sum(item.byte_size for item in partitions) != materialization.byte_count
            or len(partitions) != materialization.file_count
        ):
            raise SnapshotContextError(
                "CanonicalPartition 汇总与 AssetMaterialization 输出证据不一致。"
            )
        if materialization.final_check_summary.get("blocked") is not False:
            raise SnapshotContextError("committed 物化必须明确冻结 blocked=false 的质量结论。")
        expected = {
            (
                item.run_id,
                item.asset_materialization_id,
                item.data_asset_id,
                item.data_contract_id,
                item.materialization_definition_id,
                item.data_contract_version,
                item.data_contract_hash,
                item.materialization_code,
                item.materialization_version,
                item.materialization_definition_hash,
                item.arrow_schema_hash,
            )
            for item in partitions
        }
        if len(expected) != 1:
            raise SnapshotContextError(
                "CanonicalPartition 的 Run、契约、定义或 schema 版本不一致。"
            )
        first = partitions[0]
        if (
            first.run_id != run.id
            or first.asset_materialization_id != materialization.id
            or first.data_asset_id != materialization.data_asset_id
            or first.data_contract_id != materialization.data_contract_id
            or first.materialization_definition_id != materialization.materialization_definition_id
        ):
            raise SnapshotContextError("CanonicalPartition 与物化冻结上下文不一致。")
        aggregate_coverage = DataScope(
            time_range=DatasetSnapshotCreator._cover(
                tuple(item.coverage.time_range for item in partitions)
            ),
            partitions=tuple(
                partition for item in partitions for partition in item.coverage.partitions
            ),
            entity_ids=tuple(
                entity_id for item in partitions for entity_id in item.coverage.entity_ids
            ),
        )
        if aggregate_coverage != materialization.coverage:
            raise SnapshotContextError(
                "CanonicalPartition coverage 汇总与 AssetMaterialization 不一致。"
            )
        if any(item.quality_summary.get("blocked") is not False for item in partitions):
            raise SnapshotContextError("Snapshot 不能包含缺少明确通过结论的 canonical 分区。")
        for provenance in DatasetSnapshotCreator._source_provenance(partitions):
            source_id = provenance.get("source_id")
            source_stream_id = provenance.get("source_stream_id")
            if not isinstance(source_id, str) or not isinstance(source_stream_id, str):
                raise SnapshotContextError(
                    "source_provenance 必须冻结规范 Source 与 SourceStream ID。"
                )
            try:
                _validate_uuid(
                    source_id,
                    field_name="source_provenance.source_id",
                )
                _validate_uuid(
                    source_stream_id,
                    field_name="source_provenance.source_stream_id",
                )
            except ValueError as error:
                raise SnapshotContextError(
                    "source_provenance 必须冻结规范 Source 与 SourceStream ID。"
                ) from error
            connector_code = provenance.get("connector_code")
            connector_revision = provenance.get("connector_revision")
            if (
                not isinstance(connector_code, str)
                or not connector_code
                or connector_code != connector_code.strip()
                or isinstance(connector_revision, bool)
                or not isinstance(connector_revision, int)
                or connector_revision < 1
            ):
                raise SnapshotContextError(
                    "source_provenance 必须冻结 connector_code 与正整数 revision。"
                )
        if request.as_of < max(
            max(item.effective_time_range.end, item.known_time_range.end) for item in partitions
        ):
            raise SnapshotContextError("as_of 不能早于数据的 effective/known 截止时间。")
        if run.degraded and not request.fallback_details:
            raise SnapshotContextError("降级 Run 创建 Snapshot 时必须冻结 fallback_details。")
        if not run.degraded and request.fallback_details:
            raise SnapshotContextError("非降级 Run 不能注入 fallback_details。")

    @staticmethod
    def _cover(values: Sequence[TimeRange]) -> TimeRange:
        return TimeRange(
            start=min(item.start for item in values),
            end=max(item.end for item in values),
        )

    @staticmethod
    def _source_provenance(
        partitions: Sequence[CanonicalPartition],
    ) -> tuple[Mapping[str, object], ...]:
        unique: dict[bytes, Mapping[str, object]] = {}
        for partition in partitions:
            for item in partition.source_provenance:
                unique.setdefault(canonical_json_bytes(item), item)
        return tuple(unique[key] for key in sorted(unique))

    def _build_snapshot(
        self,
        *,
        request: CreateDatasetSnapshotRequest,
        context: _SnapshotContext,
        created_at: datetime,
        manifest_uri: str,
    ) -> DatasetSnapshot:
        first = context.partitions[0]
        materialization = context.materialization
        run = context.run
        coverage = materialization.coverage
        schema_hash = materialization.schema_hash
        if coverage is None or schema_hash is None:
            raise SnapshotContextError("committed 物化缺少 coverage 或 schema hash。")
        return DatasetSnapshot(
            id=request.snapshot_id,
            data_asset_id=materialization.data_asset_id,
            data_contract_id=materialization.data_contract_id,
            data_contract_version=first.data_contract_version,
            data_contract_hash=first.data_contract_hash,
            materialization_definition_id=materialization.materialization_definition_id,
            materialization_code=first.materialization_code,
            materialization_version=first.materialization_version,
            materialization_definition_hash=first.materialization_definition_hash,
            asset_materialization_id=materialization.id,
            created_by_run_id=run.id,
            source_selection_policy_id=run.source_selection_policy_id,
            quality_policy_version_id=run.quality_policy_version_id,
            automation_policy_id=run.automation_policy_id,
            automation_policy_revision=run.automation_policy_revision,
            canonical_partition_ids=tuple(item.id for item in context.partitions),
            coverage=coverage,
            effective_time_range=self._cover(
                tuple(item.effective_time_range for item in context.partitions)
            ),
            known_time_range=self._cover(
                tuple(item.known_time_range for item in context.partitions)
            ),
            ingested_time_range=self._cover(
                tuple(item.ingested_time_range for item in context.partitions)
            ),
            row_count=materialization.row_count,
            byte_count=materialization.byte_count,
            file_count=materialization.file_count,
            schema_hash=schema_hash,
            input_snapshot_refs=context.input_snapshot_refs,
            source_provenance=self._source_provenance(context.partitions),
            watermark_before=request.watermark_before,
            watermark_after=request.watermark_after,
            quality_summary=materialization.final_check_summary,
            degraded=run.degraded,
            degradation_reasons=run.degradation_reasons,
            fallback_details=request.fallback_details,
            as_of=request.as_of,
            creation_reason=request.creation_reason,
            manifest_uri=manifest_uri,
            created_at=created_at,
        )

    def _persist(
        self,
        *,
        snapshot: DatasetSnapshot,
        context: _SnapshotContext,
    ) -> None:
        with self._uow_factory() as uow:
            current_run = uow.data_runs.get(context.run.id)
            current = uow.asset_materializations.get(context.materialization.id)
            current_partitions = tuple(
                uow.canonical_partitions.list_for_materialization(context.materialization.id)
            )
            if (
                current_run != context.run
                or current != context.materialization
                or tuple(sorted(current_partitions, key=lambda item: item.id)) != context.partitions
            ):
                raise DataConcurrencyError(
                    "Snapshot 写入期间 Run、物化或 canonical 分区集合发生变化。"
                )
            validate_snapshot_references(
                snapshot,
                run=context.run,
                materialization=context.materialization,
                canonical_partition_ids=tuple(item.id for item in current_partitions),
            )
            uow.dataset_snapshots.append(snapshot)
            uow.commit()

    def _load_replay(
        self,
        request: CreateDatasetSnapshotRequest,
    ) -> CreateDatasetSnapshotResult | None:
        with self._uow_factory() as uow:
            by_id = uow.dataset_snapshots.get(request.snapshot_id)
            by_materialization = uow.dataset_snapshots.get_by_materialization(
                request.asset_materialization_id
            )
        existing = by_id or by_materialization
        if existing is None:
            return None
        if by_id is not None and by_materialization is not None and by_id != by_materialization:
            raise SnapshotContextError(
                "snapshot_id 与 asset_materialization_id 已分别绑定不同 Snapshot。"
            )
        if (
            existing.id != request.snapshot_id
            or existing.asset_materialization_id != request.asset_materialization_id
            or existing.watermark_before != request.watermark_before
            or existing.watermark_after != request.watermark_after
            or existing.as_of != request.as_of
            or existing.creation_reason != request.creation_reason
            or existing.fallback_details != request.fallback_details
        ):
            raise SnapshotContextError("Snapshot 幂等键已被不同创建意图占用。")
        manifest_hash = existing.manifest_hash
        if manifest_hash is None:
            raise SnapshotContextError("已持久化 Snapshot 缺少 manifest_hash。")
        return CreateDatasetSnapshotResult(
            snapshot=existing,
            manifest=CommittedSnapshotManifest(
                object_key=_manifest_object_key(manifest_hash),
                object_uri=existing.manifest_uri,
                reused=True,
            ),
            idempotent_replay=True,
        )


def _manifest_object_key(manifest_hash: ContentHash) -> str:
    digest = manifest_hash.value.removeprefix("sha256:")
    return f"snapshots/manifests/sha256/{digest[:2]}/{digest[2:4]}/{digest}.json"


@dataclass(frozen=True, slots=True)
class PublishAssetReleaseRequest:
    release_id: str
    snapshot_id: str
    channel: ReleaseChannel
    expected_generation: int
    expected_lock_version: int
    publication_reason: str
    requested_by: str
    approved_by: str
    published_by: str
    request_evidence: Mapping[str, object]
    fitness_evaluation: FitnessEvaluation | None = None
    production_confirmed: bool = False

    def __post_init__(self) -> None:
        _validate_uuid(self.release_id, field_name="release_id")
        _validate_uuid(self.snapshot_id, field_name="snapshot_id")
        if not isinstance(self.channel, ReleaseChannel):
            raise TypeError("channel 必须是 ReleaseChannel。")
        _validate_non_negative_int(
            self.expected_generation,
            field_name="expected_generation",
        )
        _validate_non_negative_int(
            self.expected_lock_version,
            field_name="expected_lock_version",
        )
        if (self.expected_generation == 0) != (self.expected_lock_version == 0):
            raise ValueError("空 Head 的 generation 与 lock_version 必须同时为 0。")
        if self.fitness_evaluation is not None and not isinstance(
            self.fitness_evaluation,
            FitnessEvaluation,
        ):
            raise TypeError("fitness_evaluation 必须为空或 FitnessEvaluation。")
        if not isinstance(self.production_confirmed, bool):
            raise TypeError("production_confirmed 必须是 bool。")
        object.__setattr__(
            self,
            "request_evidence",
            freeze_non_secret_json(
                self.request_evidence,
                field="release_request.request_evidence",
            ),
        )


@dataclass(frozen=True, slots=True)
class PublishAssetReleaseResult:
    release: AssetRelease
    head: AssetReleaseHead
    idempotent_replay: bool


class AssetReleasePublisher:
    """先评估质量门，再追加 Release 并以 generation+lock_version 推进 Head。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock or (lambda: datetime.now(UTC))

    def publish(
        self,
        request: PublishAssetReleaseRequest,
    ) -> PublishAssetReleaseResult:
        replay = self._load_replay(request)
        if replay is not None:
            return replay
        try:
            with self._uow_factory() as uow:
                snapshot = uow.dataset_snapshots.get(request.snapshot_id)
                if snapshot is None:
                    raise SnapshotContextError("待发布 DatasetSnapshot 不存在。")
                self._enforce_quality_gate(snapshot, request)
                current_head = uow.asset_release_heads.get(
                    snapshot.data_asset_id,
                    request.channel,
                )
                self._assert_precondition(request, current_head)
                previous_release = (
                    None
                    if current_head is None
                    else uow.asset_releases.get(current_head.asset_release_id)
                )
                if current_head is not None and previous_release is None:
                    raise SnapshotContextError("AssetReleaseHead 引用的 Release 不存在。")
                published_at = self._clock()
                if current_head is not None and published_at <= current_head.updated_at:
                    raise SnapshotContextError("发布时钟必须严格晚于当前 AssetReleaseHead。")
                release = AssetRelease(
                    id=request.release_id,
                    data_asset_id=snapshot.data_asset_id,
                    snapshot_id=snapshot.id,
                    channel=request.channel,
                    generation=request.expected_generation + 1,
                    previous_release_id=(None if previous_release is None else previous_release.id),
                    previous_generation=(
                        None if previous_release is None else previous_release.generation
                    ),
                    publication_reason=request.publication_reason,
                    fitness_evidence=self._fitness_evidence(
                        snapshot=snapshot,
                        request=request,
                    ),
                    requested_by=request.requested_by,
                    approved_by=request.approved_by,
                    published_by=request.published_by,
                    published_at=published_at,
                )
                validate_release_references(
                    release,
                    snapshot=snapshot,
                    previous_release=previous_release,
                )
                uow.asset_releases.append(release)
                # ReleaseHead 的复合外键指向刚追加的 Release；显式 flush 固定
                # PostgreSQL 写入顺序，避免 ORM 在缺少关系映射时先写 Head。
                uow.flush()
                if current_head is None:
                    next_head = AssetReleaseHead.initialize(release)
                    uow.asset_release_heads.initialize(next_head)
                else:
                    next_head = current_head.advance(release)
                    if not uow.asset_release_heads.compare_and_swap(
                        next_head,
                        expected_generation=request.expected_generation,
                        expected_lock_version=request.expected_lock_version,
                    ):
                        raise ReleaseGenerationConflictError(
                            "AssetReleaseHead CAS 失败；请重新读取 generation。"
                        )
                uow.commit()
            return PublishAssetReleaseResult(
                release=release,
                head=next_head,
                idempotent_replay=False,
            )
        except ReleaseGenerationConflictError:
            raise
        except DataConcurrencyError as error:
            replay = self._load_replay(request)
            if replay is not None:
                return replay
            raise ReleaseGenerationConflictError(
                "AssetRelease generation 已被并发发布占用。"
            ) from error
        except DataPersistenceError:
            replay = self._load_replay(request)
            if replay is not None:
                return replay
            raise

    @staticmethod
    def _assert_precondition(
        request: PublishAssetReleaseRequest,
        current_head: AssetReleaseHead | None,
    ) -> None:
        actual_generation = 0 if current_head is None else current_head.generation
        actual_lock_version = 0 if current_head is None else current_head.lock_version
        if (
            request.expected_generation != actual_generation
            or request.expected_lock_version != actual_lock_version
        ):
            raise ReleaseGenerationConflictError(
                "发布前置 generation/lock_version 与当前 Head 不一致。"
            )

    @staticmethod
    def _enforce_quality_gate(
        snapshot: DatasetSnapshot,
        request: PublishAssetReleaseRequest,
    ) -> None:
        if snapshot.quality_summary.get("blocked") is not False:
            raise ReleaseQualityBlockedError(
                "Snapshot 缺少 blocked=false 的明确质量结论，禁止发布。"
            )
        if request.channel is not ReleaseChannel.PRODUCTION:
            return
        if snapshot.degraded:
            raise ReleaseQualityBlockedError("production 通道不接受 degraded Snapshot。")
        if not request.production_confirmed:
            raise ReleaseQualityBlockedError("production 发布缺少显式确认。")
        evaluation = request.fitness_evaluation
        if evaluation is None:
            raise ReleaseQualityBlockedError("production 发布缺少 FitnessEvaluation。")
        if (
            evaluation.snapshot_id != snapshot.id
            or evaluation.data_asset_id != snapshot.data_asset_id
            or evaluation.manifest_hash != snapshot.manifest_hash
        ):
            raise ReleaseQualityBlockedError(
                "FitnessEvaluation 与待发布 Snapshot 身份不一致。"
            )
        try:
            StrictProductionDataGate().require(evaluation)
        except ProductionDataBlockedError as error:
            raise ReleaseQualityBlockedError(str(error)) from error

    @staticmethod
    def _fitness_evidence(
        *,
        snapshot: DatasetSnapshot,
        request: PublishAssetReleaseRequest,
    ) -> Mapping[str, object]:
        manifest_hash = snapshot.manifest_hash
        if manifest_hash is None:
            raise SnapshotContextError("待发布 Snapshot 缺少 manifest_hash。")
        return MappingProxyType(
            {
                "gate_version": 1,
                "decision": "allow",
                "channel": request.channel,
                "snapshot_manifest_hash": manifest_hash,
                "quality_blocked": False,
                "degraded": snapshot.degraded,
                "degradation_reasons": snapshot.degradation_reasons,
                "fallback_details": snapshot.fallback_details,
                "request_evidence": request.request_evidence,
                "fitness_evaluation_hash": (
                    None
                    if request.fitness_evaluation is None
                    else request.fitness_evaluation.evaluation_hash
                ),
                "production_confirmed": request.production_confirmed,
            }
        )

    def _load_replay(
        self,
        request: PublishAssetReleaseRequest,
    ) -> PublishAssetReleaseResult | None:
        with self._uow_factory() as uow:
            existing = uow.asset_releases.get(request.release_id)
            if existing is None:
                return None
            snapshot = uow.dataset_snapshots.get(request.snapshot_id)
            head = uow.asset_release_heads.get(
                existing.data_asset_id,
                existing.channel,
            )
        if snapshot is None or head is None:
            raise ReleaseIdempotencyConflictError("已存在 Release 缺少对应 Snapshot 或 Head。")
        expected_evidence = self._fitness_evidence(
            snapshot=snapshot,
            request=request,
        )
        if (
            existing.snapshot_id != request.snapshot_id
            or existing.channel is not request.channel
            or existing.generation != request.expected_generation + 1
            or existing.publication_reason != request.publication_reason
            or existing.requested_by != request.requested_by
            or existing.approved_by != request.approved_by
            or existing.published_by != request.published_by
            or existing.fitness_evidence != expected_evidence
            or head.generation < existing.generation
        ):
            raise ReleaseIdempotencyConflictError("release_id 已被不同发布意图占用。")
        return PublishAssetReleaseResult(
            release=existing,
            head=head,
            idempotent_replay=True,
        )
