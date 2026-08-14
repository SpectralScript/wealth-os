"""SQLAlchemy 数据平台 Unit of Work。"""

from __future__ import annotations

from types import TracebackType
from typing import Self

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from app.application.data import (
    DataConcurrencyError,
    DataPersistenceError,
    DataUnitOfWorkStateError,
)
from app.infrastructure.data.database import data_platform_execution_options
from app.infrastructure.data.repositories import (
    SqlAlchemyAssetCheckDefinitionRepository,
    SqlAlchemyAssetCheckResultRepository,
    SqlAlchemyAssetMaterializationRepository,
    SqlAlchemyAssetReleaseHeadRepository,
    SqlAlchemyAssetReleaseRepository,
    SqlAlchemyAutomationFiringRepository,
    SqlAlchemyAutomationPolicyRepository,
    SqlAlchemyCanonicalPartitionRepository,
    SqlAlchemyCatalogRevisionRepository,
    SqlAlchemyControlAuditRepository,
    SqlAlchemyDataAssetRepository,
    SqlAlchemyDataContractRepository,
    SqlAlchemyDataExecutionAttemptRepository,
    SqlAlchemyDataOutboxEventRepository,
    SqlAlchemyDataRunRepository,
    SqlAlchemyDatasetSnapshotRepository,
    SqlAlchemyDataTaskRunRepository,
    SqlAlchemyDataWatermarkRepository,
    SqlAlchemyExtractionEventRepository,
    SqlAlchemyLineageEventRepository,
    SqlAlchemyMaterializationDefinitionRepository,
    SqlAlchemyQualityIssueRepository,
    SqlAlchemyQualityPolicyVersionRepository,
    SqlAlchemyQueryReceiptRepository,
    SqlAlchemyRawObjectRepository,
    SqlAlchemyRawObjectWriteIntentRepository,
    SqlAlchemyRunPartitionRepository,
    SqlAlchemySourceConfigurationAuditRepository,
    SqlAlchemySourceConnectorRepository,
    SqlAlchemySourceHealthCheckRepository,
    SqlAlchemySourceQuotaAccountRepository,
    SqlAlchemySourceQuotaLedgerRepository,
    SqlAlchemySourceReplicaCoverageRepository,
    SqlAlchemySourceRepository,
    SqlAlchemySourceSelectionPolicyRepository,
    SqlAlchemySourceStreamRepository,
    SqlAlchemyStandardDataCoverageRepository,
    SqlAlchemyStreamDefinitionRepository,
)

DataPlatformSessionFactory = sessionmaker[Session]


