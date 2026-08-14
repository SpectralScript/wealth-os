"""L1 来源副本覆盖证据的幂等登记与复用查询命令。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from app.application.data.fixed_partition_planning import (
    FixedPartitionDemandPlan,
    plan_fixed_partition_demand,
    plan_fixed_partition_scopes,
)
from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    CanonicalPartition,
    ContentHash,
    DataLayer,
    DataScope,
    RunPartition,
    RunPartitionStatus,
    SourceReplicaCoverageEvidence,
    SourceReplicaCoverageExpectation,
    SourceReplicaCoverageStatus,
    SourceReplicaStorageProfile,
    stable_hash,
)


class SourceReplicaStorageError(RuntimeError):
    """L1 存储上下文或覆盖证据不满足提交条件。"""


class SourceReplicaStorageNotFoundError(SourceReplicaStorageError):
    """L1 证据所引用的冻结上下文不存在。"""


class SourceReplicaStorageConflictError(SourceReplicaStorageError):
    """相同幂等身份已对应不同 L1 证据。"""


@dataclass(frozen=True, slots=True)
class RecordSourceReplicaCoverageRequest:
    run_partition_id: str
    materialization_fingerprint: ContentHash
    status: SourceReplicaCoverageStatus
    canonical_partition_id: str | None
    row_count: int
    observed_watermark: datetime | None
    fresh_until: datetime
    recorded_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.run_partition_id, str) or not self.run_partition_id:
            raise ValueError("run_partition_id 不能为空。")
        if not isinstance(self.materialization_fingerprint, ContentHash):
            raise TypeError("materialization_fingerprint 必须是 ContentHash。")
        if not isinstance(self.status, SourceReplicaCoverageStatus):
            raise TypeError("status 必须是 SourceReplicaCoverageStatus。")
        if isinstance(self.row_count, bool) or not isinstance(self.row_count, int):
            raise TypeError("row_count 必须是整数。")
        _validate_aware(self.observed_watermark, field="observed_watermark")
        _validate_aware(self.fresh_until, field="fresh_until", required=True)
        _validate_aware(self.recorded_at, field="recorded_at", required=True)
        if self.fresh_until <= self.recorded_at:
            raise ValueError("fresh_until 必须晚于 recorded_at。")


@dataclass(frozen=True, slots=True)
class SourceReplicaCoverageLookup:
    data_asset_id: str
    data_contract_id: str
    source_stream_id: str
    scope: DataScope
    materialization_fingerprint: ContentHash
    at: datetime

    def __post_init__(self) -> None:
        for field_name in ("data_asset_id", "data_contract_id", "source_stream_id"):
            if not isinstance(getattr(self, field_name), str) or not getattr(self, field_name):
                raise ValueError(f"{field_name} 不能为空。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        if not isinstance(self.materialization_fingerprint, ContentHash):
            raise TypeError("materialization_fingerprint 必须是 ContentHash。")
        _validate_aware(self.at, field="at", required=True)


def _validate_aware(
    value: datetime | None,
    *,
    field: str,
    required: bool = False,
) -> None:
    if value is None:
        if required:
            raise ValueError(f"{field} 不能为空。")
        return
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} 必须带明确时区。")


class SourceReplicaCoverageService:
    """在短事务中登记覆盖；外部请求和 Parquet 写入必须在调用前完成。"""

    def __init__(self, unit_of_work_factory: DataPlatformUnitOfWorkFactory) -> None:
        self._unit_of_work_factory = unit_of_work_factory

    def record(
        self,
        request: RecordSourceReplicaCoverageRequest,
    ) -> SourceReplicaCoverageEvidence:
        with self._unit_of_work_factory() as uow:
            partition = uow.run_partitions.get(request.run_partition_id)
            if partition is None:
                raise SourceReplicaStorageNotFoundError("RunPartition 不存在。")
            if partition.status is not RunPartitionStatus.SUCCEEDED:
                raise SourceReplicaStorageError("只有 succeeded RunPartition 可以登记 L1 覆盖。")
            if partition.source_id is None or partition.source_stream_id is None:
                raise SourceReplicaStorageError("RunPartition 未冻结 Source/SourceStream。")
            run = uow.data_runs.get(partition.run_id)
            if run is None:
                raise SourceReplicaStorageNotFoundError("DataRun 不存在。")
            if run.data_contract_id != partition.data_contract_id:
                raise SourceReplicaStorageError("Run 与 RunPartition 的 DataContract 不一致。")
            asset = uow.data_assets.get(run.data_asset_id)
            if asset is None:
                raise SourceReplicaStorageNotFoundError("DataAsset 不存在。")
            if asset.data_layer is not DataLayer.SOURCE_REPLICA:
                raise SourceReplicaStorageError("只有 source_replica DataAsset 可以登记 L1 覆盖。")
            contract = next(
                (
                    item
                    for item in uow.data_contracts.list_revisions(asset.asset_key)
                    if item.id == run.data_contract_id
                ),
                None,
            )
            if contract is None:
                raise SourceReplicaStorageNotFoundError("DataContract 不存在。")
            try:
                profile = SourceReplicaStorageProfile.from_contract(contract)
            except (KeyError, TypeError, ValueError) as error:
                raise SourceReplicaStorageError(
                    "DataContract 的 L1 storage profile 无效。"
                ) from error
            canonical = self._canonical_partition(
                request=request,
                partition=partition,
                uow=uow,
            )
            if canonical is not None and canonical.data_asset_id != run.data_asset_id:
                raise SourceReplicaStorageError("CanonicalPartition 不属于当前 L1 DataAsset。")
            if request.status is SourceReplicaCoverageStatus.COMPLETE_EMPTY:
                maximum = request.recorded_at + timedelta(seconds=profile.negative_ttl_seconds)
                if request.fresh_until > maximum:
                    raise SourceReplicaStorageError(
                        "complete_empty 的 fresh_until 不能超过 storage profile negative TTL。"
                    )
            evidence = SourceReplicaCoverageEvidence(
                id=self._evidence_id(request),
                data_asset_id=run.data_asset_id,
                data_contract_id=run.data_contract_id,
                source_id=partition.source_id,
                source_stream_id=partition.source_stream_id,
                run_id=run.id,
                run_partition_id=partition.id,
                scope=partition.scope,
                materialization_fingerprint=request.materialization_fingerprint,
                status=request.status,
                canonical_partition_id=(None if canonical is None else canonical.id),
                row_count=request.row_count,
                observed_watermark=request.observed_watermark,
                fresh_until=request.fresh_until,
                recorded_at=request.recorded_at,
            )
            existing = uow.source_replica_coverage.get(evidence.id)
            if existing is not None:
                if existing != evidence:
                    raise SourceReplicaStorageConflictError(
                        "相同 RunPartition/fingerprint 已登记不同覆盖证据。"
                    )
                return existing
            uow.source_replica_coverage.append(evidence)
            try:
                uow.commit()
            except DataConcurrencyError:
                pass
            else:
                return evidence
        with self._unit_of_work_factory() as uow:
            concurrent = uow.source_replica_coverage.get(evidence.id)
        if concurrent == evidence:
            return concurrent
        raise SourceReplicaStorageConflictError(
            "并发请求已为相同 RunPartition/fingerprint 登记不同 L1 覆盖证据。"
        )

    def find_reusable(
        self,
        request: SourceReplicaCoverageLookup,
    ) -> SourceReplicaCoverageEvidence | None:
        with self._unit_of_work_factory() as uow:
            asset = uow.data_assets.get(request.data_asset_id)
            if asset is None or asset.data_layer is not DataLayer.SOURCE_REPLICA:
                return None
            return uow.source_replica_coverage.find_reusable(
                data_asset_id=request.data_asset_id,
                data_contract_id=request.data_contract_id,
                source_stream_id=request.source_stream_id,
                scope=request.scope,
                materialization_fingerprint=request.materialization_fingerprint,
                at=request.at,
            )

    def plan_missing(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        source_stream_id: str,
        scope: DataScope,
        expectations: tuple[SourceReplicaCoverageExpectation, ...],
        at: datetime,
    ) -> FixedPartitionDemandPlan[SourceReplicaCoverageEvidence]:
        """按 L1 profile 的固定自然分区精确查缺。"""

        _validate_aware(at, field="at", required=True)
        with self._unit_of_work_factory() as uow:
            asset = uow.data_assets.get(data_asset_id)
            if asset is None or asset.data_layer is not DataLayer.SOURCE_REPLICA:
                raise SourceReplicaStorageNotFoundError("L1 DataAsset 不存在。")
            contract = next(
                (
                    item
                    for item in uow.data_contracts.list_revisions(asset.asset_key)
                    if item.id == data_contract_id
                ),
                None,
            )
            if contract is None:
                raise SourceReplicaStorageNotFoundError("L1 DataContract 不存在。")
            try:
                profile = SourceReplicaStorageProfile.from_contract(contract)
            except (KeyError, TypeError, ValueError) as error:
                raise SourceReplicaStorageError(
                    "DataContract 的 L1 storage profile 无效。"
                ) from error
            if profile.partition_granularity.value == "explicit":
                raise SourceReplicaStorageError("explicit 分区必须由专用 planner 显式给出。")
            required = plan_fixed_partition_scopes(
                scope,
                profile.partition_granularity.value,
            )
            required_hashes = {evidence_scope.scope_hash for evidence_scope in expectations}
            if len(required_hashes) != len(expectations) or required_hashes != {
                stable_hash(item) for item in required
            }:
                raise SourceReplicaStorageError(
                    "L1 分区期望必须与本次请求展开出的固定原子分区完全一致。"
                )
            candidates = uow.source_replica_coverage.list_reusable_partitions(
                data_asset_id=data_asset_id,
                data_contract_id=data_contract_id,
                source_stream_id=source_stream_id,
                expectations=expectations,
                at=at,
            )
        expected_by_scope = {item.scope_hash: item for item in expectations}
        exact_candidates = tuple(
            item
            for item in candidates
            if item.scope_hash in expected_by_scope
            and item.is_reusable(
                at=at,
                materialization_fingerprint=expected_by_scope[
                    item.scope_hash
                ].materialization_fingerprint,
            )
        )
        return plan_fixed_partition_demand(
            scope,
            granularity=profile.partition_granularity.value,
            candidates=exact_candidates,
            at=at,
        )

    @staticmethod
    def _evidence_id(request: RecordSourceReplicaCoverageRequest) -> str:
        identity = (
            "wealthos:source-replica-coverage:"
            f"{request.run_partition_id}:{request.materialization_fingerprint.value}"
        )
        return str(uuid5(NAMESPACE_URL, identity))

    @staticmethod
    def _canonical_partition(
        *,
        request: RecordSourceReplicaCoverageRequest,
        partition: RunPartition,
        uow: DataPlatformUnitOfWork,
    ) -> CanonicalPartition | None:
        if request.status is SourceReplicaCoverageStatus.COMPLETE_EMPTY:
            if request.canonical_partition_id is not None or request.row_count != 0:
                raise SourceReplicaStorageError(
                    "complete_empty 不能引用 CanonicalPartition，且 row_count 必须为 0。"
                )
            return None
        if request.canonical_partition_id is None or request.row_count < 1:
            raise SourceReplicaStorageError(
                "complete 必须引用已提交 CanonicalPartition 且 row_count 大于 0。"
            )
        canonical = uow.canonical_partitions.get(request.canonical_partition_id)
        if canonical is None:
            raise SourceReplicaStorageNotFoundError("CanonicalPartition 不存在。")
        if (
            canonical.run_id != partition.run_id
            or canonical.run_partition_id != partition.id
            or canonical.data_contract_id != partition.data_contract_id
            or canonical.row_count != request.row_count
        ):
            raise SourceReplicaStorageError(
                "CanonicalPartition 与 RunPartition 或 row_count 上下文不一致。"
            )
        return canonical


__all__ = (
    "RecordSourceReplicaCoverageRequest",
    "SourceReplicaCoverageLookup",
    "SourceReplicaCoverageService",
    "SourceReplicaStorageConflictError",
    "SourceReplicaStorageError",
    "SourceReplicaStorageNotFoundError",
)
