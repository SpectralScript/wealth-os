"""数据平台应用事务边界。"""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType
from typing import Protocol, Self, runtime_checkable

from app.application.data.repositories import (
    AssetCheckDefinitionRepository,
    AssetCheckResultRepository,
    AssetMaterializationRepository,
    AssetReleaseHeadRepository,
    AssetReleaseRepository,
    AutomationFiringRepository,
    AutomationPolicyRepository,
    CanonicalPartitionRepository,
    CatalogRevisionRepository,
    ControlAuditRepository,
    DataAssetRepository,
    DataContractRepository,
    DataExecutionAttemptRepository,
    DataOutboxEventRepository,
    DataRunRepository,
    DatasetSnapshotRepository,
    DataTaskRunRepository,
    DataWatermarkRepository,
    ExtractionEventRepository,
    LineageEventRepository,
    MaterializationDefinitionRepository,
    QualityIssueRepository,
    QualityPolicyVersionRepository,
    QueryReceiptRepository,
    RawObjectRepository,
    RawObjectWriteIntentRepository,
    RunPartitionRepository,
    SourceConfigurationAuditRepository,
    SourceConnectorRepository,
    SourceHealthCheckRepository,
    SourceQuotaAccountRepository,
    SourceQuotaLedgerRepository,
    SourceReplicaCoverageRepository,
    SourceRepository,
    SourceSelectionPolicyRepository,
    SourceStreamRepository,
    StandardDataCoverageRepository,
    StreamDefinitionRepository,
)

type DataPlatformUnitOfWorkFactory = Callable[[], "DataPlatformUnitOfWork"]


class DataPersistenceError(RuntimeError):
    """数据平台持久化失败的稳定应用错误基类。"""


class DataConcurrencyError(DataPersistenceError):
    """乐观并发版本、唯一身份或事务序列化发生冲突。"""


class DataUnitOfWorkStateError(DataPersistenceError):
    """Unit of Work 被越界、重复或在关闭后使用。"""


@runtime_checkable
class DataPlatformUnitOfWork(Protocol):
    """应用命令拥有的唯一事务；Repository、route 和 Worker 均不得提交。"""

    catalog_revisions: CatalogRevisionRepository
    control_audits: ControlAuditRepository
    source_connectors: SourceConnectorRepository
    source_configuration_audits: SourceConfigurationAuditRepository
    stream_definitions: StreamDefinitionRepository
    sources: SourceRepository
    source_streams: SourceStreamRepository
    source_health_checks: SourceHealthCheckRepository
    data_assets: DataAssetRepository
    data_contracts: DataContractRepository
    materialization_definitions: MaterializationDefinitionRepository
    source_selection_policies: SourceSelectionPolicyRepository
    asset_check_definitions: AssetCheckDefinitionRepository
    quality_policy_versions: QualityPolicyVersionRepository
    asset_check_results: AssetCheckResultRepository
    quality_issues: QualityIssueRepository
    automation_policies: AutomationPolicyRepository
    automation_firings: AutomationFiringRepository
    data_runs: DataRunRepository
    outbox_events: DataOutboxEventRepository
    run_partitions: RunPartitionRepository
    data_watermarks: DataWatermarkRepository
    source_quota_accounts: SourceQuotaAccountRepository
    source_quota_ledger: SourceQuotaLedgerRepository
    source_replica_coverage: SourceReplicaCoverageRepository
    standard_data_coverage: StandardDataCoverageRepository
    data_task_runs: DataTaskRunRepository
    execution_attempts: DataExecutionAttemptRepository
    raw_objects: RawObjectRepository
    raw_object_write_intents: RawObjectWriteIntentRepository
    extraction_events: ExtractionEventRepository
    asset_materializations: AssetMaterializationRepository
    canonical_partitions: CanonicalPartitionRepository
    dataset_snapshots: DatasetSnapshotRepository
    asset_releases: AssetReleaseRepository
    asset_release_heads: AssetReleaseHeadRepository
    lineage_events: LineageEventRepository
    query_receipts: QueryReceiptRepository

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...

    def flush(self) -> None: ...

    def rollback(self) -> None: ...
