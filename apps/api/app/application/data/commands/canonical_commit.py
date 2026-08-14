"""Contract/AssetCheck 通过后的 canonical Parquet 提交与 quarantine 隔离。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol
from uuid import UUID, uuid5

import pyarrow as pa

from app.application.data.contract_preflight import (
    ArrowContractPreflight,
    ContractPreflightReport,
)
from app.application.data.materialization_runner import MaterializationDefinitionRef
from app.application.data.quality_runner import (
    AssetCheckRunner,
    EvaluatedAssetCheck,
    QualityGateDecision,
    QualityGateEvaluator,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPersistenceError,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data.assets import DataContract, DataLayer
from app.domain.data.canonical import (
    ContentHash,
    canonical_json_bytes,
    stable_hash,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import AssetKey, ContractVersion
from app.domain.data.materialization_facts import (
    AssetMaterialization,
    CanonicalInputRef,
    CanonicalPartition,
)
from app.domain.data.materializations import MaterializationDefinition
from app.domain.data.quality import (
    AssetCheckDefinition,
    AssetCheckExecutionPhase,
    AssetCheckResult,
    AssetCheckTargetKind,
    QualityEvidenceKind,
    QualityEvidenceRef,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
)
from app.domain.data.scope import (
    DataScope,
    PartitionKey,
    ReleaseChannel,
    TimeRange,
)
from app.domain.data.source_replicas import SourceReplicaStorageProfile
from app.domain.data.state_machines import (
    AssetMaterializationStatus,
    DefinitionStatus,
)

_PUBLISHED_STATUSES = frozenset(
    {
        DefinitionStatus.ACTIVE,
        DefinitionStatus.DEPRECATED,
        DefinitionStatus.RETIRED,
    }
)


class CanonicalCommitError(RuntimeError):
    pass


class CanonicalContextError(CanonicalCommitError):
    pass


class CanonicalStorageError(CanonicalCommitError):
    pass


class CanonicalPersistenceError(CanonicalCommitError):
    pass


class CanonicalArtifactKind(StrEnum):
    PARQUET = "parquet"
    PARTITION_MANIFEST = "partition_manifest"


class CanonicalDisposition(StrEnum):
    CANONICAL = "canonical"
    QUARANTINE = "quarantine"


@dataclass(frozen=True, slots=True)
class CanonicalParquetStageRequest:
    partition_id: str
    disposition: CanonicalDisposition
    batches: tuple[pa.RecordBatch, ...] = field(repr=False)
    contract_id: str
    contract_version: int
    contract_schema_hash: ContentHash
    contract_definition_hash: ContentHash
    partition_key_hash: ContentHash
    max_bytes: int
    data_layer: DataLayer = DataLayer.STANDARD
    storage_policy_hash: ContentHash | None = None


@dataclass(frozen=True, slots=True)
class CanonicalManifestStageRequest:
    partition_id: str
    disposition: CanonicalDisposition
    body: bytes = field(repr=False)
    max_bytes: int


@dataclass(frozen=True, slots=True)
class StagedCanonicalArtifact:
    staging_key: str
    object_key: str
    object_uri: str
    kind: CanonicalArtifactKind
    disposition: CanonicalDisposition
    file_hash: ContentHash
    byte_size: int
    row_count: int | None
    arrow_schema_hash: ContentHash | None


@dataclass(frozen=True, slots=True)
class CommittedCanonicalArtifact:
    object_key: str
    object_uri: str
    reused: bool


class CanonicalObjectStore(Protocol):
    """Parquet/manifest 都先写 staging，再以不可覆盖方式原子提交。"""

    def stage_parquet(
        self,
        request: CanonicalParquetStageRequest,
    ) -> StagedCanonicalArtifact: ...

    def stage_manifest(
        self,
        request: CanonicalManifestStageRequest,
    ) -> StagedCanonicalArtifact: ...

    def commit(
        self,
        staged: StagedCanonicalArtifact,
    ) -> CommittedCanonicalArtifact: ...

    def abort(self, staging_key: str) -> None: ...


@dataclass(frozen=True, slots=True)
class CanonicalCommitRequest:
    partition_id: str
    asset_materialization_id: str
    run_id: str
    run_partition_id: str
    task_run_id: str
    data_asset_id: str
    asset_key: AssetKey
    data_contract_id: str
    contract_version: ContractVersion
    contract_schema_hash: ContentHash
    contract_definition_hash: ContentHash
    quality_policy_version_id: str
    quality_policy_version: int
    quality_policy_hash: ContentHash
    definition: MaterializationDefinitionRef
    batches: tuple[pa.RecordBatch, ...] = field(repr=False)
    inputs: tuple[CanonicalInputRef, ...]
    partition_key: PartitionKey
    coverage: DataScope
    effective_time_range: TimeRange
    known_time_range: TimeRange
    ingested_time_range: TimeRange
    source_provenance: tuple[Mapping[str, object], ...]
    release_channel: ReleaseChannel
    max_parquet_bytes: int = 512 * 1024 * 1024
    max_manifest_bytes: int = 4 * 1024 * 1024
    finalize_materialization: bool = True
    data_layer: DataLayer = DataLayer.STANDARD

    def __post_init__(self) -> None:
        for field_name in (
            "partition_id",
            "asset_materialization_id",
            "run_id",
            "run_partition_id",
            "task_run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise TypeError(f"{field_name} 必须是字符串。")
            try:
                UUID(value)
            except (AttributeError, ValueError):
                raise ValueError(f"{field_name} 必须是规范 UUID。") from None
        if not isinstance(self.asset_key, AssetKey):
            raise TypeError("asset_key 必须是 AssetKey。")
        if not isinstance(self.contract_version, ContractVersion):
            raise TypeError("contract_version 必须是 ContractVersion。")
        for field_name in (
            "contract_schema_hash",
            "contract_definition_hash",
            "quality_policy_hash",
        ):
            if not isinstance(getattr(self, field_name), ContentHash):
                raise TypeError(f"{field_name} 必须是 ContentHash。")
        if (
            isinstance(self.quality_policy_version, bool)
            or not isinstance(self.quality_policy_version, int)
            or self.quality_policy_version < 1
        ):
            raise ValueError("quality_policy_version 必须是正整数。")
        if not isinstance(self.definition, MaterializationDefinitionRef):
            raise TypeError("definition 必须是 MaterializationDefinitionRef。")
        batches = tuple(self.batches)
        inputs = tuple(self.inputs)
        provenance = tuple(
            freeze_non_secret_json(
                item,
                field="canonical_commit.source_provenance",
            )
            for item in self.source_provenance
        )
        if not batches or any(not isinstance(item, pa.RecordBatch) for item in batches):
            raise ValueError("batches 必须包含至少一个 pyarrow.RecordBatch。")
        if not inputs or any(not isinstance(item, CanonicalInputRef) for item in inputs):
            raise ValueError("inputs 必须包含至少一个 CanonicalInputRef。")
        if len(inputs) != len({(item.kind, item.object_id) for item in inputs}):
            raise ValueError("inputs 不能重复引用同一对象。")
        if not provenance:
            raise ValueError("source_provenance 不能为空。")
        if not isinstance(self.partition_key, PartitionKey):
            raise TypeError("partition_key 必须是 PartitionKey。")
        if not isinstance(self.coverage, DataScope):
            raise TypeError("coverage 必须是 DataScope。")
        for field_name in (
            "effective_time_range",
            "known_time_range",
            "ingested_time_range",
        ):
            if not isinstance(getattr(self, field_name), TimeRange):
                raise TypeError(f"{field_name} 必须是 TimeRange。")
        if not isinstance(self.release_channel, ReleaseChannel):
            raise TypeError("release_channel 必须是 ReleaseChannel。")
        for field_name in ("max_parquet_bytes", "max_manifest_bytes"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{field_name} 必须是正整数。")
        if not isinstance(self.finalize_materialization, bool):
            raise TypeError("finalize_materialization 必须是 bool。")
        if not isinstance(self.data_layer, DataLayer):
            raise TypeError("data_layer 必须是 DataLayer。")
        object.__setattr__(self, "batches", batches)
        object.__setattr__(self, "inputs", inputs)
        object.__setattr__(self, "source_provenance", provenance)


@dataclass(frozen=True, slots=True)
class CanonicalCommitResult:
    partition: CanonicalPartition
    materialization: AssetMaterialization
    check_results: tuple[AssetCheckResult, ...]
    decision: QualityGateDecision
    disposition: CanonicalDisposition
    idempotent_replay: bool


@dataclass(frozen=True, slots=True)
class _ResolvedContext:
    materialization: AssetMaterialization
    contract: DataContract
    quality_policy: QualityPolicyVersion
    definition: MaterializationDefinition
    checks: tuple[tuple[QualityPolicyCheckSpec, AssetCheckDefinition], ...]


class CanonicalCommitService:
    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        object_store: CanonicalObjectStore,
        check_runner: AssetCheckRunner,
        preflight: ArrowContractPreflight | None = None,
        gate_evaluator: QualityGateEvaluator | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._object_store = object_store
        self._check_runner = check_runner
        self._preflight = preflight or ArrowContractPreflight()
        self._gate_evaluator = gate_evaluator or QualityGateEvaluator()
        self._clock = clock or (lambda: datetime.now(UTC))

    def commit(self, request: CanonicalCommitRequest) -> CanonicalCommitResult:
        replay = self._load_replay(request)
        if replay is not None:
            return replay
        resolved = self._resolve(request)
        report = self._preflight.validate(
            contract=resolved.contract,
            batches=request.batches,
        )
        evaluations = self._check_runner.evaluate(
            contract=resolved.contract,
            batches=request.batches,
            partition_key=request.partition_key,
            coverage=request.coverage,
            checks=resolved.checks,
        )
        decision = self._gate_evaluator.evaluate(
            policy=resolved.quality_policy,
            channel=request.release_channel,
            row_count=report.row_count,
            results=evaluations,
        )
        disposition = (
            CanonicalDisposition.QUARANTINE
            if decision.blocked
            else CanonicalDisposition.CANONICAL
        )

        staged_parquet: StagedCanonicalArtifact | None = None
        staged_manifest: StagedCanonicalArtifact | None = None
        try:
            staged_parquet = self._object_store.stage_parquet(
                CanonicalParquetStageRequest(
                    partition_id=request.partition_id,
                    disposition=disposition,
                    batches=request.batches,
                    contract_id=resolved.contract.id,
                    contract_version=int(resolved.contract.version),
                    contract_schema_hash=request.contract_schema_hash,
                    contract_definition_hash=request.contract_definition_hash,
                    partition_key_hash=stable_hash(request.partition_key),
                    max_bytes=request.max_parquet_bytes,
                    data_layer=request.data_layer,
                    storage_policy_hash=stable_hash(resolved.contract.storage_policy),
                )
            )
            self._validate_staged_parquet(staged_parquet, report)
            self._object_store.commit(staged_parquet)
            check_results = self._build_check_results(
                request=request,
                evaluations=evaluations,
                artifact=staged_parquet,
            )
            quality_summary = self._quality_summary(decision, check_results)
            partition = self._build_partition(
                request=request,
                resolved=resolved,
                report=report,
                artifact=staged_parquet,
                quality_summary=quality_summary,
            )
            manifest_body = canonical_json_bytes(
                {
                    "version": 1,
                    "partition_id": partition.id,
                    "disposition": disposition.value,
                    "data_contract_id": partition.data_contract_id,
                    "data_contract_version": partition.data_contract_version,
                    "data_contract_hash": partition.data_contract_hash,
                    "materialization_definition_id": (
                        partition.materialization_definition_id
                    ),
                    "input_hash": partition.input_hash,
                    "partition_key": partition.partition_key,
                    "coverage_hash": partition.coverage_hash,
                    "arrow_schema_hash": partition.arrow_schema_hash,
                    "file_hash": partition.file_hash,
                    "object_uri": partition.object_uri,
                    "row_count": partition.row_count,
                    "byte_size": partition.byte_size,
                    "quality_summary": partition.quality_summary,
                }
            )
            staged_manifest = self._object_store.stage_manifest(
                CanonicalManifestStageRequest(
                    partition_id=request.partition_id,
                    disposition=disposition,
                    body=manifest_body,
                    max_bytes=request.max_manifest_bytes,
                )
            )
            self._object_store.commit(staged_manifest)
            materialization = self._persist(
                request=request,
                resolved=resolved,
                report=report,
                partition=partition,
                check_results=check_results,
                decision=decision,
                manifest=staged_manifest,
            )
            return CanonicalCommitResult(
                partition=partition,
                materialization=materialization,
                check_results=check_results,
                decision=decision,
                disposition=disposition,
                idempotent_replay=False,
            )
        except CanonicalCommitError:
            raise
        except (DataPersistenceError, OSError) as error:
            replay = self._load_replay(request)
            if replay is not None:
                return replay
            raise CanonicalPersistenceError(
                "canonical 提交未形成数据库可见事实，可用同一 partition_id 安全重试。"
            ) from error
        finally:
            if staged_parquet is not None:
                self._object_store.abort(staged_parquet.staging_key)
            if staged_manifest is not None:
                self._object_store.abort(staged_manifest.staging_key)

    def _resolve(self, request: CanonicalCommitRequest) -> _ResolvedContext:
        with self._uow_factory() as uow:
            materialization = uow.asset_materializations.get(
                request.asset_materialization_id
            )
            contract = uow.data_contracts.get_revision(
                request.asset_key,
                request.contract_version,
            )
            policy = uow.quality_policy_versions.get_revision(
                request.data_contract_id,
                request.quality_policy_version,
            )
            definition = uow.materialization_definitions.get(
                request.definition.materialization_definition_id
            )
            if (
                materialization is None
                or contract is None
                or policy is None
                or definition is None
            ):
                raise CanonicalContextError(
                    "canonical 提交引用的物化、契约、政策或 definition 不存在。"
                )
            self._validate_context(
                request=request,
                materialization=materialization,
                contract=contract,
                policy=policy,
                definition=definition,
            )
            checks: list[
                tuple[QualityPolicyCheckSpec, AssetCheckDefinition]
            ] = []
            for spec in policy.check_specs:
                check = uow.asset_check_definitions.get_revision(
                    spec.asset_check_code,
                    spec.asset_check_version,
                )
                if check is None or check.id != spec.asset_check_definition_id:
                    raise CanonicalContextError(
                        f"质量政策引用的检查 {spec.asset_check_code.value} 不存在或已漂移。"
                    )
                if check.execution_phase is not AssetCheckExecutionPhase.POST_TRANSFORM:
                    continue
                self._validate_check_target(request, check)
                if check.code not in definition.asset_check_codes:
                    raise CanonicalContextError(
                        f"检查 {check.code.value} 未冻结到 MaterializationDefinition。"
                    )
                checks.append((spec, check))
        if not checks:
            raise CanonicalContextError("canonical 提交至少需要一个 post_transform 检查。")
        return _ResolvedContext(
            materialization=materialization,
            contract=contract,
            quality_policy=policy,
            definition=definition,
            checks=tuple(checks),
        )

    @staticmethod
    def _validate_context(
        *,
        request: CanonicalCommitRequest,
        materialization: AssetMaterialization,
        contract: DataContract,
        policy: QualityPolicyVersion,
        definition: MaterializationDefinition,
    ) -> None:
        has_l1_profile = isinstance(contract.storage_policy.get("source_replica"), Mapping)
        if request.data_layer is DataLayer.SOURCE_REPLICA:
            try:
                SourceReplicaStorageProfile.from_contract(contract)
            except (KeyError, TypeError, ValueError) as error:
                raise CanonicalContextError(
                    "source_replica canonical 提交缺少有效 storage profile。"
                ) from error
        elif has_l1_profile:
            raise CanonicalContextError(
                "包含 source_replica storage profile 的契约必须按 L1 提交。"
            )
        if materialization.status is not AssetMaterializationStatus.WRITING:
            raise CanonicalContextError(
                "只有 writing AssetMaterialization 可以提交 canonical 分区。"
            )
        if (
            materialization.id != request.asset_materialization_id
            or materialization.run_id != request.run_id
            or materialization.data_asset_id != request.data_asset_id
            or materialization.data_contract_id != request.data_contract_id
            or materialization.quality_policy_version_id
            != request.quality_policy_version_id
            or materialization.materialization_definition_id
            != request.definition.materialization_definition_id
        ):
            raise CanonicalContextError("AssetMaterialization 冻结上下文与请求不一致。")
        if (
            contract.id != request.data_contract_id
            or contract.data_asset_id != request.data_asset_id
            or contract.version != request.contract_version
            or contract.schema_hash != request.contract_schema_hash
            or contract.definition_hash != request.contract_definition_hash
            or contract.status not in _PUBLISHED_STATUSES
        ):
            raise CanonicalContextError("DataContract 冻结版本、hash 或状态不一致。")
        if (
            policy.id != request.quality_policy_version_id
            or policy.data_contract_id != request.data_contract_id
            or policy.version != request.quality_policy_version
            or policy.definition_hash != request.quality_policy_hash
            or policy.status not in _PUBLISHED_STATUSES
        ):
            raise CanonicalContextError("QualityPolicyVersion 冻结版本、hash 或状态不一致。")
        if (
            definition.id != request.definition.materialization_definition_id
            or definition.code != request.definition.code
            or definition.version != request.definition.version
            or definition.definition_hash != request.definition.definition_hash
            or definition.data_contract_id != request.data_contract_id
            or definition.status not in _PUBLISHED_STATUSES
        ):
            raise CanonicalContextError(
                "MaterializationDefinition 冻结版本、hash 或状态不一致。"
            )

    @staticmethod
    def _validate_check_target(
        request: CanonicalCommitRequest,
        check: AssetCheckDefinition,
    ) -> None:
        if check.status not in _PUBLISHED_STATUSES:
            raise CanonicalContextError(
                f"检查 {check.code.value} 尚未发布，不能执行。"
            )
        if check.target_kind is AssetCheckTargetKind.ASSET:
            expected = request.data_asset_id
            actual = check.target_ref.get("data_asset_id")
        elif check.target_kind is AssetCheckTargetKind.MATERIALIZATION:
            expected = request.definition.materialization_definition_id
            actual = check.target_ref.get("materialization_definition_id")
        else:
            raise CanonicalContextError(
                f"post_transform 不接受 {check.target_kind.value} 类型检查。"
            )
        if actual != expected:
            raise CanonicalContextError(
                f"检查 {check.code.value} 的 target_ref 与冻结上下文不一致。"
            )

    @staticmethod
    def _validate_staged_parquet(
        artifact: StagedCanonicalArtifact,
        report: ContractPreflightReport,
    ) -> None:
        if (
            artifact.kind is not CanonicalArtifactKind.PARQUET
            or artifact.row_count != report.row_count
            or artifact.arrow_schema_hash != report.arrow_schema_hash
            or artifact.byte_size < 1
        ):
            raise CanonicalStorageError("Parquet 暂存证据与 schema preflight 不一致。")

    def _build_check_results(
        self,
        *,
        request: CanonicalCommitRequest,
        evaluations: tuple[EvaluatedAssetCheck, ...],
        artifact: StagedCanonicalArtifact,
    ) -> tuple[AssetCheckResult, ...]:
        now = self._clock()
        results: list[AssetCheckResult] = []
        namespace = UUID(request.partition_id)
        for evaluation in evaluations:
            result_id = str(uuid5(namespace, evaluation.definition.id))
            evidence = QualityEvidenceRef(
                kind=QualityEvidenceKind.CANONICAL_PARTITION,
                reference=request.partition_id,
                content_hash=artifact.file_hash,
                metadata={
                    "object_uri": artifact.object_uri,
                    "disposition": artifact.disposition.value,
                    "evaluator_evidence": evaluation.evidence,
                },
            )
            results.append(
                AssetCheckResult(
                    id=result_id,
                    asset_check_definition_id=evaluation.definition.id,
                    quality_policy_version_id=request.quality_policy_version_id,
                    data_asset_id=request.data_asset_id,
                    data_contract_id=request.data_contract_id,
                    run_id=request.run_id,
                    asset_materialization_id=request.asset_materialization_id,
                    partition_key=request.partition_key,
                    status=evaluation.status,
                    severity=evaluation.severity,
                    metrics=evaluation.metrics,
                    findings=evaluation.findings,
                    evidence_refs=(evidence,),
                    result_message=evaluation.result_message,
                    started_at=now,
                    completed_at=now,
                )
            )
        return tuple(results)

    @staticmethod
    def _quality_summary(
        decision: QualityGateDecision,
        results: tuple[AssetCheckResult, ...],
    ) -> Mapping[str, object]:
        return MappingProxyType(
            {
                **dict(decision.summary),
                "check_results": [
                    {
                        "id": result.id,
                        "definition_id": result.asset_check_definition_id,
                        "status": result.status.value,
                        "severity": result.severity.value,
                        "result_hash": result.result_hash,
                    }
                    for result in results
                ],
            }
        )

    def _build_partition(
        self,
        *,
        request: CanonicalCommitRequest,
        resolved: _ResolvedContext,
        report: ContractPreflightReport,
        artifact: StagedCanonicalArtifact,
        quality_summary: Mapping[str, object],
    ) -> CanonicalPartition:
        definition_hash = resolved.definition.definition_hash
        contract_hash = resolved.contract.definition_hash
        if definition_hash is None or contract_hash is None:
            raise CanonicalContextError("已发布 contract/definition 缺少内容 hash。")
        return CanonicalPartition(
            id=request.partition_id,
            asset_materialization_id=request.asset_materialization_id,
            run_id=request.run_id,
            run_partition_id=request.run_partition_id,
            created_by_task_run_id=request.task_run_id,
            data_asset_id=request.data_asset_id,
            data_contract_id=request.data_contract_id,
            data_contract_version=int(request.contract_version),
            data_contract_hash=contract_hash,
            materialization_definition_id=resolved.definition.id,
            materialization_code=resolved.definition.code,
            materialization_version=resolved.definition.version,
            materialization_definition_hash=definition_hash,
            transform_code_hash=resolved.definition.code_hash,
            inputs=request.inputs,
            partition_key=request.partition_key,
            coverage=request.coverage,
            statistics={
                "batch_count": report.batch_count,
                "row_count": report.row_count,
                "null_counts": dict(report.null_counts),
            },
            arrow_schema_hash=report.arrow_schema_hash,
            file_hash=artifact.file_hash,
            object_uri=artifact.object_uri,
            row_count=report.row_count,
            byte_size=artifact.byte_size,
            effective_time_range=request.effective_time_range,
            known_time_range=request.known_time_range,
            ingested_time_range=request.ingested_time_range,
            source_provenance=request.source_provenance,
            quality_summary=quality_summary,
            created_at=self._clock(),
        )

    def _persist(
        self,
        *,
        request: CanonicalCommitRequest,
        resolved: _ResolvedContext,
        report: ContractPreflightReport,
        partition: CanonicalPartition,
        check_results: tuple[AssetCheckResult, ...],
        decision: QualityGateDecision,
        manifest: StagedCanonicalArtifact,
    ) -> AssetMaterialization:
        if manifest.kind is not CanonicalArtifactKind.PARTITION_MANIFEST:
            raise CanonicalStorageError("partition manifest artifact 类型错误。")
        with self._uow_factory() as uow:
            current = uow.asset_materializations.get(
                request.asset_materialization_id
            )
            if current is None or current != resolved.materialization:
                raise DataConcurrencyError("AssetMaterialization 在写入期间发生变化。")
            for result in check_results:
                uow.asset_check_results.append(result)
            uow.canonical_partitions.append(partition)
            if not request.finalize_materialization:
                uow.commit()
                return current
            validating = current.transition(
                AssetMaterializationStatus.VALIDATING,
                occurred_at=self._clock(),
                coverage=request.coverage,
                partition_manifest_uri=manifest.object_uri,
                partition_manifest_hash=manifest.file_hash,
                row_count=report.row_count,
                byte_count=partition.byte_size,
                file_count=1,
                schema_hash=report.arrow_schema_hash,
                input_hash=stable_hash(request.inputs),
            )
            if not uow.asset_materializations.update_state(
                validating,
                expected_lock_version=current.lock_version,
            ):
                raise DataConcurrencyError("AssetMaterialization writing CAS 失败。")
            target = (
                AssetMaterializationStatus.QUARANTINED
                if decision.blocked
                else AssetMaterializationStatus.COMMITTED
            )
            terminal = validating.transition(
                target,
                occurred_at=self._clock(),
                final_check_summary=partition.quality_summary,
            )
            if not uow.asset_materializations.update_state(
                terminal,
                expected_lock_version=validating.lock_version,
            ):
                raise DataConcurrencyError("AssetMaterialization quality CAS 失败。")
            uow.commit()
        return terminal

    def _load_replay(
        self,
        request: CanonicalCommitRequest,
    ) -> CanonicalCommitResult | None:
        with self._uow_factory() as uow:
            partition = uow.canonical_partitions.get(request.partition_id)
            if partition is None:
                return None
            materialization = uow.asset_materializations.get(
                request.asset_materialization_id
            )
            if materialization is None:
                raise CanonicalContextError(
                    "CanonicalPartition 存在但 AssetMaterialization 缺失。"
                )
            if (
                partition.asset_materialization_id
                != request.asset_materialization_id
                or partition.run_id != request.run_id
                or partition.data_asset_id != request.data_asset_id
                or partition.data_contract_id != request.data_contract_id
                or partition.materialization_definition_id
                != request.definition.materialization_definition_id
                or partition.inputs != tuple(sorted(request.inputs))
                or partition.partition_key != request.partition_key
            ):
                raise CanonicalContextError(
                    "partition_id 已被不同冻结上下文使用。"
                )
            allowed_statuses = {
                AssetMaterializationStatus.COMMITTED,
                AssetMaterializationStatus.QUARANTINED,
            }
            if not request.finalize_materialization:
                allowed_statuses.add(AssetMaterializationStatus.WRITING)
            if materialization.status not in allowed_statuses:
                raise CanonicalContextError(
                    "CanonicalPartition 已存在但物化状态与提交模式不一致。"
                )
            check_results = tuple(
                uow.asset_check_results.list_for_materialization(
                    request.asset_materialization_id
                )
            )
        blocked = (
            materialization.status is AssetMaterializationStatus.QUARANTINED
            or bool(partition.quality_summary.get("blocked", False))
        )
        decision = QualityGateDecision(
            blocked=blocked,
            summary=(
                materialization.final_check_summary
                if materialization.final_check_summary
                else partition.quality_summary
            ),
        )
        return CanonicalCommitResult(
            partition=partition,
            materialization=materialization,
            check_results=check_results,
            decision=decision,
            disposition=(
                CanonicalDisposition.QUARANTINE
                if blocked
                else CanonicalDisposition.CANONICAL
            ),
            idempotent_replay=True,
        )


@dataclass(frozen=True, slots=True)
class FinalizeAssetMaterializationRequest:
    asset_materialization_id: str
    expected_partition_count: int
    max_manifest_bytes: int = 4 * 1024 * 1024

    def __post_init__(self) -> None:
        try:
            UUID(self.asset_materialization_id)
        except (AttributeError, ValueError):
            raise ValueError("asset_materialization_id 必须是规范 UUID。") from None
        for field_name in ("expected_partition_count", "max_manifest_bytes"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{field_name} 必须是正整数。")


@dataclass(frozen=True, slots=True)
class FinalizeAssetMaterializationResult:
    materialization: AssetMaterialization
    partitions: tuple[CanonicalPartition, ...]
    idempotent_replay: bool


class AssetMaterializationFinalizer:
    """聚合多分区 canonical 事实，并一次性冻结物化级输出证据。"""

    def __init__(
        self,
        *,
        uow_factory: DataPlatformUnitOfWorkFactory,
        object_store: CanonicalObjectStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._object_store = object_store
        self._clock = clock or (lambda: datetime.now(UTC))

    def finalize(
        self,
        request: FinalizeAssetMaterializationRequest,
    ) -> FinalizeAssetMaterializationResult:
        with self._uow_factory() as uow:
            materialization = uow.asset_materializations.get(
                request.asset_materialization_id
            )
            partitions = tuple(
                uow.canonical_partitions.list_for_materialization(
                    request.asset_materialization_id
                )
            )
        if materialization is None:
            raise CanonicalContextError("AssetMaterialization 不存在。")
        if materialization.status in {
            AssetMaterializationStatus.COMMITTED,
            AssetMaterializationStatus.QUARANTINED,
        }:
            return FinalizeAssetMaterializationResult(
                materialization=materialization,
                partitions=partitions,
                idempotent_replay=True,
            )
        if materialization.status is not AssetMaterializationStatus.WRITING:
            raise CanonicalContextError("AssetMaterialization 不处于 writing。")
        if len(partitions) != request.expected_partition_count:
            raise CanonicalContextError(
                "CanonicalPartition 数量与 RunPartition 计划不一致。"
            )
        schema_hashes = {item.arrow_schema_hash for item in partitions}
        if len(schema_hashes) != 1:
            raise CanonicalContextError("同一物化的分区 Arrow schema 不一致。")
        blocked = any(
            bool(item.quality_summary.get("blocked", False))
            for item in partitions
        )
        disposition = (
            CanonicalDisposition.QUARANTINE
            if blocked
            else CanonicalDisposition.CANONICAL
        )
        body = canonical_json_bytes(
            {
                "version": 1,
                "asset_materialization_id": materialization.id,
                "run_id": materialization.run_id,
                "disposition": disposition.value,
                "partitions": [
                    {
                        "partition_id": item.id,
                        "partition_key": item.partition_key,
                        "file_hash": item.file_hash,
                        "object_uri": item.object_uri,
                        "row_count": item.row_count,
                        "byte_size": item.byte_size,
                        "quality_summary": item.quality_summary,
                    }
                    for item in sorted(partitions, key=lambda value: str(value.partition_key))
                ],
            }
        )
        staged = self._object_store.stage_manifest(
            CanonicalManifestStageRequest(
                partition_id=materialization.id,
                disposition=disposition,
                body=body,
                max_bytes=request.max_manifest_bytes,
            )
        )
        try:
            self._object_store.commit(staged)
            coverage = DataScope(
                time_range=TimeRange(
                    min(item.coverage.time_range.start for item in partitions),
                    max(item.coverage.time_range.end for item in partitions),
                ),
                partitions=tuple(
                    partition_key
                    for item in partitions
                    for partition_key in item.coverage.partitions
                ),
                entity_ids=tuple(
                    entity_id
                    for item in partitions
                    for entity_id in item.coverage.entity_ids
                ),
            )
            summary = {
                "blocked": blocked,
                "decision": "block" if blocked else "allow",
                "partition_count": len(partitions),
                "blocked_partition_count": sum(
                    bool(item.quality_summary.get("blocked", False))
                    for item in partitions
                ),
            }
            with self._uow_factory() as uow:
                current = uow.asset_materializations.get(materialization.id)
                if current is None:
                    raise CanonicalContextError("AssetMaterialization 已不存在。")
                if current.status in {
                    AssetMaterializationStatus.COMMITTED,
                    AssetMaterializationStatus.QUARANTINED,
                }:
                    return FinalizeAssetMaterializationResult(
                        materialization=current,
                        partitions=partitions,
                        idempotent_replay=True,
                    )
                if current != materialization:
                    raise DataConcurrencyError("AssetMaterialization 汇总期间发生变化。")
                validating = current.transition(
                    AssetMaterializationStatus.VALIDATING,
                    occurred_at=self._clock(),
                    coverage=coverage,
                    partition_manifest_uri=staged.object_uri,
                    partition_manifest_hash=staged.file_hash,
                    row_count=sum(item.row_count for item in partitions),
                    byte_count=sum(item.byte_size for item in partitions),
                    file_count=len(partitions),
                    schema_hash=next(iter(schema_hashes)),
                    input_hash=stable_hash(
                        tuple(
                            sorted(
                                {
                                    input_ref
                                    for item in partitions
                                    for input_ref in item.inputs
                                }
                            )
                        )
                    ),
                )
                if not uow.asset_materializations.update_state(
                    validating,
                    expected_lock_version=current.lock_version,
                ):
                    raise DataConcurrencyError("AssetMaterialization validating CAS 失败。")
                terminal = validating.transition(
                    (
                        AssetMaterializationStatus.QUARANTINED
                        if blocked
                        else AssetMaterializationStatus.COMMITTED
                    ),
                    occurred_at=self._clock(),
                    final_check_summary=summary,
                )
                if not uow.asset_materializations.update_state(
                    terminal,
                    expected_lock_version=validating.lock_version,
                ):
                    raise DataConcurrencyError("AssetMaterialization 终态 CAS 失败。")
                uow.commit()
            return FinalizeAssetMaterializationResult(
                materialization=terminal,
                partitions=partitions,
                idempotent_replay=False,
            )
        finally:
            self._object_store.abort(staged.staging_key)
