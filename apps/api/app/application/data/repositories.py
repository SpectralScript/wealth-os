"""数据平台设计时目录的持久化端口。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from app.domain.data import (
    AssetCheckCode,
    AssetCheckDefinition,
    AssetCheckResult,
    AssetKey,
    AssetMaterialization,
    AssetRelease,
    AssetReleaseHead,
    AssetStatus,
    AutomationFiring,
    AutomationPolicy,
    AutomationPolicyKey,
    AutomationTriggerType,
    CanonicalPartition,
    CapabilityCode,
    CatalogRevision,
    CatalogRevisionStatus,
    ConnectorCode,
    ContentHash,
    ContractVersion,
    ControlAuditEvent,
    DataAsset,
    DataContract,
    DataExecutionAttempt,
    DataOutboxEvent,
    DataRun,
    DataScope,
    DatasetSnapshot,
    DataTaskRun,
    DataWatermark,
    DefinitionCode,
    DefinitionStatus,
    ExtractionEvent,
    LineageEvent,
    MaterializationDefinition,
    PublishedDefinitionStatus,
    QualityIssue,
    QualityIssueStatus,
    QualityPolicyVersion,
    QueryReceipt,
    RawObject,
    RawObjectWriteIntent,
    RawObjectWriteStatus,
    ReleaseChannel,
    RunPartition,
    Source,
    SourceConfigurationAuditEvent,
    SourceConnector,
    SourceHealthCheck,
    SourceHealthStatus,
    SourceKey,
    SourceQuotaAccount,
    SourceQuotaLedgerEntry,
    SourceReplicaCoverageEvidence,
    SourceReplicaCoverageExpectation,
    SourceSelectionPolicy,
    SourceStream,
    StandardDataCoverageEvidence,
    StandardDataCoverageExpectation,
    StreamDefinition,
    StreamKey,
)


@runtime_checkable
class CatalogRevisionRepository(Protocol):
    """Compiled catalog 只追加；artifact 与 hash 不可原地改写。"""

    def add(self, revision: CatalogRevision) -> None: ...

    def get(self, revision_id: str) -> CatalogRevision | None: ...

    def get_by_hash(self, catalog_hash: ContentHash) -> CatalogRevision | None: ...

    def get_active(self) -> CatalogRevision | None: ...

    def get_latest(self) -> CatalogRevision | None: ...

    def list_revisions(self) -> Sequence[CatalogRevision]: ...

    def transition_status(
        self,
        revision_id: str,
        *,
        expected: CatalogRevisionStatus,
        target: CatalogRevisionStatus,
        actor: str,
        occurred_at: datetime,
    ) -> bool: ...


@runtime_checkable
class SourceConnectorRepository(Protocol):
    """SourceConnector 修订只追加，生命周期通过显式比较交换更新。"""

    def add_revision(self, connector: SourceConnector) -> None: ...

    def get_revision(
        self,
        code: ConnectorCode,
        revision: int,
    ) -> SourceConnector | None: ...

    def get_active(self, code: ConnectorCode) -> SourceConnector | None: ...

    def list_active(self) -> Sequence[SourceConnector]: ...

    def list_revisions(self, code: ConnectorCode) -> Sequence[SourceConnector]: ...

    def transition_status(
        self,
        code: ConnectorCode,
        revision: int,
        *,
        expected: PublishedDefinitionStatus,
        target: PublishedDefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class StreamDefinitionRepository(Protocol):
    """StreamDefinition 由 Connector 修订所有，不接受 Source 级配置写入。"""

    def add_revision(self, stream: StreamDefinition) -> None: ...

    def get_revision(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
        revision: int,
    ) -> StreamDefinition | None: ...

    def get_active(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
    ) -> StreamDefinition | None: ...

    def list_active(self) -> Sequence[StreamDefinition]: ...

    def list_revisions(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
    ) -> Sequence[StreamDefinition]: ...

    def transition_status(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
        revision: int,
        *,
        expected: PublishedDefinitionStatus,
        target: PublishedDefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class SourceRepository(Protocol):
    """已配置 Source 使用 lock_version 乐观并发，不承载来源角色。"""

    def add(self, source: Source) -> None: ...

    def get(self, source_id: str) -> Source | None: ...

    def get_by_key(self, source_key: SourceKey) -> Source | None: ...

    def list_all(self) -> Sequence[Source]: ...

    def list_by_connector(self, connector_code: ConnectorCode) -> Sequence[Source]: ...

    def update(self, source: Source, *, expected_lock_version: int) -> bool: ...

    def update_health_projection(
        self,
        source_id: str,
        *,
        health_status: SourceHealthStatus,
        last_checked_at: datetime | None,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class SourceStreamRepository(Protocol):
    """SourceStream 配置与 StreamDefinition 契约保持独立。"""

    def add(self, source_stream: SourceStream) -> None: ...

    def get(self, source_stream_id: str) -> SourceStream | None: ...

    def list_by_source(self, source_id: str) -> Sequence[SourceStream]: ...

    def update(
        self,
        source_stream: SourceStream,
        *,
        expected_lock_version: int,
    ) -> bool: ...

    def get_by_definition(
        self,
        source_id: str,
        stream_definition_id: str,
    ) -> SourceStream | None: ...

    def update_health_projection(
        self,
        source_stream_id: str,
        *,
        health_status: SourceHealthStatus,
        last_schema_probe_at: datetime | None,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class SourceHealthCheckRepository(Protocol):
    """健康检查只追加；当前健康投影由应用服务另行推进。"""

    def append(self, health_check: SourceHealthCheck) -> None: ...

    def latest_for_stream(self, source_stream_id: str) -> SourceHealthCheck | None: ...

    def latest_by_kind(self, source_stream_id: str) -> Sequence[SourceHealthCheck]: ...

    def list_for_stream(
        self,
        source_stream_id: str,
        *,
        limit: int,
    ) -> Sequence[SourceHealthCheck]: ...


@runtime_checkable
class SourceConfigurationAuditRepository(Protocol):
    """Source/SourceStream 配置审计只追加且不保存配置值。"""

    def append(self, event: SourceConfigurationAuditEvent) -> None: ...

    def list_for_source(
        self,
        source_id: str,
        *,
        limit: int,
    ) -> Sequence[SourceConfigurationAuditEvent]: ...


@runtime_checkable
class ControlAuditRepository(Protocol):
    """控制面审计只追加，不承载业务状态投影。"""

    def append(self, event: ControlAuditEvent) -> None: ...

    def list_for_resource(
        self,
        resource_type: str,
        resource_id: str,
        *,
        limit: int,
    ) -> Sequence[ControlAuditEvent]: ...


@runtime_checkable
class DataAssetRepository(Protocol):
    """资产 key 是不可删除的稳定身份；退役通过生命周期表达。"""

    def add(self, asset: DataAsset) -> None: ...

    def get(self, asset_id: str) -> DataAsset | None: ...

    def get_by_key(self, asset_key: AssetKey) -> DataAsset | None: ...

    def list_all(self) -> Sequence[DataAsset]: ...

    def list_by_domain(self, domain: str) -> Sequence[DataAsset]: ...

    def update_catalog(self, asset: DataAsset) -> None: ...

    def transition_status(
        self,
        asset_key: AssetKey,
        *,
        expected: AssetStatus,
        target: AssetStatus,
    ) -> bool: ...


@runtime_checkable
class DataContractRepository(Protocol):
    """契约按资产和版本追加；仅 draft 可改写定义。"""

    def add_revision(self, contract: DataContract) -> None: ...

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ) -> DataContract | None: ...

    def get_active(self, asset_key: AssetKey) -> DataContract | None: ...

    def list_revisions(self, asset_key: AssetKey) -> Sequence[DataContract]: ...

    def update_draft(self, contract: DataContract) -> None: ...

    def transition_status(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class MaterializationDefinitionRepository(Protocol):
    """物化定义及其有序输入作为一个版本化聚合持久化。"""

    def add_revision(self, definition: MaterializationDefinition) -> None: ...

    def get_revision(
        self,
        code: DefinitionCode,
        version: int,
    ) -> MaterializationDefinition | None: ...

    def get(self, definition_id: str) -> MaterializationDefinition | None: ...

    def list_revisions(
        self,
        code: DefinitionCode,
    ) -> Sequence[MaterializationDefinition]: ...

    def list_active_for_contract(
        self,
        data_contract_id: str,
    ) -> Sequence[MaterializationDefinition]: ...

    def list_for_asset(self, data_asset_id: str) -> Sequence[MaterializationDefinition]: ...

    def list_asset_dependencies_for_stream_capabilities(
        self,
        capability_codes: frozenset[CapabilityCode],
    ) -> Mapping[CapabilityCode, tuple[AssetKey, ...]]: ...

    def update_draft(self, definition: MaterializationDefinition) -> None: ...

    def transition_status(
        self,
        code: DefinitionCode,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class SourceSelectionPolicyRepository(Protocol):
    """来源角色只存在于按资产契约版本化的政策聚合。"""

    def add_revision(self, policy: SourceSelectionPolicy) -> None: ...

    def get_revision(
        self,
        data_contract_id: str,
        version: int,
    ) -> SourceSelectionPolicy | None: ...

    def get(self, policy_id: str) -> SourceSelectionPolicy | None: ...

    def get_active(self, data_contract_id: str) -> SourceSelectionPolicy | None: ...

    def list_revisions(
        self,
        data_contract_id: str,
    ) -> Sequence[SourceSelectionPolicy]: ...

    def update_draft(self, policy: SourceSelectionPolicy) -> None: ...

    def transition_status(
        self,
        data_contract_id: str,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class AssetCheckDefinitionRepository(Protocol):
    """检查定义按稳定 code 和 version 追加，进入验证后不可改写。"""

    def add_revision(self, definition: AssetCheckDefinition) -> None: ...

    def get_revision(
        self,
        code: AssetCheckCode,
        version: int,
    ) -> AssetCheckDefinition | None: ...

    def get_active(self, code: AssetCheckCode) -> AssetCheckDefinition | None: ...

    def list_revisions(
        self,
        code: AssetCheckCode,
    ) -> Sequence[AssetCheckDefinition]: ...

    def update_draft(self, definition: AssetCheckDefinition) -> None: ...

    def transition_status(
        self,
        code: AssetCheckCode,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class QualityPolicyVersionRepository(Protocol):
    """质量政策及其有序检查版本作为一个不可变版本聚合。"""

    def add_revision(self, policy: QualityPolicyVersion) -> None: ...

    def get_revision(
        self,
        data_contract_id: str,
        version: int,
    ) -> QualityPolicyVersion | None: ...

    def get_active(self, data_contract_id: str) -> QualityPolicyVersion | None: ...

    def list_revisions(
        self,
        data_contract_id: str,
    ) -> Sequence[QualityPolicyVersion]: ...

    def update_draft(self, policy: QualityPolicyVersion) -> None: ...

    def transition_status(
        self,
        data_contract_id: str,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool: ...


@runtime_checkable
class AssetCheckResultRepository(Protocol):
    """检查结果只追加；重新执行检查必须写入新的结果事实。"""

    def append(self, result: AssetCheckResult) -> None: ...

    def get(self, result_id: str) -> AssetCheckResult | None: ...

    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> Sequence[AssetCheckResult]: ...

    def list_for_run(self, run_id: str) -> Sequence[AssetCheckResult]: ...

    def list_page(
        self,
        *,
        data_asset_id: str,
        status: str | None,
        severity: str | None,
        run_id: str | None,
        before_completed_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[AssetCheckResult]: ...

    def count_filtered(
        self,
        *,
        data_asset_id: str,
        status: str | None,
        severity: str | None,
        run_id: str | None,
    ) -> int: ...


@runtime_checkable
class QualityIssueRepository(Protocol):
    """人工处置使用 lock_version 乐观并发，不改写检查结果。"""

    def add(self, issue: QualityIssue) -> None: ...

    def get(self, issue_id: str) -> QualityIssue | None: ...

    def list_by_status(
        self,
        status: QualityIssueStatus,
    ) -> Sequence[QualityIssue]: ...

    def update(self, issue: QualityIssue, *, expected_lock_version: int) -> bool: ...

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        owner: str | None,
        before_updated_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[QualityIssue]: ...

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        owner: str | None,
    ) -> int: ...


@runtime_checkable
class AutomationPolicyRepository(Protocol):
    """自动化配置按 revision 追加，调度游标使用 lock_version 乐观并发。"""

    def add_revision(self, policy: AutomationPolicy) -> None: ...

    def get_revision(
        self,
        policy_key: AutomationPolicyKey,
        revision: int,
    ) -> AutomationPolicy | None: ...

    def get_operational(
        self,
        policy_key: AutomationPolicyKey,
    ) -> AutomationPolicy | None: ...

    def list_latest(self) -> Sequence[AutomationPolicy]: ...

    def list_revisions(
        self,
        policy_key: AutomationPolicyKey,
    ) -> Sequence[AutomationPolicy]: ...

    def update_draft(
        self,
        policy: AutomationPolicy,
        *,
        expected_lock_version: int,
    ) -> bool: ...

    def update_runtime(
        self,
        policy: AutomationPolicy,
        *,
        expected_lock_version: int,
    ) -> bool: ...

    def list_due(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> Sequence[AutomationPolicy]: ...

    def list_enabled_by_trigger(
        self,
        trigger_type: AutomationTriggerType,
        *,
        limit: int,
    ) -> Sequence[AutomationPolicy]: ...


@runtime_checkable
class AutomationFiringRepository(Protocol):
    """每个 policy revision + firing key 只能形成一条不可变决策事实。"""

    def append(self, firing: AutomationFiring) -> None: ...

    def get_by_key(
        self,
        automation_policy_id: str,
        automation_policy_revision: int,
        firing_key: str,
    ) -> AutomationFiring | None: ...

    def list_for_policy(
        self,
        automation_policy_id: str,
        automation_policy_revision: int,
        *,
        limit: int,
    ) -> Sequence[AutomationFiring]: ...


@runtime_checkable
class DataRunRepository(Protocol):
    """Run 是唯一用户可见运行，幂等创建与状态推进使用同一聚合。"""

    def add(self, run: DataRun) -> None: ...

    def get(self, run_id: str) -> DataRun | None: ...

    def get_by_idempotency(
        self,
        namespace: str,
        idempotency_key: str,
    ) -> DataRun | None: ...

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[DataRun]: ...

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        trigger_origin: str | None,
        before_created_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[DataRun]: ...

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        trigger_origin: str | None,
    ) -> int: ...

    def list_active_for_automation(
        self,
        automation_policy_id: str,
        automation_policy_revision: int,
    ) -> Sequence[DataRun]: ...

    def update_state(self, run: DataRun, *, expected_lock_version: int) -> bool: ...


@runtime_checkable
class DataOutboxEventRepository(Protocol):
    """业务事件与聚合事务性追加，投递器只推进 delivery 状态。"""

    def append(self, event: DataOutboxEvent) -> None: ...

    def get(self, event_id: str) -> DataOutboxEvent | None: ...

    def get_for_aggregate(
        self,
        aggregate_id: str,
        event_type: str,
        event_version: int,
    ) -> DataOutboxEvent | None: ...

    def list_available(
        self,
        *,
        available_at: datetime,
        limit: int,
    ) -> Sequence[DataOutboxEvent]: ...

    def list_expired_claims(
        self,
        *,
        expired_at: datetime,
        limit: int,
    ) -> Sequence[DataOutboxEvent]: ...

    def update_delivery(
        self,
        event: DataOutboxEvent,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class RunPartitionRepository(Protocol):
    """分区选择与 checkpoint 属于 Run，按逻辑分区键唯一。"""

    def add_many(self, partitions: Sequence[RunPartition]) -> None: ...

    def get(self, partition_id: str) -> RunPartition | None: ...

    def list_for_run(self, run_id: str) -> Sequence[RunPartition]: ...

    def update(
        self,
        partition: RunPartition,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class DataWatermarkRepository(Protocol):
    """Watermark 按完整发布上下文唯一，并以 lock_version 单调推进。"""

    def add(self, watermark: DataWatermark) -> None: ...

    def get(
        self,
        data_asset_id: str,
        data_contract_id: str,
        materialization_definition_id: str,
        logical_scope_hash: ContentHash,
        partition_key_hash: ContentHash,
        release_channel: ReleaseChannel,
    ) -> DataWatermark | None: ...

    def list_for_asset(
        self,
        data_asset_id: str,
        release_channel: ReleaseChannel,
    ) -> Sequence[DataWatermark]: ...

    def update(
        self,
        watermark: DataWatermark,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class SourceQuotaAccountRepository(Protocol):
    """配额账户是 Source/Stream 当前窗口的 CAS 投影。"""

    def add(self, account: SourceQuotaAccount) -> None: ...

    def get(self, account_id: str) -> SourceQuotaAccount | None: ...

    def get_for_stream(
        self,
        source_id: str,
        source_stream_id: str,
    ) -> SourceQuotaAccount | None: ...

    def update(
        self,
        account: SourceQuotaAccount,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class SourceQuotaLedgerRepository(Protocol):
    """配额变化只追加事件；幂等键防止 Worker 重试重复预留。"""

    def append(self, entry: SourceQuotaLedgerEntry) -> None: ...

    def get_by_idempotency_key(
        self,
        idempotency_key: str,
    ) -> SourceQuotaLedgerEntry | None: ...

    def list_for_run(
        self,
        run_id: str,
    ) -> Sequence[SourceQuotaLedgerEntry]: ...


@runtime_checkable
class DataTaskRunRepository(Protocol):
    """同一逻辑任务只有一条 TaskRun，重试不创建第二条任务终态。"""

    def add_many(self, tasks: Sequence[DataTaskRun]) -> None: ...

    def get(self, task_run_id: str) -> DataTaskRun | None: ...

    def list_for_run(self, run_id: str) -> Sequence[DataTaskRun]: ...

    def list_ready(self, *, limit: int) -> Sequence[DataTaskRun]: ...

    def list_retry_due(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> Sequence[DataTaskRun]: ...

    def update_state(
        self,
        task: DataTaskRun,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class DataExecutionAttemptRepository(Protocol):
    """Worker 每次领取或重试都追加新的 ExecutionAttempt。"""

    def append(self, attempt: DataExecutionAttempt) -> None: ...

    def get(self, attempt_id: str) -> DataExecutionAttempt | None: ...

    def list_for_task(self, task_run_id: str) -> Sequence[DataExecutionAttempt]: ...

    def list_for_run(self, run_id: str) -> Sequence[DataExecutionAttempt]: ...

    def get_active_for_task(
        self,
        task_run_id: str,
    ) -> DataExecutionAttempt | None: ...

    def list_expired_active(
        self,
        *,
        expired_at: datetime,
        limit: int,
    ) -> Sequence[DataExecutionAttempt]: ...

    def update_active(
        self,
        attempt: DataExecutionAttempt,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class RawObjectRepository(Protocol):
    """RawObject 按内容身份幂等写入，正文始终位于对象存储。"""

    def add(self, raw_object: RawObject) -> None: ...

    def get(self, raw_object_id: str) -> RawObject | None: ...

    def get_by_content_identity(
        self,
        sha256: str,
        media_type: str,
        content_encoding: str,
        retention_class: str,
    ) -> RawObject | None: ...


@runtime_checkable
class RawObjectWriteIntentRepository(Protocol):
    """保存跨对象存储与数据库事务的可恢复写入状态。"""

    def add(self, intent: RawObjectWriteIntent) -> None: ...

    def get(self, intent_id: str) -> RawObjectWriteIntent | None: ...

    def get_by_idempotency_key(self, idempotency_key: str) -> RawObjectWriteIntent | None: ...

    def list_reclaimable(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> Sequence[RawObjectWriteIntent]: ...

    def update_state(
        self,
        intent: RawObjectWriteIntent,
        *,
        expected_status: RawObjectWriteStatus,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class ExtractionEventRepository(Protocol):
    """每次来源交互都追加独立事件，即使正文被跨 Run 去重。"""

    def append(self, event: ExtractionEvent) -> None: ...

    def get(self, event_id: str) -> ExtractionEvent | None: ...

    def list_for_task(self, task_run_id: str) -> Sequence[ExtractionEvent]: ...

    def list_for_raw_object(self, raw_object_id: str) -> Sequence[ExtractionEvent]: ...


@runtime_checkable
class AssetMaterializationRepository(Protocol):
    """物化身份和输出证据冻结，状态推进使用乐观并发。"""

    def add(self, materialization: AssetMaterialization) -> None: ...

    def get(self, materialization_id: str) -> AssetMaterialization | None: ...

    def list_for_run(self, run_id: str) -> Sequence[AssetMaterialization]: ...

    def list_for_asset(self, data_asset_id: str) -> Sequence[AssetMaterialization]: ...

    def update_state(
        self,
        materialization: AssetMaterialization,
        *,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class CanonicalPartitionRepository(Protocol):
    """CanonicalPartition 只追加；压实必须创建新分区。"""

    def append(self, partition: CanonicalPartition) -> None: ...

    def get(self, partition_id: str) -> CanonicalPartition | None: ...

    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> Sequence[CanonicalPartition]: ...


@runtime_checkable
class SourceReplicaCoverageRepository(Protocol):
    """L1 覆盖证据只追加；失败和部分结果不进入此仓储。"""

    def append(self, evidence: SourceReplicaCoverageEvidence) -> None: ...

    def get(self, evidence_id: str) -> SourceReplicaCoverageEvidence | None: ...

    def find_reusable(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        source_stream_id: str,
        scope: DataScope,
        materialization_fingerprint: ContentHash,
        at: datetime,
    ) -> SourceReplicaCoverageEvidence | None: ...

    def list_reusable_partitions(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        source_stream_id: str,
        expectations: Sequence[SourceReplicaCoverageExpectation],
        at: datetime,
        limit: int = 1000,
    ) -> Sequence[SourceReplicaCoverageEvidence]: ...

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[SourceReplicaCoverageEvidence]: ...


@runtime_checkable
class StandardDataCoverageRepository(Protocol):
    """L2 覆盖证据只追加；按固定分区 scope hash 精确复用。"""

    def append(self, evidence: StandardDataCoverageEvidence) -> None: ...

    def get(self, evidence_id: str) -> StandardDataCoverageEvidence | None: ...

    def find_reusable(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        scope: DataScope,
        input_snapshot_hash: ContentHash,
        materialization_fingerprint: ContentHash,
        at: datetime,
    ) -> StandardDataCoverageEvidence | None: ...

    def list_reusable_partitions(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        expectations: Sequence[StandardDataCoverageExpectation],
        at: datetime,
        limit: int = 1000,
    ) -> Sequence[StandardDataCoverageEvidence]: ...

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[StandardDataCoverageEvidence]: ...


@runtime_checkable
class DatasetSnapshotRepository(Protocol):
    """Snapshot 只追加，manifest hash 是内容身份。"""

    def append(self, snapshot: DatasetSnapshot) -> None: ...

    def get(self, snapshot_id: str) -> DatasetSnapshot | None: ...

    def get_by_materialization(
        self,
        asset_materialization_id: str,
    ) -> DatasetSnapshot | None: ...

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[DatasetSnapshot]: ...

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        degraded: bool | None,
        before_created_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[DatasetSnapshot]: ...

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        degraded: bool | None,
    ) -> int: ...


@runtime_checkable
class AssetReleaseRepository(Protocol):
    """Release 仅追加；同一资产与通道的 generation 严格连续。"""

    def append(self, release: AssetRelease) -> None: ...

    def get(self, release_id: str) -> AssetRelease | None: ...

    def get_generation(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        generation: int,
    ) -> AssetRelease | None: ...

    def get_latest_at(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        *,
        published_at: datetime,
    ) -> AssetRelease | None: ...

    def get_latest_for_snapshot(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        snapshot_id: str,
        *,
        published_at: datetime,
    ) -> AssetRelease | None: ...

    def list_for_channel(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        *,
        limit: int,
    ) -> Sequence[AssetRelease]: ...

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        channel: ReleaseChannel | None,
        before_published_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[AssetRelease]: ...

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        channel: ReleaseChannel | None,
    ) -> int: ...


@runtime_checkable
class AssetReleaseHeadRepository(Protocol):
    """Head 只能通过 generation 与 lock_version 双重 CAS 推进。"""

    def get(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
    ) -> AssetReleaseHead | None: ...

    def initialize(self, head: AssetReleaseHead) -> None: ...

    def compare_and_swap(
        self,
        head: AssetReleaseHead,
        *,
        expected_generation: int,
        expected_lock_version: int,
    ) -> bool: ...


@runtime_checkable
class LineageEventRepository(Protocol):
    """OpenLineage 对齐事件只追加，并按内部 Run/Dataset 身份查询。"""

    def append(self, event: LineageEvent) -> None: ...

    def get(self, event_id: str) -> LineageEvent | None: ...

    def list_for_run(
        self,
        run_id: str,
        *,
        limit: int | None = None,
    ) -> Sequence[LineageEvent]: ...

    def list_for_dataset(
        self,
        dataset_kind: str,
        internal_id: str,
        *,
        limit: int,
    ) -> Sequence[LineageEvent]: ...


@runtime_checkable
class QueryReceiptRepository(Protocol):
    """正式查询凭据只追加，不持久化结果正文。"""

    def append(self, receipt: QueryReceipt) -> None: ...

    def get(self, receipt_id: str) -> QueryReceipt | None: ...

    def list_for_consumer(
        self,
        consumer_type: str,
        consumer_id: str,
    ) -> Sequence[QueryReceipt]: ...

    def list_for_snapshot(
        self,
        snapshot_id: str,
        *,
        limit: int,
    ) -> Sequence[QueryReceipt]: ...
