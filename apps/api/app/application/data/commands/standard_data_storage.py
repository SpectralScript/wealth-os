"""L2 标准数据覆盖证据的幂等登记与精确输入复用查询。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from app.application.data.fixed_partition_planning import plan_fixed_partition_scopes
from app.application.data.standard_data_demand import (
    StandardDataDemandPlan,
    StandardDataDemandPlanner,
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
    MaterializationDefinition,
    RunPartition,
    RunPartitionStatus,
    SnapshotInputRef,
    StandardDataCoverageEvidence,
    StandardDataCoverageExpectation,
    StandardDataCoverageStatus,
    StandardDataStorageProfile,
    stable_hash,
    standard_input_snapshot_hash,
    standard_materialization_fingerprint,
)
from app.domain.data.configuration import freeze_non_secret_json


class StandardDataStorageError(RuntimeError):
    """L2 存储上下文或覆盖证据不满足提交条件。"""


class StandardDataStorageNotFoundError(StandardDataStorageError):
    """L2 证据所引用的冻结上下文不存在。"""


class StandardDataStorageConflictError(StandardDataStorageError):
    """相同幂等身份已对应不同 L2 证据。"""


@dataclass(frozen=True, slots=True)
class RecordStandardDataCoverageRequest:
    run_partition_id: str
    input_snapshot_refs: tuple[SnapshotInputRef, ...]
    parameters: Mapping[str, object]
    status: StandardDataCoverageStatus
    canonical_partition_id: str | None
    row_count: int
    observed_watermark: datetime | None
    fresh_until: datetime
    recorded_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.run_partition_id, str) or not self.run_partition_id:
            raise ValueError("run_partition_id 不能为空。")
        standard_input_snapshot_hash(self.input_snapshot_refs)
        if not isinstance(self.parameters, Mapping):
            raise TypeError("parameters 必须是 Mapping。")
        object.__setattr__(
            self,
            "parameters",
            freeze_non_secret_json(self.parameters, field="standard_data_coverage.parameters"),
        )
        if not isinstance(self.status, StandardDataCoverageStatus):
            raise TypeError("status 必须是 StandardDataCoverageStatus。")
        if isinstance(self.row_count, bool) or not isinstance(self.row_count, int):
            raise TypeError("row_count 必须是整数。")
        _validate_aware(self.observed_watermark, field="observed_watermark")
        _validate_aware(self.fresh_until, field="fresh_until", required=True)
        _validate_aware(self.recorded_at, field="recorded_at", required=True)
        if self.fresh_until <= self.recorded_at:
            raise ValueError("fresh_until 必须晚于 recorded_at。")


@dataclass(frozen=True, slots=True)
class StandardDataCoverageLookup:
    data_asset_id: str
    data_contract_id: str
    scope: DataScope
    input_snapshot_refs: tuple[SnapshotInputRef, ...]
    materialization_fingerprint: ContentHash
    at: datetime

    def __post_init__(self) -> None:
        for field_name in ("data_asset_id", "data_contract_id"):
            if not isinstance(getattr(self, field_name), str) or not getattr(self, field_name):
                raise ValueError(f"{field_name} 不能为空。")
        if not isinstance(self.scope, DataScope):
            raise TypeError("scope 必须是 DataScope。")
        standard_input_snapshot_hash(self.input_snapshot_refs)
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


class StandardDataCoverageService:
    """登记 L2 结果；调用前必须完成转换、质量门和 Canonical Parquet 提交。"""

    def __init__(self, unit_of_work_factory: DataPlatformUnitOfWorkFactory) -> None:
        self._unit_of_work_factory = unit_of_work_factory

    def record(
        self,
        request: RecordStandardDataCoverageRequest,
    ) -> StandardDataCoverageEvidence:
        with self._unit_of_work_factory() as uow:
            partition = uow.run_partitions.get(request.run_partition_id)
            if partition is None:
                raise StandardDataStorageNotFoundError("RunPartition 不存在。")
            if partition.status is not RunPartitionStatus.SUCCEEDED:
                raise StandardDataStorageError("只有 succeeded RunPartition 可以登记 L2 覆盖。")
            run = uow.data_runs.get(partition.run_id)
            if run is None:
                raise StandardDataStorageNotFoundError("DataRun 不存在。")
            if run.data_contract_id != partition.data_contract_id:
                raise StandardDataStorageError("Run 与 RunPartition 的 DataContract 不一致。")
            asset = uow.data_assets.get(run.data_asset_id)
            if asset is None:
                raise StandardDataStorageNotFoundError("DataAsset 不存在。")
            if asset.data_layer is not DataLayer.STANDARD:
                raise StandardDataStorageError("只有 standard DataAsset 可以登记 L2 覆盖。")
            contract = next(
                (
                    item
                    for item in uow.data_contracts.list_revisions(asset.asset_key)
                    if item.id == run.data_contract_id
                ),
                None,
            )
            if contract is None:
                raise StandardDataStorageNotFoundError("DataContract 不存在。")
            try:
                profile = StandardDataStorageProfile.from_contract(contract)
            except (KeyError, TypeError, ValueError) as error:
                raise StandardDataStorageError(
                    "DataContract 的 L2 storage profile 无效。"
                ) from error
            definition_id = partition.selected_materialization_definition_id
            if definition_id is None:
                raise StandardDataStorageError("RunPartition 未冻结 L2 transformation 定义。")
            definition = uow.materialization_definitions.get(definition_id)
            if definition is None:
                raise StandardDataStorageNotFoundError("MaterializationDefinition 不存在。")
            if definition.data_contract_id != contract.id:
                raise StandardDataStorageError("L2 transformation 与 DataContract 不一致。")
            self._validate_inputs(
                request=request,
                run=run,
                definition=definition,
                uow=uow,
            )
            input_refs = tuple(sorted(request.input_snapshot_refs))
            input_hash = standard_input_snapshot_hash(input_refs)
            fingerprint = standard_materialization_fingerprint(
                definition=definition,
                contract=contract,
                scope=partition.scope,
                input_snapshot_refs=input_refs,
                parameters=request.parameters,
            )
            canonical = self._canonical_partition(
                request=request,
                partition=partition,
                uow=uow,
            )
            if canonical is not None and canonical.data_asset_id != run.data_asset_id:
                raise StandardDataStorageError("CanonicalPartition 不属于当前 L2 DataAsset。")
            if request.status is StandardDataCoverageStatus.COMPLETE_EMPTY:
                maximum = request.recorded_at + timedelta(seconds=profile.negative_ttl_seconds)
                if request.fresh_until > maximum:
                    raise StandardDataStorageError(
                        "complete_empty 的 fresh_until 不能超过 storage profile negative TTL。"
                    )
            evidence = StandardDataCoverageEvidence(
                id=self._evidence_id(partition.id, fingerprint),
                data_asset_id=run.data_asset_id,
                data_contract_id=run.data_contract_id,
                run_id=run.id,
                run_partition_id=partition.id,
                scope=partition.scope,
                input_snapshot_refs=input_refs,
                input_snapshot_hash=input_hash,
                materialization_fingerprint=fingerprint,
                status=request.status,
                canonical_partition_id=None if canonical is None else canonical.id,
                row_count=request.row_count,
                observed_watermark=request.observed_watermark,
                fresh_until=request.fresh_until,
                recorded_at=request.recorded_at,
            )
            existing = uow.standard_data_coverage.get(evidence.id)
            if existing is not None:
                if existing != evidence:
                    raise StandardDataStorageConflictError(
                        "相同 RunPartition/fingerprint 已登记不同 L2 覆盖证据。"
                    )
                return existing
            uow.standard_data_coverage.append(evidence)
            try:
                uow.commit()
            except DataConcurrencyError:
                pass
            else:
                return evidence
        with self._unit_of_work_factory() as uow:
            concurrent = uow.standard_data_coverage.get(evidence.id)
        if concurrent == evidence:
            return concurrent
        raise StandardDataStorageConflictError(
            "并发请求已为相同 RunPartition/fingerprint 登记不同 L2 覆盖证据。"
        )

    def find_reusable(
        self,
        request: StandardDataCoverageLookup,
    ) -> StandardDataCoverageEvidence | None:
        with self._unit_of_work_factory() as uow:
            asset = uow.data_assets.get(request.data_asset_id)
            if asset is None or asset.data_layer is not DataLayer.STANDARD:
                return None
            return uow.standard_data_coverage.find_reusable(
                data_asset_id=request.data_asset_id,
                data_contract_id=request.data_contract_id,
                scope=request.scope,
                input_snapshot_hash=standard_input_snapshot_hash(request.input_snapshot_refs),
                materialization_fingerprint=request.materialization_fingerprint,
                at=request.at,
            )

    def plan_missing(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        scope: DataScope,
        expectations: tuple[StandardDataCoverageExpectation, ...],
        at: datetime,
    ) -> StandardDataDemandPlan:
        """为一次调用精确查询固定自然分区，只返回缺失或过期分区。"""

        _validate_aware(at, field="at", required=True)
        with self._unit_of_work_factory() as uow:
            asset = uow.data_assets.get(data_asset_id)
            if asset is None or asset.data_layer is not DataLayer.STANDARD:
                raise StandardDataStorageNotFoundError("L2 DataAsset 不存在。")
            contract = next(
                (
                    item
                    for item in uow.data_contracts.list_revisions(asset.asset_key)
                    if item.id == data_contract_id
                ),
                None,
            )
            if contract is None:
                raise StandardDataStorageNotFoundError("L2 DataContract 不存在或不属于目标资产。")
            try:
                profile = StandardDataStorageProfile.from_contract(contract)
            except (KeyError, TypeError, ValueError) as error:
                raise StandardDataStorageError(
                    "DataContract 的 L2 storage profile 无效。"
                ) from error
            if profile.partition_granularity.value == "explicit":
                raise StandardDataStorageError("explicit 分区必须由专用 planner 显式给出。")
            required = plan_fixed_partition_scopes(
                scope,
                profile.partition_granularity.value,
            )
            expectation_hashes = {item.scope_hash for item in expectations}
            if len(expectation_hashes) != len(expectations) or expectation_hashes != {
                stable_hash(item) for item in required
            }:
                raise StandardDataStorageError(
                    "L2 分区期望必须与本次请求展开出的固定原子分区完全一致。"
                )
            candidates = uow.standard_data_coverage.list_reusable_partitions(
                data_asset_id=data_asset_id,
                data_contract_id=data_contract_id,
                expectations=expectations,
                at=at,
            )
        return StandardDataDemandPlanner().plan(
            scope,
            candidates=tuple(candidates),
            expectations=expectations,
            granularity=profile.partition_granularity.value,
            at=at,
        )

    @staticmethod
    def _validate_inputs(
        *,
        request: RecordStandardDataCoverageRequest,
        run: object,
        definition: MaterializationDefinition,
        uow: DataPlatformUnitOfWork,
    ) -> None:
        snapshot_ids = tuple(sorted(item.snapshot_id for item in request.input_snapshot_refs))
        resolved_frozen_snapshot_ids: list[str] = []
        for value in getattr(run, "frozen_input_refs", ()):
            prefix, separator, reference_id = value.partition(":")
            if not separator:
                # 兼容已有运行记录中的裸 Snapshot UUID；新运行统一使用类型前缀。
                resolved_frozen_snapshot_ids.append(value)
            elif prefix in {"dataset_snapshot", "snapshot"}:
                resolved_frozen_snapshot_ids.append(reference_id)
            elif prefix == "asset_release":
                release = uow.asset_releases.get(reference_id)
                if release is None:
                    raise StandardDataStorageNotFoundError(
                        "DataRun.frozen_input_refs 引用的 AssetRelease 不存在。"
                    )
                resolved_frozen_snapshot_ids.append(release.snapshot_id)
            else:
                raise StandardDataStorageError(
                    "L2 DataRun.frozen_input_refs 只能引用 Snapshot 或 AssetRelease。"
                )
        if tuple(sorted(resolved_frozen_snapshot_ids)) != snapshot_ids:
            raise StandardDataStorageError(
                "L2 输入 Snapshot 必须与 DataRun.frozen_input_refs 完全一致。"
            )
        actual_asset_keys = set()
        for ref in request.input_snapshot_refs:
            snapshot = uow.dataset_snapshots.get(ref.snapshot_id)
            if snapshot is None:
                raise StandardDataStorageNotFoundError("输入 DatasetSnapshot 不存在。")
            if (
                snapshot.data_asset_id != ref.data_asset_id
                or snapshot.manifest_hash != ref.manifest_hash
            ):
                raise StandardDataStorageError("输入 SnapshotInputRef 内容身份不一致。")
            upstream = uow.data_assets.get(ref.data_asset_id)
            if upstream is None:
                raise StandardDataStorageNotFoundError("输入 L1 DataAsset 不存在。")
            if upstream.data_layer is not DataLayer.SOURCE_REPLICA:
                raise StandardDataStorageError("L2 只能直接读取 source_replica Snapshot。")
            declared_input = next(
                (
                    item
                    for item in definition.inputs
                    if item.upstream_asset_key == upstream.asset_key
                ),
                None,
            )
            if declared_input is None:
                raise StandardDataStorageError("L2 输入 Snapshot 未在 transformation 中声明。")
            if snapshot.schema_hash != declared_input.required_schema_hash:
                raise StandardDataStorageError("L2 输入 Snapshot 的 schema_hash 与声明不一致。")
            actual_asset_keys.add(upstream.asset_key)
        allowed_asset_keys = {
            item.upstream_asset_key
            for item in definition.inputs
            if item.upstream_asset_key is not None
        }
        required_asset_keys = {
            item.upstream_asset_key
            for item in definition.inputs
            if item.required and item.upstream_asset_key is not None
        }
        if (
            not required_asset_keys <= actual_asset_keys
            or not actual_asset_keys <= allowed_asset_keys
        ):
            raise StandardDataStorageError(
                "L2 输入 Snapshot 与 transformation 声明的必需/可选上游不一致。"
            )

    @staticmethod
    def _evidence_id(run_partition_id: str, fingerprint: ContentHash) -> str:
        identity = f"wealthos:standard-data-coverage:{run_partition_id}:{fingerprint.value}"
        return str(uuid5(NAMESPACE_URL, identity))

    @staticmethod
    def _canonical_partition(
        *,
        request: RecordStandardDataCoverageRequest,
        partition: RunPartition,
        uow: DataPlatformUnitOfWork,
    ) -> CanonicalPartition | None:
        if request.status is StandardDataCoverageStatus.COMPLETE_EMPTY:
            if request.canonical_partition_id is not None or request.row_count != 0:
                raise StandardDataStorageError(
                    "complete_empty 不能引用 CanonicalPartition，且 row_count 必须为 0。"
                )
            return None
        if request.canonical_partition_id is None or request.row_count < 1:
            raise StandardDataStorageError(
                "complete 必须引用已提交 CanonicalPartition 且 row_count 大于 0。"
            )
        canonical = uow.canonical_partitions.get(request.canonical_partition_id)
        if canonical is None:
            raise StandardDataStorageNotFoundError("CanonicalPartition 不存在。")
        if (
            canonical.run_id != partition.run_id
            or canonical.run_partition_id != partition.id
            or canonical.data_contract_id != partition.data_contract_id
            or canonical.row_count != request.row_count
        ):
            raise StandardDataStorageError(
                "CanonicalPartition 与 RunPartition 或 row_count 上下文不一致。"
            )
        return canonical


__all__ = (
    "RecordStandardDataCoverageRequest",
    "StandardDataCoverageLookup",
    "StandardDataCoverageService",
    "StandardDataStorageConflictError",
    "StandardDataStorageError",
    "StandardDataStorageNotFoundError",
)
