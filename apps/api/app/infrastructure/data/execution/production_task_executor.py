"""正式 Data Worker 的 TaskKind 数据面执行器。"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid5

import pyarrow as pa
import pyarrow.parquet as pq

from app.application.data import (
    AssetCheckRunner,
    AssetMaterializationFinalizer,
    AssetReleasePublisher,
    CanonicalCommitRequest,
    CanonicalCommitService,
    ConnectorRegistry,
    ConnectorRequest,
    CreateDatasetSnapshotRequest,
    DataPlaneTaskExecutor,
    DataPlatformUnitOfWorkFactory,
    DatasetSnapshotCreator,
    FinalizeAssetMaterializationRequest,
    MaterializationAssetRef,
    MaterializationContractRef,
    MaterializationDefinitionRef,
    MaterializationExecutionRequest,
    MaterializationExecutionResult,
    MaterializationInputLoader,
    MaterializationRunner,
    PublishAssetReleaseRequest,
    PublishedWatermarkAdvancer,
    RawEnvelopeStatus,
    RawExtractionWrite,
    RawInputBinding,
    RawObjectIngestionService,
    RawObjectInputRef,
    RunClock,
    SnapshotInputBinding,
    SnapshotInputRef,
    SourceCredentialResolver,
    TaskOperationContext,
    TaskOperationFailure,
    TaskOperationResult,
    TransformRegistry,
    raw_retention_class,
)
from app.application.data.materialization_runner import (
    MaterializationDefinitionResolver,
)
from app.domain.data import (
    AssetMaterialization,
    AssetMaterializationStatus,
    AssetRelease,
    CanonicalInputKind,
    CanonicalInputRef,
    ContentHash,
    DataRun,
    DatasetSnapshot,
    DataTaskKind,
    ExtractionCompleteness,
    MaterializationDefinition,
    MaterializationInputKind,
    ReleaseChannel,
    RunErrorCode,
    RunPartition,
    TimeRange,
)
from app.infrastructure.data.s3_object_stores import (
    S3CanonicalObjectStore,
    S3ImmutableObjectBackend,
    S3RawObjectStore,
    S3SnapshotManifestStore,
)
from app.observability import data_platform_metrics


@dataclass(frozen=True, slots=True)
class _ExecutionFacts:
    run: DataRun
    partition: RunPartition | None


class _RepositoryDefinitionResolver(MaterializationDefinitionResolver):
    def __init__(self, factory: DataPlatformUnitOfWorkFactory) -> None:
        self._factory = factory

    def get(self, definition_id: str) -> MaterializationDefinition | None:
        with self._factory() as unit_of_work:
            return unit_of_work.materialization_definitions.get(definition_id)


class _S3MaterializationInputLoader(MaterializationInputLoader):
    def __init__(
        self,
        *,
        factory: DataPlatformUnitOfWorkFactory,
        backend: S3ImmutableObjectBackend,
        max_bytes: int,
    ) -> None:
        self._factory = factory
        self._backend = backend
        self._max_bytes = max_bytes

    def read_raw_object(self, ref: RawObjectInputRef) -> Iterable[bytes]:
        with self._factory() as unit_of_work:
            raw = unit_of_work.raw_objects.get(ref.raw_object_id)
        if raw is None or raw.sha256 != ref.content_hash:
            raise ValueError("RawObject 输入不存在或内容 hash 已漂移。")
        return (
            self._backend.read(
                self._backend.object_key(raw.uri),
                max_bytes=min(self._max_bytes, raw.byte_size or self._max_bytes),
                expected_hash=raw.sha256,
                expected_size=raw.byte_size,
            ),
        )

    def read_snapshot(self, ref: SnapshotInputRef) -> Iterable[pa.RecordBatch]:
        with self._factory() as unit_of_work:
            snapshot = unit_of_work.dataset_snapshots.get(ref.snapshot_id)
            partitions = (
                ()
                if snapshot is None
                else tuple(
                    unit_of_work.canonical_partitions.get(partition_id)
                    for partition_id in snapshot.canonical_partition_ids
                )
            )
        if (
            snapshot is None
            or snapshot.manifest_hash != ref.manifest_hash
            or snapshot.schema_hash != ref.schema_hash
            or snapshot.row_count != ref.row_count
            or any(item is None for item in partitions)
        ):
            raise ValueError("DatasetSnapshot 输入不存在或冻结证据已漂移。")
        batches: list[pa.RecordBatch] = []
        for partition in partitions:
            assert partition is not None
            body = self._backend.read(
                self._backend.object_key(partition.object_uri),
                max_bytes=min(self._max_bytes, partition.byte_size),
                expected_hash=partition.file_hash,
                expected_size=partition.byte_size,
            )
            table = pq.read_table(pa.BufferReader(body))
            batches.extend(table.to_batches())
        return tuple(batches)


class ProductionDataPlaneTaskExecutor(DataPlaneTaskExecutor):
    """只使用 application service 与对象端口，不直接持有 ORM Session。"""

    def __init__(
        self,
        *,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        backend: S3ImmutableObjectBackend,
        connector_registry: ConnectorRegistry,
        transform_registry: TransformRegistry,
        check_runner: AssetCheckRunner,
        credential_resolver: SourceCredentialResolver,
        max_object_bytes: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._factory = unit_of_work_factory
        self._backend = backend
        self._connectors = connector_registry
        self._credentials = credential_resolver
        self._clock = clock or (lambda: datetime.now(UTC))
        self._raw_ingestion = RawObjectIngestionService(
            uow_factory=unit_of_work_factory,
            object_store=S3RawObjectStore(backend),
            clock=self._clock,
        )
        input_loader = _S3MaterializationInputLoader(
            factory=unit_of_work_factory,
            backend=backend,
            max_bytes=max_object_bytes,
        )
        self._runner = MaterializationRunner(
            definitions=_RepositoryDefinitionResolver(unit_of_work_factory),
            inputs=input_loader,
            transforms=transform_registry,
        )
        canonical_store = S3CanonicalObjectStore(backend)
        self._canonical = CanonicalCommitService(
            uow_factory=unit_of_work_factory,
            object_store=canonical_store,
            check_runner=check_runner,
            clock=self._clock,
        )
        self._finalizer = AssetMaterializationFinalizer(
            uow_factory=unit_of_work_factory,
            object_store=canonical_store,
            clock=self._clock,
        )
        self._snapshots = DatasetSnapshotCreator(
            uow_factory=unit_of_work_factory,
            manifest_store=S3SnapshotManifestStore(backend),
            clock=self._clock,
        )
        self._releases = AssetReleasePublisher(
            uow_factory=unit_of_work_factory,
            clock=self._clock,
        )
        self._watermarks = PublishedWatermarkAdvancer(
            unit_of_work_factory,
            clock=self._clock,
        )

    def execute(
        self,
        task_kind: DataTaskKind,
        context: TaskOperationContext,
    ) -> TaskOperationResult:
        try:
            if task_kind is DataTaskKind.EXTRACT_RAW:
                return self._extract(context)
            if task_kind is DataTaskKind.COMMIT_RAW:
                return self._commit_raw(context)
            if task_kind is DataTaskKind.TRANSFORM:
                return self._transform(context)
            if task_kind is DataTaskKind.COMMIT_CANONICAL:
                return self._commit_canonical(context)
            if task_kind is DataTaskKind.RUN_ASSET_CHECKS:
                return self._finalize_or_check(context)
            if task_kind is DataTaskKind.ASSEMBLE_SNAPSHOT:
                return self._assemble_snapshot(context)
            if task_kind is DataTaskKind.PUBLISH_ASSET_RELEASE:
                return self._publish(context)
            if task_kind is DataTaskKind.ADVANCE_WATERMARK:
                return self._advance_watermark(context)
            if task_kind in {
                DataTaskKind.RESOLVE_CONTRACT,
                DataTaskKind.RESOLVE_SOURCE_SELECTION,
                DataTaskKind.ACQUIRE_QUOTA,
                DataTaskKind.REBUILD_PROJECTION,
            }:
                return TaskOperationResult(
                    output_refs=(f"control-stage:{task_kind.value}:verified",)
                )
        except TaskOperationFailure:
            raise
        except Exception as exc:
            raise TaskOperationFailure(
                _error_code(task_kind),
                f"{task_kind.value} 执行失败。",
            ) from exc
        raise TaskOperationFailure(
            RunErrorCode.INTERNAL_ERROR,
            f"不支持的 TaskKind：{task_kind.value}。",
        )

    def _facts(self, context: TaskOperationContext) -> _ExecutionFacts:
        with self._factory() as unit_of_work:
            run = unit_of_work.data_runs.get(context.claim.run.id)
            partition = (
                None
                if context.claim.task.run_partition_id is None
                else unit_of_work.run_partitions.get(
                    context.claim.task.run_partition_id
                )
            )
        if run is None:
            raise TaskOperationFailure(RunErrorCode.INTERNAL_ERROR, "DataRun 不存在。")
        if context.claim.task.run_partition_id is not None and partition is None:
            raise TaskOperationFailure(
                RunErrorCode.INTERNAL_ERROR,
                "RunPartition 不存在。",
            )
        return _ExecutionFacts(run, partition)

    def _extract(self, context: TaskOperationContext) -> TaskOperationResult:
        facts = self._facts(context)
        partition = facts.partition
        if (
            partition is None
            or partition.selected_materialization_definition_id is None
            or partition.source_id is None
            or partition.source_stream_id is None
        ):
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "RunPartition 缺少冻结来源选择。",
            )
        with self._factory() as unit_of_work:
            definition = unit_of_work.materialization_definitions.get(
                partition.selected_materialization_definition_id
            )
            source = unit_of_work.sources.get(partition.source_id)
            stream = unit_of_work.source_streams.get(partition.source_stream_id)
            connector_definition = (
                None
                if source is None
                else unit_of_work.source_connectors.get_revision(
                    source.connector_code,
                    source.connector_revision,
                )
            )
            stream_definition = (
                None
                if stream is None
                else unit_of_work.stream_definitions.get_revision(
                    stream.connector_code,
                    stream.connector_revision,
                    stream.stream_key,
                    stream.stream_revision,
                )
            )
        if (
            definition is None
            or source is None
            or stream is None
            or connector_definition is None
            or stream_definition is None
        ):
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "冻结 Connector 上下文不完整。",
            )
        source_input = next(
            (
                item
                for item in definition.inputs
                if item.input_kind is MaterializationInputKind.SOURCE_STREAM
            ),
            None,
        )
        if source_input is None:
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "MaterializationDefinition 没有 SourceStream 输入。",
            )
        connector = self._connectors.resolve(connector_definition)
        budget = _execution_budget(facts.run)
        deadline = self._clock() + timedelta(
            seconds=_budget_int(budget, "timeout_seconds", 300)
        )
        envelope = connector.fetch(
            ConnectorRequest(
                request_id=_id(context.claim.task.id, "source-request"),
                source_id=source.id,
                source_stream_id=stream.id,
                connector_code=source.connector_code,
                connector_revision=source.connector_revision,
                stream_key=stream.stream_key,
                stream_revision=stream.stream_revision,
                parameters=_source_parameters(
                    source_input.request_mapping,
                    run=facts.run,
                    partition=partition,
                ),
                page_cursor={},
                expected_schema_hash=source_input.required_schema_hash,
                config=source.config,
                credentials=self._credentials.resolve(source.credential_ref),
                deadline=deadline,
            )
        )
        source_label = source.connector_code.value
        stream_label = stream.stream_key.value
        source_result = (
            envelope.failure.error_code.value
            if envelope.failure is not None
            else envelope.status.value
        )
        data_platform_metrics.source_requests.labels(
            source_label,
            stream_label,
            source_result,
        ).inc()
        data_platform_metrics.source_latency.labels(
            source_label,
            stream_label,
        ).observe(max((envelope.responded_at - envelope.requested_at).total_seconds(), 0))
        if envelope.quota.remaining is not None:
            data_platform_metrics.source_quota_remaining.labels(
                source_label,
                stream_label,
            ).set(envelope.quota.remaining)
        if envelope.status not in {RawEnvelopeStatus.COMPLETE, RawEnvelopeStatus.EMPTY}:
            failure = envelope.failure
            raise TaskOperationFailure(
                (
                    failure.error_code
                    if failure is not None
                    else RunErrorCode.SOURCE_UNAVAILABLE
                ),
                "Source Connector 未返回完整交付。",
            )
        ingested = self._raw_ingestion.ingest(
            RawExtractionWrite(
                idempotency_key=f"task:{context.claim.task.id}:raw:1",
                extraction_event_id=_id(context.claim.task.id, "extraction-event"),
                run_id=facts.run.id,
                task_run_id=context.claim.task.id,
                run_partition_id=partition.id,
                event_sequence=1,
                source_id=source.id,
                source_stream_id=stream.id,
                request_fingerprint=envelope.request_fingerprint,
                request_summary=envelope.request_summary,
                source_request_id=envelope.source_request_id,
                page_cursor=envelope.pagination.request_cursor,
                requested_at=envelope.requested_at,
                responded_at=envelope.responded_at,
                source_event_at=envelope.source_event_at,
                protocol_status=envelope.protocol_status,
                completeness=(
                    ExtractionCompleteness.EMPTY
                    if envelope.status is RawEnvelopeStatus.EMPTY
                    else ExtractionCompleteness.COMPLETE
                ),
                row_count=envelope.row_count,
                quota_evidence={
                    "request_units": envelope.quota.request_units,
                    "remaining_units": envelope.quota.remaining,
                },
                rate_limit_evidence={
                    "remaining": envelope.rate_limit.remaining,
                    "retry_after_seconds": envelope.rate_limit.retry_after_seconds,
                },
                connector_code=envelope.connector_code,
                connector_revision=envelope.connector_revision,
                body=envelope.body,
                media_type=envelope.media_type,
                content_encoding=envelope.content_encoding,
                retention_class=raw_retention_class(
                    stream_definition.retention_constraints
                ),
                schema_fingerprint=envelope.schema_fingerprint,
                max_bytes=_budget_int(budget, "max_bytes", 64 * 1024 * 1024),
            )
        )
        data_platform_metrics.raw_bytes.inc(ingested.raw_object.byte_size)
        return TaskOperationResult(
            output_refs=(
                f"raw-object:{ingested.raw_object.id}",
                f"extraction-event:{ingested.extraction_event.id}",
            ),
            resource_usage={
                "rows": ingested.extraction_event.row_count or 0,
                "bytes": ingested.raw_object.byte_size,
                "content_reused": ingested.content_reused,
            },
        )

    def _commit_raw(self, context: TaskOperationContext) -> TaskOperationResult:
        raw_ids = self._raw_ids(context.claim.task.run_id, context.claim.task.run_partition_id)
        if not raw_ids:
            raise TaskOperationFailure(
                RunErrorCode.RAW_PERSIST_FAILED,
                "extract_raw 没有形成 RawObject 证据。",
            )
        return TaskOperationResult(
            output_refs=tuple(f"raw-object:{item}" for item in raw_ids)
        )

    def _transform(self, context: TaskOperationContext) -> TaskOperationResult:
        result, _, _ = self._run_transform(context)
        facts = self._facts(context)
        with self._factory() as unit_of_work:
            asset = unit_of_work.data_assets.get(facts.run.data_asset_id)
        data_platform_metrics.transform_rows.labels(
            "unknown" if asset is None else asset.asset_key.value
        ).inc(result.metrics.output_row_count)
        return TaskOperationResult(
            output_refs=(
                f"transform-result:{context.claim.task.id}",
                f"transform-hash:{result.metrics.output_hash}",
            ),
            resource_usage={
                "rows": result.metrics.output_row_count,
                "batches": result.metrics.output_batch_count,
            },
        )

    def _commit_canonical(
        self,
        context: TaskOperationContext,
    ) -> TaskOperationResult:
        transformed, definition, inputs = self._run_transform(context)
        facts = self._facts(context)
        partition = facts.partition
        assert partition is not None
        with self._factory() as unit_of_work:
            asset = unit_of_work.data_assets.get(facts.run.data_asset_id)
            contract = (
                None
                if asset is None
                else next(
                    (
                        item
                        for item in unit_of_work.data_contracts.list_revisions(
                            asset.asset_key
                        )
                        if item.id == facts.run.data_contract_id
                    ),
                    None,
                )
            )
            quality = next(
                (
                    item
                    for item in unit_of_work.quality_policy_versions.list_revisions(
                        facts.run.data_contract_id
                    )
                    if item.id == facts.run.quality_policy_version_id
                ),
                None,
            )
        if (
            asset is None
            or contract is None
            or contract.schema_hash is None
            or contract.definition_hash is None
            or quality is None
            or quality.definition_hash is None
        ):
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "canonical 冻结契约上下文不完整。",
            )
        materialization = self._ensure_materialization(
            facts.run,
            definition,
        )
        batches = transformed.batches
        effective_range = _batch_time_range(
            batches,
            contract.effective_time_field,
            fallback=partition.scope.time_range,
        )
        known_range = _batch_time_range(
            batches,
            contract.known_time_field,
            fallback=partition.scope.time_range,
        )
        ingested_range = _batch_time_range(
            batches,
            contract.ingested_time_field,
            fallback=TimeRange(self._clock() - timedelta(microseconds=1), self._clock()),
        )
        result = self._canonical.commit(
            CanonicalCommitRequest(
                partition_id=_id(partition.id, "canonical-partition"),
                asset_materialization_id=materialization.id,
                run_id=facts.run.id,
                run_partition_id=partition.id,
                task_run_id=context.claim.task.id,
                data_asset_id=asset.id,
                asset_key=asset.asset_key,
                data_contract_id=contract.id,
                contract_version=contract.version,
                contract_schema_hash=contract.schema_hash,
                contract_definition_hash=contract.definition_hash,
                quality_policy_version_id=quality.id,
                quality_policy_version=quality.version,
                quality_policy_hash=quality.definition_hash,
                definition=MaterializationDefinitionRef(
                    materialization_definition_id=definition.id,
                    code=definition.code,
                    version=definition.version,
                    definition_hash=cast(ContentHash, definition.definition_hash),
                ),
                batches=batches,
                inputs=inputs,
                partition_key=partition.partition_key,
                coverage=partition.scope,
                effective_time_range=effective_range,
                known_time_range=known_range,
                ingested_time_range=ingested_range,
                source_provenance=(
                    {
                        "source_id": partition.source_id,
                        "source_stream_id": partition.source_stream_id,
                        "connector_code": (
                            str(result_code)
                            if (result_code := self._source_code(partition)) is not None
                            else "upstream_snapshot"
                        ),
                        "connector_revision": self._source_revision(partition),
                    },
                ),
                release_channel=_release_channel(facts.run),
                finalize_materialization=False,
            )
        )
        check_codes = {
            spec.asset_check_definition_id: spec.asset_check_code.value
            for spec in quality.check_specs
        }
        for check_result in result.check_results:
            data_platform_metrics.quality_checks.labels(
                check_codes.get(
                    check_result.asset_check_definition_id,
                    "unknown_check",
                ),
                check_result.status.value,
                check_result.severity.value,
            ).inc()
        return TaskOperationResult(
            output_refs=(
                f"canonical-partition:{result.partition.id}",
                f"asset-materialization:{materialization.id}",
            ),
            resource_usage={
                "rows": result.partition.row_count,
                "bytes": result.partition.byte_size,
                "idempotent_replay": result.idempotent_replay,
            },
        )

    def _finalize_or_check(
        self,
        context: TaskOperationContext,
    ) -> TaskOperationResult:
        facts = self._facts(context)
        materializations = self._materializations(facts.run.id)
        if materializations:
            partitions = self._partitions(facts.run.id)
            finalized_refs: list[str] = []
            for materialization in materializations:
                expected = sum(
                    item.selected_materialization_definition_id
                    == materialization.materialization_definition_id
                    for item in partitions
                )
                result = self._finalizer.finalize(
                    FinalizeAssetMaterializationRequest(
                        asset_materialization_id=materialization.id,
                        expected_partition_count=expected,
                    )
                )
                if result.materialization.status is AssetMaterializationStatus.QUARANTINED:
                    raise TaskOperationFailure(
                        RunErrorCode.QUALITY_BLOCKED,
                        "AssetMaterialization 未通过最终质量门。",
                    )
                finalized_refs.append(
                    f"asset-materialization:{result.materialization.id}"
                )
            return TaskOperationResult(output_refs=tuple(finalized_refs))
        snapshot = self._referenced_snapshot(facts.run)
        if snapshot is None or snapshot.quality_summary.get("blocked") is not False:
            raise TaskOperationFailure(
                RunErrorCode.QUALITY_BLOCKED,
                "引用 Snapshot 缺少明确通过的质量证据。",
            )
        return TaskOperationResult(output_refs=(f"dataset-snapshot:{snapshot.id}",))

    def _assemble_snapshot(
        self,
        context: TaskOperationContext,
    ) -> TaskOperationResult:
        facts = self._facts(context)
        materializations = self._materializations(facts.run.id)
        if len(materializations) != 1:
            raise TaskOperationFailure(
                RunErrorCode.INTERNAL_ERROR,
                "当前 Run 必须恰好形成一个 AssetMaterialization。",
            )
        now = self._clock()
        positions = tuple(
            {
                "partition_key": dict(item.partition_key.dimensions),
                "effective_through": item.scope.time_range.end.isoformat(),
                "known_through": now.isoformat(),
            }
            for item in self._partitions(facts.run.id)
        )
        result = self._snapshots.create(
            CreateDatasetSnapshotRequest(
                snapshot_id=_id(facts.run.id, "dataset-snapshot"),
                asset_materialization_id=materializations[0].id,
                watermark_before={},
                watermark_after={"version": 1, "positions": positions},
                as_of=now,
                creation_reason="data_run_succeeded",
                fallback_details=(
                    {"degradation_reasons": facts.run.degradation_reasons}
                    if facts.run.degraded
                    else {}
                ),
            )
        )
        return TaskOperationResult(
            output_refs=(f"dataset-snapshot:{result.snapshot.id}",),
            resource_usage={
                "rows": result.snapshot.row_count,
                "bytes": result.snapshot.byte_count,
            },
        )

    def _publish(self, context: TaskOperationContext) -> TaskOperationResult:
        facts = self._facts(context)
        snapshot = self._referenced_snapshot(facts.run)
        if snapshot is None:
            materializations = self._materializations(facts.run.id)
            if len(materializations) == 1:
                with self._factory() as unit_of_work:
                    snapshot = unit_of_work.dataset_snapshots.get_by_materialization(
                        materializations[0].id
                    )
        if snapshot is None:
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "发布任务没有可用 DatasetSnapshot。",
            )
        channel = _release_channel(facts.run)
        with self._factory() as unit_of_work:
            head = unit_of_work.asset_release_heads.get(
                snapshot.data_asset_id,
                channel,
            )
            asset = unit_of_work.data_assets.get(snapshot.data_asset_id)
        result = self._releases.publish(
            PublishAssetReleaseRequest(
                release_id=_id(facts.run.id, f"asset-release:{channel.value}"),
                snapshot_id=snapshot.id,
                channel=channel,
                expected_generation=0 if head is None else head.generation,
                expected_lock_version=0 if head is None else head.lock_version,
                publication_reason="data_run_quality_gate_passed",
                requested_by=facts.run.requested_by,
                approved_by="system:data-platform-quality-gate",
                published_by="worker:data-platform",
                request_evidence={"run_id": facts.run.id},
                production_confirmed=False,
            )
        )
        asset_label = "unknown" if asset is None else asset.asset_key.value
        now = self._clock()
        data_platform_metrics.release_lag.labels(
            asset_label,
            channel.value,
        ).set(max((now - snapshot.as_of).total_seconds(), 0))
        data_platform_metrics.asset_freshness.labels(asset_label).set(
            max((now - snapshot.effective_time_range.end).total_seconds(), 0)
        )
        return TaskOperationResult(
            output_refs=(f"asset-release:{result.release.id}",)
        )

    def _advance_watermark(
        self,
        context: TaskOperationContext,
    ) -> TaskOperationResult:
        facts = self._facts(context)
        release = self._release_for_run(facts.run)
        if release is None:
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "watermark 任务没有已发布 Release。",
            )
        result = self._watermarks.advance(
            run_id=facts.run.id,
            release_id=release.id,
            observed_at=self._clock(),
        )
        return TaskOperationResult(
            output_refs=tuple(
                f"data-watermark:{item.id}" for item in result.watermarks
            ),
            resource_usage={"advanced_count": result.advanced_count},
        )

    def _run_transform(
        self,
        context: TaskOperationContext,
    ) -> tuple[
        MaterializationExecutionResult,
        MaterializationDefinition,
        tuple[CanonicalInputRef, ...],
    ]:
        facts = self._facts(context)
        partition = facts.partition
        if partition is None or partition.selected_materialization_definition_id is None:
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "transform 缺少冻结 MaterializationDefinition。",
            )
        with self._factory() as unit_of_work:
            definition = unit_of_work.materialization_definitions.get(
                partition.selected_materialization_definition_id
            )
            asset = unit_of_work.data_assets.get(facts.run.data_asset_id)
            contract = (
                None
                if asset is None
                else next(
                    (
                        item
                        for item in unit_of_work.data_contracts.list_revisions(
                            asset.asset_key
                        )
                        if item.id == facts.run.data_contract_id
                    ),
                    None,
                )
            )
        if (
            definition is None
            or definition.definition_hash is None
            or asset is None
            or contract is None
            or contract.schema_hash is None
        ):
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "transform 契约上下文不完整。",
            )
        raw_ids = self._raw_ids(facts.run.id, partition.id)
        raw_bindings: list[RawInputBinding] = []
        canonical_inputs: list[CanonicalInputRef] = []
        source_inputs = tuple(
            item
            for item in definition.inputs
            if item.input_kind is MaterializationInputKind.SOURCE_STREAM
        )
        if source_inputs:
            raw_refs = tuple(self._raw_ref(raw_id) for raw_id in raw_ids)
            for item in source_inputs:
                raw_bindings.append(RawInputBinding(item.input_name, raw_refs))
            canonical_inputs.extend(
                CanonicalInputRef(
                    CanonicalInputKind.RAW_OBJECT,
                    item.raw_object_id,
                    item.content_hash,
                )
                for item in raw_refs
            )
        snapshot_bindings: list[SnapshotInputBinding] = []
        upstream_inputs = tuple(
            item
            for item in definition.inputs
            if item.input_kind is MaterializationInputKind.ASSET_SNAPSHOT
        )
        referenced = self._referenced_snapshots(facts.run)
        for item, snapshot in zip(upstream_inputs, referenced, strict=False):
            ref = _snapshot_ref(snapshot)
            snapshot_bindings.append(SnapshotInputBinding(item.input_name, ref))
            canonical_inputs.append(
                CanonicalInputRef(
                    CanonicalInputKind.DATASET_SNAPSHOT,
                    snapshot.id,
                    ref.manifest_hash,
                )
            )
        missing_required = len(referenced) < sum(item.required for item in upstream_inputs)
        if missing_required:
            raise TaskOperationFailure(
                RunErrorCode.INVALID_REQUEST,
                "transform 缺少冻结上游 Snapshot 输入。",
            )
        started = self._clock()
        result = self._runner.execute(
            MaterializationExecutionRequest(
                execution_id=_id(context.claim.task.id, "materialization-execution"),
                asset=MaterializationAssetRef(asset.id, asset.asset_key),
                contract=MaterializationContractRef(
                    contract.id,
                    contract.version,
                    contract.schema_hash,
                ),
                definition=MaterializationDefinitionRef(
                    definition.id,
                    definition.code,
                    definition.version,
                    definition.definition_hash,
                ),
                scope=partition.scope,
                clock=RunClock(started, started + timedelta(minutes=15)),
                raw_inputs=tuple(raw_bindings),
                upstream_inputs=tuple(snapshot_bindings),
                verify_determinism=definition.deterministic,
            )
        )
        return result, definition, tuple(sorted(set(canonical_inputs)))

    def _raw_ids(self, run_id: str, partition_id: str | None) -> tuple[str, ...]:
        with self._factory() as unit_of_work:
            tasks = tuple(unit_of_work.data_task_runs.list_for_run(run_id))
            events = tuple(
                event
                for task in tasks
                if task.run_partition_id == partition_id
                and task.task_kind is DataTaskKind.EXTRACT_RAW
                for event in unit_of_work.extraction_events.list_for_task(task.id)
            )
        return tuple(
            sorted(
                {
                    event.raw_object_id
                    for event in events
                    if event.raw_object_id is not None
                }
            )
        )

    def _raw_ref(self, raw_id: str) -> RawObjectInputRef:
        with self._factory() as unit_of_work:
            raw = unit_of_work.raw_objects.get(raw_id)
            events = tuple(unit_of_work.extraction_events.list_for_raw_object(raw_id))
        if raw is None or raw.schema_fingerprint is None:
            raise TaskOperationFailure(
                RunErrorCode.SOURCE_SCHEMA_CHANGED,
                "RawObject 缺少 schema fingerprint。",
            )
        row_count = sum(event.row_count or 0 for event in events)
        return RawObjectInputRef(
            raw_object_id=raw.id,
            content_hash=raw.sha256,
            schema_fingerprint=raw.schema_fingerprint,
            byte_size=raw.byte_size,
            row_count=row_count,
            media_type=raw.media_type,
            content_encoding=raw.content_encoding,
        )

    def _ensure_materialization(
        self,
        run: DataRun,
        definition: MaterializationDefinition,
    ) -> AssetMaterialization:
        materialization_id = _id(run.id, f"asset-materialization:{definition.id}")
        with self._factory() as unit_of_work:
            current = unit_of_work.asset_materializations.get(materialization_id)
            if current is None:
                current = AssetMaterialization(
                    id=materialization_id,
                    run_id=run.id,
                    data_asset_id=run.data_asset_id,
                    data_contract_id=run.data_contract_id,
                    quality_policy_version_id=run.quality_policy_version_id,
                    materialization_definition_id=definition.id,
                    status=AssetMaterializationStatus.PENDING,
                    coverage=None,
                    partition_manifest_uri=None,
                    partition_manifest_hash=None,
                    row_count=0,
                    byte_count=0,
                    file_count=0,
                    schema_hash=None,
                    input_hash=None,
                    final_check_summary={},
                    created_at=self._clock(),
                    finalized_at=None,
                    lock_version=1,
                )
                unit_of_work.asset_materializations.add(current)
                unit_of_work.commit()
        if current.status is AssetMaterializationStatus.PENDING:
            with self._factory() as unit_of_work:
                pending = unit_of_work.asset_materializations.get(materialization_id)
                assert pending is not None
                writing = pending.transition(
                    AssetMaterializationStatus.WRITING,
                    occurred_at=self._clock(),
                )
                if not unit_of_work.asset_materializations.update_state(
                    writing,
                    expected_lock_version=pending.lock_version,
                ):
                    raise RuntimeError("AssetMaterialization writing CAS 失败。")
                unit_of_work.commit()
                return writing
        return current

    def _materializations(self, run_id: str) -> tuple[AssetMaterialization, ...]:
        with self._factory() as unit_of_work:
            return tuple(unit_of_work.asset_materializations.list_for_run(run_id))

    def _partitions(self, run_id: str) -> tuple[RunPartition, ...]:
        with self._factory() as unit_of_work:
            return tuple(unit_of_work.run_partitions.list_for_run(run_id))

    def _referenced_snapshots(self, run: DataRun) -> tuple[DatasetSnapshot, ...]:
        snapshots: list[DatasetSnapshot] = []
        with self._factory() as unit_of_work:
            for value in run.frozen_input_refs:
                prefix, separator, reference_id = value.partition(":")
                if not separator:
                    continue
                if prefix in {"dataset_snapshot", "snapshot"}:
                    snapshot = unit_of_work.dataset_snapshots.get(reference_id)
                elif prefix == "asset_release":
                    release = unit_of_work.asset_releases.get(reference_id)
                    snapshot = (
                        None
                        if release is None
                        else unit_of_work.dataset_snapshots.get(release.snapshot_id)
                    )
                else:
                    snapshot = None
                if snapshot is not None and snapshot not in snapshots:
                    snapshots.append(snapshot)
        return tuple(snapshots)

    def _referenced_snapshot(self, run: DataRun) -> DatasetSnapshot | None:
        values = self._referenced_snapshots(run)
        return values[0] if values else None

    def _release_for_run(self, run: DataRun) -> AssetRelease | None:
        release_id = _id(run.id, f"asset-release:{_release_channel(run).value}")
        with self._factory() as unit_of_work:
            return unit_of_work.asset_releases.get(release_id)

    def _source_code(self, partition: RunPartition) -> object | None:
        with self._factory() as unit_of_work:
            source = (
                None
                if partition.source_id is None
                else unit_of_work.sources.get(partition.source_id)
            )
        return None if source is None else source.connector_code

    def _source_revision(self, partition: RunPartition) -> int:
        with self._factory() as unit_of_work:
            source = (
                None
                if partition.source_id is None
                else unit_of_work.sources.get(partition.source_id)
            )
        return 1 if source is None else source.connector_revision


def _id(namespace: str, label: str) -> str:
    return str(uuid5(UUID(namespace), label))


def _release_channel(run: DataRun) -> ReleaseChannel:
    value = run.trigger_context.get("release_channel", ReleaseChannel.RESEARCH.value)
    try:
        return ReleaseChannel(str(value))
    except ValueError:
        raise TaskOperationFailure(
            RunErrorCode.INVALID_REQUEST,
            "trigger_context.release_channel 无效。",
        ) from None


def _execution_budget(run: DataRun) -> Mapping[str, object]:
    value = run.trigger_context.get("execution_budget", {})
    if not isinstance(value, Mapping):
        raise TaskOperationFailure(
            RunErrorCode.INVALID_REQUEST,
            "trigger_context.execution_budget 无效。",
        )
    return value


def _budget_int(
    budget: Mapping[str, object],
    key: str,
    default: int,
) -> int:
    value = budget.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise TaskOperationFailure(
            RunErrorCode.INVALID_REQUEST,
            f"execution_budget.{key} 必须是正整数。",
        )
    return value


def _source_parameters(
    request_mapping: Mapping[str, object],
    *,
    run: DataRun,
    partition: RunPartition,
) -> Mapping[str, object]:
    parameters = run.trigger_context.get("parameters", {})
    result = dict(parameters) if isinstance(parameters, Mapping) else {}
    for source_path, destination in request_mapping.items():
        if isinstance(destination, str) and destination.startswith("run.parameters."):
            key = destination.removeprefix("run.parameters.")
            if key in result:
                result[source_path] = result[key]
        elif source_path == "time_range.start" and isinstance(destination, str):
            result[destination] = partition.scope.time_range.start.strftime("%Y%m%d")
        elif source_path == "time_range.end" and isinstance(destination, str):
            result[destination] = partition.scope.time_range.end.strftime("%Y%m%d")
        elif source_path == "instrument_id" and isinstance(destination, str):
            identifier = (
                partition.scope.entity_ids[0]
                if partition.scope.entity_ids
                else dict(partition.partition_key.dimensions).get("instrument_id")
            )
            if identifier is not None:
                result[destination.rsplit(".", 1)[-1]] = identifier
        elif isinstance(destination, (str, int, float, bool)):
            result[source_path] = destination
    return result


def _batch_time_range(
    batches: tuple[pa.RecordBatch, ...],
    field_name: str,
    *,
    fallback: TimeRange,
) -> TimeRange:
    values: list[datetime] = []
    for batch in batches:
        index = batch.schema.get_field_index(field_name)
        if index < 0:
            return fallback
        values.extend(
            value
            for value in batch.column(index).to_pylist()
            if isinstance(value, datetime)
        )
    if not values:
        return fallback
    start = min(values)
    end = max(values)
    if start.tzinfo is None or start.utcoffset() is None:
        start = start.replace(tzinfo=UTC)
    if end.tzinfo is None or end.utcoffset() is None:
        end = end.replace(tzinfo=UTC)
    if end <= start:
        end = start + timedelta(microseconds=1)
    return TimeRange(start, end)


def _snapshot_ref(snapshot: DatasetSnapshot) -> SnapshotInputRef:
    manifest_hash = snapshot.manifest_hash
    if manifest_hash is None:
        raise ValueError("DatasetSnapshot 缺少 manifest hash。")
    return SnapshotInputRef(
        snapshot_id=snapshot.id,
        data_asset_id=snapshot.data_asset_id,
        manifest_hash=manifest_hash,
        schema_hash=snapshot.schema_hash,
        row_count=snapshot.row_count,
    )


def _error_code(task_kind: DataTaskKind) -> RunErrorCode:
    return {
        DataTaskKind.EXTRACT_RAW: RunErrorCode.SOURCE_UNAVAILABLE,
        DataTaskKind.COMMIT_RAW: RunErrorCode.RAW_PERSIST_FAILED,
        DataTaskKind.TRANSFORM: RunErrorCode.TRANSFORM_FAILED,
        DataTaskKind.RUN_ASSET_CHECKS: RunErrorCode.QUALITY_BLOCKED,
        DataTaskKind.COMMIT_CANONICAL: RunErrorCode.CANONICAL_COMMIT_FAILED,
        DataTaskKind.PUBLISH_ASSET_RELEASE: RunErrorCode.RELEASE_CONFLICT,
        DataTaskKind.ADVANCE_WATERMARK: RunErrorCode.INTERNAL_ERROR,
    }.get(task_kind, RunErrorCode.INTERNAL_ERROR)


__all__ = ("ProductionDataPlaneTaskExecutor",)