def create_data_platform_session_factory(
    engine: sa.Engine,
    *,
    test_mode: bool = False,
) -> DataPlatformSessionFactory:
    """创建带正确 schema 映射且关闭隐式 flush 的 Session 工厂。"""

    options = data_platform_execution_options(
        engine.dialect.name,
        test_mode=test_mode,
    )
    bind = engine.execution_options(**options) if options else engine
    return sessionmaker(
        bind=bind,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


class SqlAlchemyDataPlatformUnitOfWork:
    """一次 context 只允许一个显式 commit，异常和未提交退出均回滚。"""

    catalog_revisions: SqlAlchemyCatalogRevisionRepository
    control_audits: SqlAlchemyControlAuditRepository
    source_connectors: SqlAlchemySourceConnectorRepository
    source_configuration_audits: SqlAlchemySourceConfigurationAuditRepository
    stream_definitions: SqlAlchemyStreamDefinitionRepository
    sources: SqlAlchemySourceRepository
    source_streams: SqlAlchemySourceStreamRepository
    source_health_checks: SqlAlchemySourceHealthCheckRepository
    data_assets: SqlAlchemyDataAssetRepository
    data_contracts: SqlAlchemyDataContractRepository
    materialization_definitions: SqlAlchemyMaterializationDefinitionRepository
    source_selection_policies: SqlAlchemySourceSelectionPolicyRepository
    asset_check_definitions: SqlAlchemyAssetCheckDefinitionRepository
    quality_policy_versions: SqlAlchemyQualityPolicyVersionRepository
    asset_check_results: SqlAlchemyAssetCheckResultRepository
    quality_issues: SqlAlchemyQualityIssueRepository
    automation_policies: SqlAlchemyAutomationPolicyRepository
    automation_firings: SqlAlchemyAutomationFiringRepository
    data_runs: SqlAlchemyDataRunRepository
    outbox_events: SqlAlchemyDataOutboxEventRepository
    run_partitions: SqlAlchemyRunPartitionRepository
    data_watermarks: SqlAlchemyDataWatermarkRepository
    source_quota_accounts: SqlAlchemySourceQuotaAccountRepository
    source_quota_ledger: SqlAlchemySourceQuotaLedgerRepository
    source_replica_coverage: SqlAlchemySourceReplicaCoverageRepository
    standard_data_coverage: SqlAlchemyStandardDataCoverageRepository
    data_task_runs: SqlAlchemyDataTaskRunRepository
    execution_attempts: SqlAlchemyDataExecutionAttemptRepository
    raw_objects: SqlAlchemyRawObjectRepository
    raw_object_write_intents: SqlAlchemyRawObjectWriteIntentRepository
    extraction_events: SqlAlchemyExtractionEventRepository
    asset_materializations: SqlAlchemyAssetMaterializationRepository
    canonical_partitions: SqlAlchemyCanonicalPartitionRepository
    dataset_snapshots: SqlAlchemyDatasetSnapshotRepository
    asset_releases: SqlAlchemyAssetReleaseRepository
    asset_release_heads: SqlAlchemyAssetReleaseHeadRepository
    lineage_events: SqlAlchemyLineageEventRepository
    query_receipts: SqlAlchemyQueryReceiptRepository

    def __init__(self, session_factory: DataPlatformSessionFactory) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._committed = False

    def __enter__(self) -> Self:
        if self._session is not None:
            raise DataUnitOfWorkStateError("同一个 Unit of Work 不能嵌套或重复进入。")
        session = self._session_factory()
        self._session = session
        self._committed = False
        self.catalog_revisions = SqlAlchemyCatalogRevisionRepository(session)
        self.control_audits = SqlAlchemyControlAuditRepository(session)
        self.source_connectors = SqlAlchemySourceConnectorRepository(session)
        self.source_configuration_audits = SqlAlchemySourceConfigurationAuditRepository(session)
        self.stream_definitions = SqlAlchemyStreamDefinitionRepository(session)
        self.sources = SqlAlchemySourceRepository(session)
        self.source_streams = SqlAlchemySourceStreamRepository(session)
        self.source_health_checks = SqlAlchemySourceHealthCheckRepository(session)
        self.data_assets = SqlAlchemyDataAssetRepository(session)
        self.data_contracts = SqlAlchemyDataContractRepository(session)
        self.materialization_definitions = SqlAlchemyMaterializationDefinitionRepository(session)
        self.source_selection_policies = SqlAlchemySourceSelectionPolicyRepository(session)
        self.asset_check_definitions = SqlAlchemyAssetCheckDefinitionRepository(session)
        self.quality_policy_versions = SqlAlchemyQualityPolicyVersionRepository(session)
        self.asset_check_results = SqlAlchemyAssetCheckResultRepository(session)
        self.quality_issues = SqlAlchemyQualityIssueRepository(session)
        self.automation_policies = SqlAlchemyAutomationPolicyRepository(session)
        self.automation_firings = SqlAlchemyAutomationFiringRepository(session)
        self.data_runs = SqlAlchemyDataRunRepository(session)
        self.outbox_events = SqlAlchemyDataOutboxEventRepository(session)
        self.run_partitions = SqlAlchemyRunPartitionRepository(session)
        self.data_watermarks = SqlAlchemyDataWatermarkRepository(session)
        self.source_quota_accounts = SqlAlchemySourceQuotaAccountRepository(session)
        self.source_quota_ledger = SqlAlchemySourceQuotaLedgerRepository(session)
        self.source_replica_coverage = SqlAlchemySourceReplicaCoverageRepository(session)
        self.standard_data_coverage = SqlAlchemyStandardDataCoverageRepository(session)
        self.data_task_runs = SqlAlchemyDataTaskRunRepository(session)
        self.execution_attempts = SqlAlchemyDataExecutionAttemptRepository(session)
        self.raw_objects = SqlAlchemyRawObjectRepository(session)
        self.raw_object_write_intents = SqlAlchemyRawObjectWriteIntentRepository(session)
        self.extraction_events = SqlAlchemyExtractionEventRepository(session)
        self.asset_materializations = SqlAlchemyAssetMaterializationRepository(session)
        self.canonical_partitions = SqlAlchemyCanonicalPartitionRepository(session)
        self.dataset_snapshots = SqlAlchemyDatasetSnapshotRepository(session)
        self.asset_releases = SqlAlchemyAssetReleaseRepository(session)
        self.asset_release_heads = SqlAlchemyAssetReleaseHeadRepository(session)
        self.lineage_events = SqlAlchemyLineageEventRepository(session)
        self.query_receipts = SqlAlchemyQueryReceiptRepository(session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        session = self._session
        if session is None:
            return
        try:
            if not self._committed or exc_type is not None:
                session.rollback()
        finally:
            session.close()
            self._session = None
            self._committed = False

    def _active_session(self) -> Session:
        if self._session is None:
            raise DataUnitOfWorkStateError("Unit of Work 尚未进入或已经关闭。")
        return self._session

    def commit(self) -> None:
        session = self._active_session()
        if self._committed:
            raise DataUnitOfWorkStateError("同一个 Unit of Work 事务只能提交一次。")
        try:
            session.commit()
        except (IntegrityError, StaleDataError) as exc:
            session.rollback()
            raise DataConcurrencyError("数据平台事务发生并发或唯一身份冲突。") from exc
        except SQLAlchemyError as exc:
            session.rollback()
            raise DataPersistenceError("数据平台事务提交失败。") from exc
        self._committed = True

    def flush(self) -> None:
        session = self._active_session()
        try:
            session.flush()
        except (IntegrityError, StaleDataError) as exc:
            session.rollback()
            raise DataConcurrencyError("数据平台 flush 发生并发或唯一身份冲突。") from exc
        except SQLAlchemyError as exc:
            session.rollback()
            raise DataPersistenceError("数据平台 flush 失败。") from exc

    def rollback(self) -> None:
        session = self._active_session()
        session.rollback()
        self._committed = False
