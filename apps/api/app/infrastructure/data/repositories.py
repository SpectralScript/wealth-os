"""数据平台聚合的 SQLAlchemy Repository 实现。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Session, aliased, joinedload, selectinload

from app.application.data import DataConcurrencyError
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
    CommittedCheckpoint,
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
    DefinitionLifecycle,
    DefinitionStatus,
    DefinitionValidationMode,
    ExtractionEvent,
    FrozenSourceBinding,
    LineageEvent,
    MaterializationDefinition,
    MaterializationInput,
    OutboxEventStatus,
    PublishedDefinitionStatus,
    QualityIssue,
    QualityIssueStatus,
    QualityPolicyCheckSpec,
    QualityPolicyVersion,
    QueryReceipt,
    QuotaEstimate,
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
    SourceSelectionPolicyEntry,
    SourceStream,
    StandardDataCoverageEvidence,
    StandardDataCoverageExpectation,
    StreamDefinition,
    StreamKey,
    TimeRange,
    stable_hash,
)
from app.infrastructure.data.catalog_models import CatalogRevisionModel
from app.infrastructure.data.control_audit_models import ControlAuditEventModel
from app.infrastructure.data.lineage_models import LineageEventModel, QueryReceiptModel
from app.infrastructure.data.mapping import (
    domain_from_model,
    domain_to_model_values,
    encode_json_value,
    model_from_domain,
)
from app.infrastructure.data.materialization_fact_models import (
    AssetMaterializationModel,
    CanonicalPartitionModel,
    ExtractionEventModel,
    RawObjectModel,
    SourceReplicaCoverageEvidenceModel,
    StandardDataCoverageEvidenceModel,
)
from app.infrastructure.data.models import (
    AssetCheckDefinitionModel,
    AssetCheckResultModel,
    DataAssetModel,
    DataContractModel,
    MaterializationDefinitionModel,
    MaterializationInputModel,
    QualityIssueModel,
    QualityIssueResultLinkModel,
    QualityPolicyCheckSpecModel,
    QualityPolicyVersionModel,
    SourceConnectorModel,
    SourceHealthCheckModel,
    SourceModel,
    SourceSelectionPolicyEntryModel,
    SourceSelectionPolicyModel,
    SourceStreamModel,
    StreamDefinitionModel,
)
from app.infrastructure.data.orchestration_models import (
    AutomationFiringModel,
    AutomationPolicyModel,
    DataExecutionAttemptModel,
    DataOutboxEventModel,
    DataRunModel,
    DataRunSourceBindingModel,
    DataTaskRunModel,
    RunPartitionModel,
)
from app.infrastructure.data.planning_models import (
    DataWatermarkModel,
    SourceQuotaAccountModel,
    SourceQuotaLedgerEntryModel,
)
from app.infrastructure.data.raw_ingestion_models import RawObjectWriteIntentModel
from app.infrastructure.data.release_models import (
    AssetReleaseHeadModel,
    AssetReleaseModel,
    DatasetSnapshotModel,
)
from app.infrastructure.data.source_control_models import (
    SourceConfigurationAuditEventModel,
)

_PUBLISHED_TRANSITIONS = {
    PublishedDefinitionStatus.ACTIVE: PublishedDefinitionStatus.DEPRECATED,
    PublishedDefinitionStatus.DEPRECATED: PublishedDefinitionStatus.RETIRED,
}
_ASSET_TRANSITIONS = {
    AssetStatus.ACTIVE: AssetStatus.DEPRECATED,
    AssetStatus.DEPRECATED: AssetStatus.RETIRED,
}
_CATALOG_TRANSITIONS = {
    CatalogRevisionStatus.REGISTERED: CatalogRevisionStatus.ACTIVE,
    CatalogRevisionStatus.ACTIVE: CatalogRevisionStatus.SUPERSEDED,
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _rowcount(result: object) -> int:
    value = getattr(result, "rowcount", None)
    return value if isinstance(value, int) else 0


class _Repository[DomainT, ModelT: DeclarativeBase]:
    domain_type: type[DomainT]
    model_type: type[ModelT]

    def __init__(self, session: Session) -> None:
        self._session = session

    def _add(
        self,
        entity: DomainT,
        *,
        exclude: frozenset[str] = frozenset(),
        overrides: Mapping[str, object] | None = None,
    ) -> ModelT:
        model = model_from_domain(
            entity,
            self.model_type,
            exclude=exclude,
            overrides=overrides,
        )
        self._session.add(model)
        return model

    def _domain(
        self,
        model: ModelT,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> DomainT:
        return domain_from_model(model, self.domain_type, overrides=overrides)

    def _one(
        self,
        statement: sa.Select[tuple[ModelT]],
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> DomainT | None:
        model = self._session.scalars(statement).one_or_none()
        return None if model is None else self._domain(model, overrides=overrides)

    def _many(self, statement: sa.Select[tuple[ModelT]]) -> Sequence[DomainT]:
        return tuple(self._domain(model) for model in self._session.scalars(statement).all())

    def _cas_update(
        self,
        *criteria: sa.ColumnElement[bool],
        values: Mapping[str, object],
    ) -> bool:
        statement = sa.update(self.model_type).where(*criteria).values(**values)
        result = self._session.execute(statement)
        self._session.expire_all()
        return _rowcount(result) == 1

    def _required_update(
        self,
        *criteria: sa.ColumnElement[bool],
        values: Mapping[str, object],
        message: str,
    ) -> None:
        if not self._cas_update(*criteria, values=values):
            raise DataConcurrencyError(message)


class SqlAlchemyCatalogRevisionRepository(_Repository[CatalogRevision, CatalogRevisionModel]):
    domain_type = CatalogRevision
    model_type = CatalogRevisionModel

    def add(self, revision: CatalogRevision) -> None:
        self._add(revision)

    def get(self, revision_id: str) -> CatalogRevision | None:
        return self._one(
            sa.select(CatalogRevisionModel).where(CatalogRevisionModel.id == revision_id)
        )

    def get_by_hash(self, catalog_hash: ContentHash) -> CatalogRevision | None:
        return self._one(
            sa.select(CatalogRevisionModel).where(
                CatalogRevisionModel.catalog_hash == catalog_hash.value
            )
        )

    def get_active(self) -> CatalogRevision | None:
        return self._one(
            sa.select(CatalogRevisionModel).where(
                CatalogRevisionModel.status == CatalogRevisionStatus.ACTIVE.value
            )
        )

    def get_latest(self) -> CatalogRevision | None:
        return self._one(
            sa.select(CatalogRevisionModel).order_by(CatalogRevisionModel.revision.desc()).limit(1)
        )

    def list_revisions(self) -> Sequence[CatalogRevision]:
        return self._many(sa.select(CatalogRevisionModel).order_by(CatalogRevisionModel.revision))

    def transition_status(
        self,
        revision_id: str,
        *,
        expected: CatalogRevisionStatus,
        target: CatalogRevisionStatus,
        actor: str,
        occurred_at: datetime,
    ) -> bool:
        if _CATALOG_TRANSITIONS.get(expected) is not target:
            raise ValueError(f"CatalogRevision 不允许从 {expected.value} 转移到 {target.value}。")
        actor_field, timestamp_field = (
            ("activated_by", "activated_at")
            if target is CatalogRevisionStatus.ACTIVE
            else ("superseded_by", "superseded_at")
        )
        return self._cas_update(
            CatalogRevisionModel.id == revision_id,
            CatalogRevisionModel.status == expected.value,
            values={
                "status": target.value,
                actor_field: actor,
                timestamp_field: occurred_at,
            },
        )


class SqlAlchemySourceConnectorRepository(_Repository[SourceConnector, SourceConnectorModel]):
    domain_type = SourceConnector
    model_type = SourceConnectorModel

    def add_revision(self, connector: SourceConnector) -> None:
        self._add(connector, overrides={"id": str(uuid4())})

    def get_revision(self, code: ConnectorCode, revision: int) -> SourceConnector | None:
        return self._one(
            sa.select(SourceConnectorModel).where(
                SourceConnectorModel.code == code.value,
                SourceConnectorModel.revision == revision,
            )
        )

    def get_active(self, code: ConnectorCode) -> SourceConnector | None:
        return self._one(
            sa.select(SourceConnectorModel).where(
                SourceConnectorModel.code == code.value,
                SourceConnectorModel.status == PublishedDefinitionStatus.ACTIVE.value,
            )
        )

    def list_active(self) -> Sequence[SourceConnector]:
        return self._many(
            sa.select(SourceConnectorModel)
            .where(SourceConnectorModel.status == PublishedDefinitionStatus.ACTIVE.value)
            .order_by(SourceConnectorModel.code, SourceConnectorModel.revision)
        )

    def list_revisions(self, code: ConnectorCode) -> Sequence[SourceConnector]:
        return self._many(
            sa.select(SourceConnectorModel)
            .where(SourceConnectorModel.code == code.value)
            .order_by(SourceConnectorModel.revision)
        )

    def transition_status(
        self,
        code: ConnectorCode,
        revision: int,
        *,
        expected: PublishedDefinitionStatus,
        target: PublishedDefinitionStatus,
    ) -> bool:
        if _PUBLISHED_TRANSITIONS.get(expected) is not target:
            raise ValueError(f"SourceConnector 不允许从 {expected.value} 转移到 {target.value}。")
        values: dict[str, object] = {"status": target.value}
        values[
            "deprecated_at" if target is PublishedDefinitionStatus.DEPRECATED else "retired_at"
        ] = _utc_now()
        return self._cas_update(
            SourceConnectorModel.code == code.value,
            SourceConnectorModel.revision == revision,
            SourceConnectorModel.status == expected.value,
            values=values,
        )


class SqlAlchemyStreamDefinitionRepository(_Repository[StreamDefinition, StreamDefinitionModel]):
    domain_type = StreamDefinition
    model_type = StreamDefinitionModel

    def _connector_id(self, code: ConnectorCode, revision: int) -> str:
        pending = next(
            (
                item
                for item in self._session.new
                if isinstance(item, SourceConnectorModel)
                and item.code == code.value
                and item.revision == revision
            ),
            None,
        )
        if pending is not None:
            return pending.id
        connector_id = self._session.scalar(
            sa.select(SourceConnectorModel.id).where(
                SourceConnectorModel.code == code.value,
                SourceConnectorModel.revision == revision,
            )
        )
        if connector_id is None:
            raise DataConcurrencyError("StreamDefinition 引用的 SourceConnector 修订不存在。")
        return connector_id

    def _domain(
        self, model: StreamDefinitionModel, *, overrides: Mapping[str, object] | None = None
    ) -> StreamDefinition:
        connector = model.connector
        return domain_from_model(
            model,
            StreamDefinition,
            overrides={
                "connector_code": connector.code,
                "connector_revision": connector.revision,
                **dict(overrides or {}),
            },
        )

    def add_revision(self, stream: StreamDefinition) -> None:
        self._add(
            stream,
            exclude=frozenset({"connector_code", "connector_revision"}),
            overrides={
                "source_connector_id": self._connector_id(
                    stream.connector_code,
                    stream.connector_revision,
                )
            },
        )

    def _base(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
    ) -> sa.Select[tuple[StreamDefinitionModel]]:
        return (
            sa.select(StreamDefinitionModel)
            .join(SourceConnectorModel)
            .where(
                SourceConnectorModel.code == connector_code.value,
                SourceConnectorModel.revision == connector_revision,
                StreamDefinitionModel.stream_key == stream_key.value,
            )
        )

    def get_revision(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
        revision: int,
    ) -> StreamDefinition | None:
        return self._one(
            self._base(connector_code, connector_revision, stream_key).where(
                StreamDefinitionModel.revision == revision
            )
        )

    def get_active(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
    ) -> StreamDefinition | None:
        return self._one(
            self._base(connector_code, connector_revision, stream_key).where(
                StreamDefinitionModel.status == PublishedDefinitionStatus.ACTIVE.value
            )
        )

    def list_active(self) -> Sequence[StreamDefinition]:
        return self._many(
            sa.select(StreamDefinitionModel)
            .join(SourceConnectorModel)
            .options(joinedload(StreamDefinitionModel.connector))
            .where(
                SourceConnectorModel.status == PublishedDefinitionStatus.ACTIVE.value,
                StreamDefinitionModel.status == PublishedDefinitionStatus.ACTIVE.value,
            )
            .order_by(
                SourceConnectorModel.code,
                SourceConnectorModel.revision,
                StreamDefinitionModel.stream_key,
                StreamDefinitionModel.revision,
            )
        )

    def list_revisions(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
    ) -> Sequence[StreamDefinition]:
        return self._many(
            self._base(connector_code, connector_revision, stream_key).order_by(
                StreamDefinitionModel.revision
            )
        )

    def transition_status(
        self,
        connector_code: ConnectorCode,
        connector_revision: int,
        stream_key: StreamKey,
        revision: int,
        *,
        expected: PublishedDefinitionStatus,
        target: PublishedDefinitionStatus,
    ) -> bool:
        if _PUBLISHED_TRANSITIONS.get(expected) is not target:
            raise ValueError(f"StreamDefinition 不允许从 {expected.value} 转移到 {target.value}。")
        connector_id = self._connector_id(connector_code, connector_revision)
        values: dict[str, object] = {"status": target.value}
        values[
            "deprecated_at" if target is PublishedDefinitionStatus.DEPRECATED else "retired_at"
        ] = _utc_now()
        return self._cas_update(
            StreamDefinitionModel.source_connector_id == connector_id,
            StreamDefinitionModel.stream_key == stream_key.value,
            StreamDefinitionModel.revision == revision,
            StreamDefinitionModel.status == expected.value,
            values=values,
        )


class SqlAlchemySourceRepository(_Repository[Source, SourceModel]):
    domain_type = Source
    model_type = SourceModel

    def _domain(
        self, model: SourceModel, *, overrides: Mapping[str, object] | None = None
    ) -> Source:
        return domain_from_model(
            model,
            Source,
            overrides={
                "connector_code": model.connector.code,
                "connector_revision": model.connector.revision,
                **dict(overrides or {}),
            },
        )

    def _connector_id(self, source: Source) -> str:
        pending = next(
            (
                item
                for item in self._session.new
                if isinstance(item, SourceConnectorModel)
                and item.code == source.connector_code.value
                and item.revision == source.connector_revision
            ),
            None,
        )
        if pending is not None:
            return pending.id
        connector_id = self._session.scalar(
            sa.select(SourceConnectorModel.id).where(
                SourceConnectorModel.code == source.connector_code.value,
                SourceConnectorModel.revision == source.connector_revision,
            )
        )
        if connector_id is None:
            raise DataConcurrencyError("Source 引用的 SourceConnector 修订不存在。")
        return connector_id

    def add(self, source: Source) -> None:
        self._add(
            source,
            exclude=frozenset({"connector_code", "connector_revision"}),
            overrides={
                "source_connector_id": self._connector_id(source),
                "connector_code": source.connector_code.value,
            },
        )

    def get(self, source_id: str) -> Source | None:
        return self._one(sa.select(SourceModel).where(SourceModel.id == source_id))

    def get_by_key(self, source_key: SourceKey) -> Source | None:
        return self._one(
            sa.select(SourceModel).where(
                SourceModel.source_key == source_key.value,
            )
        )

    def list_all(self) -> Sequence[Source]:
        return self._many(
            sa.select(SourceModel)
            .options(joinedload(SourceModel.connector))
            .order_by(SourceModel.source_key)
        )

    def list_by_connector(self, connector_code: ConnectorCode) -> Sequence[Source]:
        return self._many(
            sa.select(SourceModel)
            .join(
                SourceConnectorModel,
                SourceModel.source_connector_id == SourceConnectorModel.id,
            )
            .options(joinedload(SourceModel.connector))
            .where(SourceConnectorModel.code == connector_code.value)
            .order_by(SourceModel.source_key)
        )

    def update(self, source: Source, *, expected_lock_version: int) -> bool:
        values = domain_to_model_values(
            source,
            SourceModel,
            exclude=frozenset(
                {
                    "id",
                    "connector_code",
                    "connector_revision",
                    "source_key",
                    "created_by",
                }
            ),
        )
        return self._cas_update(
            SourceModel.id == source.id,
            SourceModel.lock_version == expected_lock_version,
            values=values,
        )

    def update_health_projection(
        self,
        source_id: str,
        *,
        health_status: SourceHealthStatus,
        last_checked_at: datetime | None,
        expected_lock_version: int,
    ) -> bool:
        return self._cas_update(
            SourceModel.id == source_id,
            SourceModel.lock_version == expected_lock_version,
            values={
                "health_status": health_status.value,
                "last_checked_at": last_checked_at,
                "lock_version": SourceModel.lock_version + 1,
            },
        )


class SqlAlchemySourceStreamRepository(_Repository[SourceStream, SourceStreamModel]):
    domain_type = SourceStream
    model_type = SourceStreamModel

    def _references(self, source_stream: SourceStream) -> tuple[SourceModel, StreamDefinitionModel]:
        source = self._session.scalar(
            sa.select(SourceModel).where(
                SourceModel.id == source_stream.source_id,
                SourceModel.source_key == source_stream.source_key.value,
            )
        )
        definition = self._session.scalar(
            sa.select(StreamDefinitionModel)
            .join(SourceConnectorModel)
            .where(
                StreamDefinitionModel.id == source_stream.stream_definition_id,
                StreamDefinitionModel.stream_key == source_stream.stream_key.value,
                StreamDefinitionModel.revision == source_stream.stream_revision,
                SourceConnectorModel.code == source_stream.connector_code.value,
                SourceConnectorModel.revision == source_stream.connector_revision,
            )
        )
        if (
            source is None
            or definition is None
            or source.source_connector_id != definition.source_connector_id
        ):
            raise DataConcurrencyError(
                "SourceStream 的 Source、Connector 与 StreamDefinition 上下文不一致。"
            )
        return source, definition

    def _domain(
        self, model: SourceStreamModel, *, overrides: Mapping[str, object] | None = None
    ) -> SourceStream:
        source = self._session.get(SourceModel, model.source_id)
        definition = self._session.get(StreamDefinitionModel, model.stream_definition_id)
        if source is None or definition is None:
            raise DataConcurrencyError("SourceStream 引用的 Source 或 StreamDefinition 已缺失。")
        connector = self._session.get(SourceConnectorModel, model.source_connector_id)
        if connector is None:
            raise DataConcurrencyError("SourceStream 引用的 Connector 已缺失。")
        return domain_from_model(
            model,
            SourceStream,
            overrides={
                "source_key": source.source_key,
                "connector_code": connector.code,
                "connector_revision": connector.revision,
                "stream_key": definition.stream_key,
                "stream_revision": definition.revision,
                **dict(overrides or {}),
            },
        )

    def add(self, source_stream: SourceStream) -> None:
        source, definition = self._references(source_stream)
        self._add(
            source_stream,
            exclude=frozenset(
                {
                    "source_key",
                    "connector_code",
                    "connector_revision",
                    "stream_key",
                    "stream_revision",
                }
            ),
            overrides={
                "source_connector_id": source.source_connector_id,
                "stream_definition_id": definition.id,
            },
        )

    def get(self, source_stream_id: str) -> SourceStream | None:
        return self._one(
            sa.select(SourceStreamModel).where(SourceStreamModel.id == source_stream_id)
        )

    def list_by_source(self, source_id: str) -> Sequence[SourceStream]:
        return self._many(
            sa.select(SourceStreamModel)
            .where(SourceStreamModel.source_id == source_id)
            .order_by(SourceStreamModel.id)
        )

    def get_by_definition(
        self,
        source_id: str,
        stream_definition_id: str,
    ) -> SourceStream | None:
        return self._one(
            sa.select(SourceStreamModel).where(
                SourceStreamModel.source_id == source_id,
                SourceStreamModel.stream_definition_id == stream_definition_id,
            )
        )

    def update(
        self,
        source_stream: SourceStream,
        *,
        expected_lock_version: int,
    ) -> bool:
        values = domain_to_model_values(
            source_stream,
            SourceStreamModel,
            exclude=frozenset(
                {
                    "id",
                    "source_id",
                    "source_key",
                    "connector_code",
                    "connector_revision",
                    "stream_definition_id",
                    "stream_key",
                    "stream_revision",
                }
            ),
        )
        return self._cas_update(
            SourceStreamModel.id == source_stream.id,
            SourceStreamModel.lock_version == expected_lock_version,
            values=values,
        )

    def update_health_projection(
        self,
        source_stream_id: str,
        *,
        health_status: SourceHealthStatus,
        last_schema_probe_at: datetime | None,
        expected_lock_version: int,
    ) -> bool:
        return self._cas_update(
            SourceStreamModel.id == source_stream_id,
            SourceStreamModel.lock_version == expected_lock_version,
            values={
                "health_status": health_status.value,
                "last_schema_probe_at": last_schema_probe_at,
                "lock_version": SourceStreamModel.lock_version + 1,
            },
        )


class SqlAlchemySourceHealthCheckRepository(_Repository[SourceHealthCheck, SourceHealthCheckModel]):
    domain_type = SourceHealthCheck
    model_type = SourceHealthCheckModel

    def append(self, health_check: SourceHealthCheck) -> None:
        self._add(health_check)

    def latest_for_stream(self, source_stream_id: str) -> SourceHealthCheck | None:
        return self._one(
            sa.select(SourceHealthCheckModel)
            .where(SourceHealthCheckModel.source_stream_id == source_stream_id)
            .order_by(SourceHealthCheckModel.checked_at.desc())
            .limit(1)
        )

    def latest_by_kind(self, source_stream_id: str) -> Sequence[SourceHealthCheck]:
        ranked = (
            sa.select(
                SourceHealthCheckModel.id.label("id"),
                sa.func.row_number()
                .over(
                    partition_by=SourceHealthCheckModel.kind,
                    order_by=(
                        SourceHealthCheckModel.checked_at.desc(),
                        SourceHealthCheckModel.id.desc(),
                    ),
                )
                .label("rank"),
            )
            .where(SourceHealthCheckModel.source_stream_id == source_stream_id)
            .subquery()
        )
        return self._many(
            sa.select(SourceHealthCheckModel)
            .join(ranked, ranked.c.id == SourceHealthCheckModel.id)
            .where(ranked.c.rank == 1)
            .order_by(SourceHealthCheckModel.kind)
        )

    def list_for_stream(
        self,
        source_stream_id: str,
        *,
        limit: int,
    ) -> Sequence[SourceHealthCheck]:
        return self._many(
            sa.select(SourceHealthCheckModel)
            .where(SourceHealthCheckModel.source_stream_id == source_stream_id)
            .order_by(SourceHealthCheckModel.checked_at.desc())
            .limit(limit)
        )


class SqlAlchemySourceConfigurationAuditRepository(
    _Repository[SourceConfigurationAuditEvent, SourceConfigurationAuditEventModel]
):
    domain_type = SourceConfigurationAuditEvent
    model_type = SourceConfigurationAuditEventModel

    def append(self, event: SourceConfigurationAuditEvent) -> None:
        self._add(event)

    def list_for_source(
        self,
        source_id: str,
        *,
        limit: int,
    ) -> Sequence[SourceConfigurationAuditEvent]:
        return self._many(
            sa.select(SourceConfigurationAuditEventModel)
            .where(SourceConfigurationAuditEventModel.source_id == source_id)
            .order_by(
                SourceConfigurationAuditEventModel.occurred_at.desc(),
                SourceConfigurationAuditEventModel.id.desc(),
            )
            .limit(limit)
        )


class SqlAlchemyControlAuditRepository(_Repository[ControlAuditEvent, ControlAuditEventModel]):
    domain_type = ControlAuditEvent
    model_type = ControlAuditEventModel

    def append(self, event: ControlAuditEvent) -> None:
        self._add(event)

    def list_for_resource(
        self,
        resource_type: str,
        resource_id: str,
        *,
        limit: int,
    ) -> Sequence[ControlAuditEvent]:
        return self._many(
            sa.select(ControlAuditEventModel)
            .where(
                ControlAuditEventModel.resource_type == resource_type,
                ControlAuditEventModel.resource_id == resource_id,
            )
            .order_by(
                ControlAuditEventModel.occurred_at.desc(),
                ControlAuditEventModel.id.desc(),
            )
            .limit(limit)
        )


class SqlAlchemyDataAssetRepository(_Repository[DataAsset, DataAssetModel]):
    domain_type = DataAsset
    model_type = DataAssetModel

    def add(self, asset: DataAsset) -> None:
        self._add(asset)

    def get(self, asset_id: str) -> DataAsset | None:
        return self._one(sa.select(DataAssetModel).where(DataAssetModel.id == asset_id))

    def get_by_key(self, asset_key: AssetKey) -> DataAsset | None:
        return self._one(
            sa.select(DataAssetModel).where(DataAssetModel.asset_key == asset_key.value)
        )

    def list_all(self) -> Sequence[DataAsset]:
        return self._many(sa.select(DataAssetModel).order_by(DataAssetModel.asset_key))

    def list_by_domain(self, domain: str) -> Sequence[DataAsset]:
        return self._many(
            sa.select(DataAssetModel)
            .where(DataAssetModel.domain == domain)
            .order_by(DataAssetModel.asset_key)
        )

    def update_catalog(self, asset: DataAsset) -> None:
        values = domain_to_model_values(
            asset,
            DataAssetModel,
            exclude=frozenset(
                {
                    "id",
                    "asset_key",
                    "asset_kind",
                    "data_layer",
                    "asset_subtype",
                    "status",
                    "created_at",
                }
            ),
        )
        self._required_update(
            DataAssetModel.id == asset.id,
            values=values,
            message="DataAsset 不存在，无法更新目录元数据。",
        )

    def transition_status(
        self,
        asset_key: AssetKey,
        *,
        expected: AssetStatus,
        target: AssetStatus,
    ) -> bool:
        if _ASSET_TRANSITIONS.get(expected) is not target:
            raise ValueError(f"DataAsset 不允许从 {expected.value} 转移到 {target.value}。")
        timestamp_field = "deprecated_at" if target is AssetStatus.DEPRECATED else "retired_at"
        return self._cas_update(
            DataAssetModel.asset_key == asset_key.value,
            DataAssetModel.status == expected.value,
            values={"status": target.value, timestamp_field: _utc_now()},
        )


class SqlAlchemyDataContractRepository(_Repository[DataContract, DataContractModel]):
    domain_type = DataContract
    model_type = DataContractModel

    def _asset_id(self, asset_key: AssetKey) -> str | None:
        return self._session.scalar(
            sa.select(DataAssetModel.id).where(DataAssetModel.asset_key == asset_key.value)
        )

    def _base(self, asset_key: AssetKey) -> sa.Select[tuple[DataContractModel]]:
        return (
            sa.select(DataContractModel)
            .join(DataAssetModel)
            .where(DataAssetModel.asset_key == asset_key.value)
        )

    def add_revision(self, contract: DataContract) -> None:
        self._add(contract)

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ) -> DataContract | None:
        return self._one(self._base(asset_key).where(DataContractModel.version == version.value))

    def get_active(self, asset_key: AssetKey) -> DataContract | None:
        return self._one(
            self._base(asset_key).where(DataContractModel.status == DefinitionStatus.ACTIVE.value)
        )

    def list_revisions(self, asset_key: AssetKey) -> Sequence[DataContract]:
        return self._many(self._base(asset_key).order_by(DataContractModel.version))

    def update_draft(self, contract: DataContract) -> None:
        values = domain_to_model_values(
            contract,
            DataContractModel,
            exclude=frozenset(
                {
                    "id",
                    "data_asset_id",
                    "version",
                    "status",
                    "created_by",
                    "created_at",
                    "published_at",
                }
            ),
        )
        self._required_update(
            DataContractModel.id == contract.id,
            DataContractModel.status == DefinitionStatus.DRAFT.value,
            values=values,
            message="DataContract draft 不存在或已冻结。",
        )

    def transition_status(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool:
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=expected,
        ).transition(target)
        asset_id = self._asset_id(asset_key)
        if asset_id is None:
            return False
        values: dict[str, object] = {"status": target.value}
        if target is DefinitionStatus.ACTIVE:
            values.update({"published_at": _utc_now()})
        elif target is DefinitionStatus.DEPRECATED:
            values.update({"deprecated_at": _utc_now()})
        elif target is DefinitionStatus.RETIRED:
            values.update({"retired_at": _utc_now()})
        return self._cas_update(
            DataContractModel.data_asset_id == asset_id,
            DataContractModel.version == version.value,
            DataContractModel.status == expected.value,
            values=values,
        )


class SqlAlchemyMaterializationDefinitionRepository(
    _Repository[MaterializationDefinition, MaterializationDefinitionModel]
):
    domain_type = MaterializationDefinition
    model_type = MaterializationDefinitionModel

    def _domain(
        self,
        model: MaterializationDefinitionModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> MaterializationDefinition:
        return domain_from_model(
            model,
            MaterializationDefinition,
            overrides={
                "inputs": tuple(
                    domain_from_model(item, MaterializationInput) for item in model.inputs
                ),
                **dict(overrides or {}),
            },
        )

    def _model(self, definition: MaterializationDefinition) -> MaterializationDefinitionModel:
        model = model_from_domain(
            definition,
            MaterializationDefinitionModel,
            exclude=frozenset({"inputs"}),
        )
        model.inputs = [
            model_from_domain(
                item,
                MaterializationInputModel,
                overrides={"materialization_definition_id": definition.id},
            )
            for item in definition.inputs
        ]
        return model

    def add_revision(self, definition: MaterializationDefinition) -> None:
        self._session.add(self._model(definition))

    def _base(self, code: DefinitionCode) -> sa.Select[tuple[MaterializationDefinitionModel]]:
        return (
            sa.select(MaterializationDefinitionModel)
            .options(selectinload(MaterializationDefinitionModel.inputs))
            .where(MaterializationDefinitionModel.code == code.value)
        )

    def get_revision(
        self,
        code: DefinitionCode,
        version: int,
    ) -> MaterializationDefinition | None:
        return self._one(self._base(code).where(MaterializationDefinitionModel.version == version))

    def get(self, definition_id: str) -> MaterializationDefinition | None:
        return self._one(
            sa.select(MaterializationDefinitionModel)
            .options(selectinload(MaterializationDefinitionModel.inputs))
            .where(MaterializationDefinitionModel.id == definition_id)
        )

    def list_revisions(
        self,
        code: DefinitionCode,
    ) -> Sequence[MaterializationDefinition]:
        return self._many(self._base(code).order_by(MaterializationDefinitionModel.version))

    def list_active_for_contract(
        self,
        data_contract_id: str,
    ) -> Sequence[MaterializationDefinition]:
        return self._many(
            sa.select(MaterializationDefinitionModel)
            .options(selectinload(MaterializationDefinitionModel.inputs))
            .where(
                MaterializationDefinitionModel.data_contract_id == data_contract_id,
                MaterializationDefinitionModel.status == DefinitionStatus.ACTIVE.value,
            )
            .order_by(MaterializationDefinitionModel.code)
        )

    def list_for_asset(self, data_asset_id: str) -> Sequence[MaterializationDefinition]:
        return self._many(
            sa.select(MaterializationDefinitionModel)
            .join(DataContractModel)
            .options(selectinload(MaterializationDefinitionModel.inputs))
            .where(DataContractModel.data_asset_id == data_asset_id)
            .order_by(
                MaterializationDefinitionModel.code,
                MaterializationDefinitionModel.version,
            )
        )

    def list_asset_dependencies_for_stream_capabilities(
        self,
        capability_codes: frozenset[CapabilityCode],
    ) -> Mapping[CapabilityCode, tuple[AssetKey, ...]]:
        if not capability_codes:
            return {}
        values = tuple(item.value for item in capability_codes)
        rows = self._session.execute(
            sa.select(
                MaterializationInputModel.stream_capability_code,
                DataAssetModel.asset_key,
            )
            .join(
                MaterializationDefinitionModel,
                MaterializationDefinitionModel.id
                == MaterializationInputModel.materialization_definition_id,
            )
            .join(
                DataContractModel,
                DataContractModel.id == MaterializationDefinitionModel.data_contract_id,
            )
            .join(DataAssetModel, DataAssetModel.id == DataContractModel.data_asset_id)
            .where(
                MaterializationInputModel.stream_capability_code.in_(values),
                MaterializationDefinitionModel.status == DefinitionStatus.ACTIVE.value,
            )
            .distinct()
            .order_by(
                MaterializationInputModel.stream_capability_code,
                DataAssetModel.asset_key,
            )
        ).all()
        grouped: dict[CapabilityCode, list[AssetKey]] = {item: [] for item in capability_codes}
        for capability_value, asset_key_value in rows:
            grouped[CapabilityCode(capability_value)].append(AssetKey(asset_key_value))
        return {key: tuple(value) for key, value in grouped.items()}

    def update_draft(self, definition: MaterializationDefinition) -> None:
        values = domain_to_model_values(
            definition,
            MaterializationDefinitionModel,
            exclude=frozenset(
                {
                    "id",
                    "data_contract_id",
                    "code",
                    "version",
                    "status",
                    "inputs",
                    "created_by",
                    "created_at",
                    "activated_at",
                }
            ),
        )
        self._required_update(
            MaterializationDefinitionModel.id == definition.id,
            MaterializationDefinitionModel.status == DefinitionStatus.DRAFT.value,
            values=values,
            message="MaterializationDefinition draft 不存在或已冻结。",
        )
        self._session.execute(
            sa.delete(MaterializationInputModel).where(
                MaterializationInputModel.materialization_definition_id == definition.id
            )
        )
        self._session.add_all(self._model(definition).inputs)

    def transition_status(
        self,
        code: DefinitionCode,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool:
        DefinitionLifecycle(
            mode=DefinitionValidationMode.TEST,
            status=expected,
        ).transition(target)
        values: dict[str, object] = {"status": target.value}
        if target is DefinitionStatus.ACTIVE:
            values["activated_at"] = _utc_now()
        elif target is DefinitionStatus.DEPRECATED:
            values["deprecated_at"] = _utc_now()
        elif target is DefinitionStatus.RETIRED:
            values["retired_at"] = _utc_now()
        return self._cas_update(
            MaterializationDefinitionModel.code == code.value,
            MaterializationDefinitionModel.version == version,
            MaterializationDefinitionModel.status == expected.value,
            values=values,
        )


class SqlAlchemySourceSelectionPolicyRepository(
    _Repository[SourceSelectionPolicy, SourceSelectionPolicyModel]
):
    domain_type = SourceSelectionPolicy
    model_type = SourceSelectionPolicyModel

    def _domain(
        self,
        model: SourceSelectionPolicyModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> SourceSelectionPolicy:
        return domain_from_model(
            model,
            SourceSelectionPolicy,
            overrides={
                "entries": tuple(
                    domain_from_model(item, SourceSelectionPolicyEntry) for item in model.entries
                ),
                **dict(overrides or {}),
            },
        )

    def _model(self, policy: SourceSelectionPolicy) -> SourceSelectionPolicyModel:
        model = model_from_domain(
            policy,
            SourceSelectionPolicyModel,
            exclude=frozenset({"entries"}),
        )
        model.entries = [
            model_from_domain(
                entry,
                SourceSelectionPolicyEntryModel,
                overrides={
                    "source_selection_policy_id": policy.id,
                    "data_contract_id": policy.data_contract_id,
                },
            )
            for entry in policy.entries
        ]
        return model

    def add_revision(self, policy: SourceSelectionPolicy) -> None:
        self._session.add(self._model(policy))

    def _base(self, data_contract_id: str) -> sa.Select[tuple[SourceSelectionPolicyModel]]:
        return (
            sa.select(SourceSelectionPolicyModel)
            .options(selectinload(SourceSelectionPolicyModel.entries))
            .where(SourceSelectionPolicyModel.data_contract_id == data_contract_id)
        )

    def get_revision(
        self,
        data_contract_id: str,
        version: int,
    ) -> SourceSelectionPolicy | None:
        return self._one(
            self._base(data_contract_id).where(SourceSelectionPolicyModel.version == version)
        )

    def get(self, policy_id: str) -> SourceSelectionPolicy | None:
        return self._one(
            sa.select(SourceSelectionPolicyModel)
            .options(selectinload(SourceSelectionPolicyModel.entries))
            .where(SourceSelectionPolicyModel.id == policy_id)
        )

    def get_active(self, data_contract_id: str) -> SourceSelectionPolicy | None:
        return self._one(
            self._base(data_contract_id).where(
                SourceSelectionPolicyModel.status == DefinitionStatus.ACTIVE.value
            )
        )

    def list_revisions(
        self,
        data_contract_id: str,
    ) -> Sequence[SourceSelectionPolicy]:
        return self._many(self._base(data_contract_id).order_by(SourceSelectionPolicyModel.version))

    def update_draft(self, policy: SourceSelectionPolicy) -> None:
        values = domain_to_model_values(
            policy,
            SourceSelectionPolicyModel,
            exclude=frozenset(
                {
                    "id",
                    "data_asset_id",
                    "data_contract_id",
                    "version",
                    "status",
                    "entries",
                    "created_by",
                    "created_at",
                    "activated_at",
                }
            ),
        )
        self._required_update(
            SourceSelectionPolicyModel.id == policy.id,
            SourceSelectionPolicyModel.status == DefinitionStatus.DRAFT.value,
            values=values,
            message="SourceSelectionPolicy draft 不存在或已冻结。",
        )
        self._session.execute(
            sa.delete(SourceSelectionPolicyEntryModel).where(
                SourceSelectionPolicyEntryModel.source_selection_policy_id == policy.id
            )
        )
        self._session.add_all(self._model(policy).entries)

    def transition_status(
        self,
        data_contract_id: str,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool:
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=expected,
        ).transition(target)
        values: dict[str, object] = {"status": target.value}
        if target is DefinitionStatus.ACTIVE:
            values["activated_at"] = _utc_now()
        elif target is DefinitionStatus.DEPRECATED:
            values["deprecated_at"] = _utc_now()
        elif target is DefinitionStatus.RETIRED:
            values["retired_at"] = _utc_now()
        return self._cas_update(
            SourceSelectionPolicyModel.data_contract_id == data_contract_id,
            SourceSelectionPolicyModel.version == version,
            SourceSelectionPolicyModel.status == expected.value,
            values=values,
        )


class SqlAlchemyAssetCheckDefinitionRepository(
    _Repository[AssetCheckDefinition, AssetCheckDefinitionModel]
):
    domain_type = AssetCheckDefinition
    model_type = AssetCheckDefinitionModel

    def add_revision(self, definition: AssetCheckDefinition) -> None:
        self._add(definition)

    def _base(self, code: AssetCheckCode) -> sa.Select[tuple[AssetCheckDefinitionModel]]:
        return sa.select(AssetCheckDefinitionModel).where(
            AssetCheckDefinitionModel.code == code.value
        )

    def get_revision(
        self,
        code: AssetCheckCode,
        version: int,
    ) -> AssetCheckDefinition | None:
        return self._one(self._base(code).where(AssetCheckDefinitionModel.version == version))

    def get_active(self, code: AssetCheckCode) -> AssetCheckDefinition | None:
        return self._one(
            self._base(code).where(
                AssetCheckDefinitionModel.status == DefinitionStatus.ACTIVE.value
            )
        )

    def list_revisions(
        self,
        code: AssetCheckCode,
    ) -> Sequence[AssetCheckDefinition]:
        return self._many(self._base(code).order_by(AssetCheckDefinitionModel.version))

    def update_draft(self, definition: AssetCheckDefinition) -> None:
        values = domain_to_model_values(
            definition,
            AssetCheckDefinitionModel,
            exclude=frozenset(
                {
                    "id",
                    "code",
                    "version",
                    "status",
                    "created_by",
                    "created_at",
                    "activated_at",
                }
            ),
        )
        self._required_update(
            AssetCheckDefinitionModel.id == definition.id,
            AssetCheckDefinitionModel.status == DefinitionStatus.DRAFT.value,
            values=values,
            message="AssetCheckDefinition draft 不存在或已冻结。",
        )

    def transition_status(
        self,
        code: AssetCheckCode,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool:
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=expected,
        ).transition(target)
        values: dict[str, object] = {"status": target.value}
        if target is DefinitionStatus.ACTIVE:
            values["activated_at"] = _utc_now()
        elif target is DefinitionStatus.DEPRECATED:
            values["deprecated_at"] = _utc_now()
        elif target is DefinitionStatus.RETIRED:
            values["retired_at"] = _utc_now()
        return self._cas_update(
            AssetCheckDefinitionModel.code == code.value,
            AssetCheckDefinitionModel.version == version,
            AssetCheckDefinitionModel.status == expected.value,
            values=values,
        )


class SqlAlchemyQualityPolicyVersionRepository(
    _Repository[QualityPolicyVersion, QualityPolicyVersionModel]
):
    domain_type = QualityPolicyVersion
    model_type = QualityPolicyVersionModel

    def _domain(
        self,
        model: QualityPolicyVersionModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> QualityPolicyVersion:
        return domain_from_model(
            model,
            QualityPolicyVersion,
            overrides={
                "check_specs": tuple(
                    domain_from_model(item, QualityPolicyCheckSpec) for item in model.check_specs
                ),
                **dict(overrides or {}),
            },
        )

    def _model(self, policy: QualityPolicyVersion) -> QualityPolicyVersionModel:
        model = model_from_domain(
            policy,
            QualityPolicyVersionModel,
            exclude=frozenset({"check_specs"}),
        )
        model.check_specs = [
            model_from_domain(
                spec,
                QualityPolicyCheckSpecModel,
                overrides={
                    "quality_policy_version_id": policy.id,
                    "data_contract_id": policy.data_contract_id,
                },
            )
            for spec in policy.check_specs
        ]
        return model

    def add_revision(self, policy: QualityPolicyVersion) -> None:
        self._session.add(self._model(policy))

    def _base(self, data_contract_id: str) -> sa.Select[tuple[QualityPolicyVersionModel]]:
        return (
            sa.select(QualityPolicyVersionModel)
            .options(selectinload(QualityPolicyVersionModel.check_specs))
            .where(QualityPolicyVersionModel.data_contract_id == data_contract_id)
        )

    def get_revision(
        self,
        data_contract_id: str,
        version: int,
    ) -> QualityPolicyVersion | None:
        return self._one(
            self._base(data_contract_id).where(QualityPolicyVersionModel.version == version)
        )

    def get_active(self, data_contract_id: str) -> QualityPolicyVersion | None:
        return self._one(
            self._base(data_contract_id).where(
                QualityPolicyVersionModel.status == DefinitionStatus.ACTIVE.value
            )
        )

    def list_revisions(
        self,
        data_contract_id: str,
    ) -> Sequence[QualityPolicyVersion]:
        return self._many(self._base(data_contract_id).order_by(QualityPolicyVersionModel.version))

    def update_draft(self, policy: QualityPolicyVersion) -> None:
        values = domain_to_model_values(
            policy,
            QualityPolicyVersionModel,
            exclude=frozenset(
                {
                    "id",
                    "data_contract_id",
                    "version",
                    "status",
                    "check_specs",
                    "created_by",
                    "created_at",
                    "activated_at",
                }
            ),
        )
        self._required_update(
            QualityPolicyVersionModel.id == policy.id,
            QualityPolicyVersionModel.status == DefinitionStatus.DRAFT.value,
            values=values,
            message="QualityPolicyVersion draft 不存在或已冻结。",
        )
        self._session.execute(
            sa.delete(QualityPolicyCheckSpecModel).where(
                QualityPolicyCheckSpecModel.quality_policy_version_id == policy.id
            )
        )
        self._session.add_all(self._model(policy).check_specs)

    def transition_status(
        self,
        data_contract_id: str,
        version: int,
        *,
        expected: DefinitionStatus,
        target: DefinitionStatus,
    ) -> bool:
        DefinitionLifecycle(
            mode=DefinitionValidationMode.VALIDATE,
            status=expected,
        ).transition(target)
        values: dict[str, object] = {"status": target.value}
        if target is DefinitionStatus.ACTIVE:
            values["activated_at"] = _utc_now()
        elif target is DefinitionStatus.DEPRECATED:
            values["deprecated_at"] = _utc_now()
        elif target is DefinitionStatus.RETIRED:
            values["retired_at"] = _utc_now()
        return self._cas_update(
            QualityPolicyVersionModel.data_contract_id == data_contract_id,
            QualityPolicyVersionModel.version == version,
            QualityPolicyVersionModel.status == expected.value,
            values=values,
        )


class SqlAlchemyAssetCheckResultRepository(_Repository[AssetCheckResult, AssetCheckResultModel]):
    domain_type = AssetCheckResult
    model_type = AssetCheckResultModel

    def append(self, result: AssetCheckResult) -> None:
        self._add(result)

    def get(self, result_id: str) -> AssetCheckResult | None:
        return self._one(
            sa.select(AssetCheckResultModel).where(AssetCheckResultModel.id == result_id)
        )

    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> Sequence[AssetCheckResult]:
        return self._many(
            sa.select(AssetCheckResultModel)
            .where(AssetCheckResultModel.asset_materialization_id == asset_materialization_id)
            .order_by(AssetCheckResultModel.completed_at)
        )

    def list_for_run(self, run_id: str) -> Sequence[AssetCheckResult]:
        return self._many(
            sa.select(AssetCheckResultModel)
            .where(AssetCheckResultModel.run_id == run_id)
            .order_by(AssetCheckResultModel.completed_at)
        )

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
    ) -> Sequence[AssetCheckResult]:
        statement = sa.select(AssetCheckResultModel).where(
            AssetCheckResultModel.data_asset_id == data_asset_id
        )
        if status is not None:
            statement = statement.where(AssetCheckResultModel.status == status)
        if severity is not None:
            statement = statement.where(AssetCheckResultModel.severity == severity)
        if run_id is not None:
            statement = statement.where(AssetCheckResultModel.run_id == run_id)
        if before_completed_at is not None and before_id is not None:
            statement = statement.where(
                sa.tuple_(
                    AssetCheckResultModel.completed_at,
                    AssetCheckResultModel.id,
                )
                < (before_completed_at, before_id)
            )
        return self._many(
            statement.order_by(
                AssetCheckResultModel.completed_at.desc(),
                AssetCheckResultModel.id.desc(),
            ).limit(limit)
        )

    def count_filtered(
        self,
        *,
        data_asset_id: str,
        status: str | None,
        severity: str | None,
        run_id: str | None,
    ) -> int:
        statement = (
            sa.select(sa.func.count())
            .select_from(AssetCheckResultModel)
            .where(AssetCheckResultModel.data_asset_id == data_asset_id)
        )
        if status is not None:
            statement = statement.where(AssetCheckResultModel.status == status)
        if severity is not None:
            statement = statement.where(AssetCheckResultModel.severity == severity)
        if run_id is not None:
            statement = statement.where(AssetCheckResultModel.run_id == run_id)
        return int(self._session.scalar(statement) or 0)


class SqlAlchemyQualityIssueRepository(_Repository[QualityIssue, QualityIssueModel]):
    domain_type = QualityIssue
    model_type = QualityIssueModel

    def _domain(
        self,
        model: QualityIssueModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> QualityIssue:
        return domain_from_model(
            model,
            QualityIssue,
            overrides={
                "result_ids": tuple(link.asset_check_result_id for link in model.result_links),
                **dict(overrides or {}),
            },
        )

    def add(self, issue: QualityIssue) -> None:
        model = model_from_domain(
            issue,
            QualityIssueModel,
            exclude=frozenset({"result_ids"}),
        )
        model.result_links = [
            QualityIssueResultLinkModel(
                quality_issue_id=issue.id,
                asset_check_result_id=result_id,
                data_asset_id=issue.data_asset_id,
                data_contract_id=issue.data_contract_id,
                linked_at=issue.created_at,
                linked_by=issue.created_by,
            )
            for result_id in issue.result_ids
        ]
        self._session.add(model)

    def get(self, issue_id: str) -> QualityIssue | None:
        return self._one(
            sa.select(QualityIssueModel)
            .options(selectinload(QualityIssueModel.result_links))
            .where(QualityIssueModel.id == issue_id)
        )

    def list_by_status(
        self,
        status: QualityIssueStatus,
    ) -> Sequence[QualityIssue]:
        return self._many(
            sa.select(QualityIssueModel)
            .options(selectinload(QualityIssueModel.result_links))
            .where(QualityIssueModel.status == status.value)
            .order_by(QualityIssueModel.updated_at.desc())
        )

    def update(self, issue: QualityIssue, *, expected_lock_version: int) -> bool:
        values = domain_to_model_values(
            issue,
            QualityIssueModel,
            exclude=frozenset(
                {
                    "id",
                    "data_asset_id",
                    "data_contract_id",
                    "result_ids",
                    "title",
                    "description",
                    "created_by",
                    "created_at",
                }
            ),
        )
        return self._cas_update(
            QualityIssueModel.id == issue.id,
            QualityIssueModel.lock_version == expected_lock_version,
            values=values,
        )

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        owner: str | None,
        before_updated_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[QualityIssue]:
        statement = sa.select(QualityIssueModel).options(
            selectinload(QualityIssueModel.result_links)
        )
        if data_asset_id is not None:
            statement = statement.where(QualityIssueModel.data_asset_id == data_asset_id)
        if status is not None:
            statement = statement.where(QualityIssueModel.status == status)
        if owner is not None:
            statement = statement.where(QualityIssueModel.owner == owner)
        if before_updated_at is not None and before_id is not None:
            statement = statement.where(
                sa.tuple_(QualityIssueModel.updated_at, QualityIssueModel.id)
                < (before_updated_at, before_id)
            )
        return self._many(
            statement.order_by(
                QualityIssueModel.updated_at.desc(),
                QualityIssueModel.id.desc(),
            ).limit(limit)
        )

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        owner: str | None,
    ) -> int:
        statement = sa.select(sa.func.count()).select_from(QualityIssueModel)
        if data_asset_id is not None:
            statement = statement.where(QualityIssueModel.data_asset_id == data_asset_id)
        if status is not None:
            statement = statement.where(QualityIssueModel.status == status)
        if owner is not None:
            statement = statement.where(QualityIssueModel.owner == owner)
        return int(self._session.scalar(statement) or 0)


class SqlAlchemyAutomationPolicyRepository(_Repository[AutomationPolicy, AutomationPolicyModel]):
    domain_type = AutomationPolicy
    model_type = AutomationPolicyModel

    def _domain(
        self,
        model: AutomationPolicyModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> AutomationPolicy:
        return domain_from_model(
            model,
            AutomationPolicy,
            overrides={
                "trigger": {
                    "trigger_type": model.trigger_type,
                    "config": model.trigger_config,
                },
                **dict(overrides or {}),
            },
        )

    def _values(self, policy: AutomationPolicy) -> dict[str, object]:
        return domain_to_model_values(
            policy,
            AutomationPolicyModel,
            exclude=frozenset({"trigger"}),
            overrides={
                "trigger_type": policy.trigger.trigger_type.value,
                "trigger_config": encode_json_value(policy.trigger.config),
            },
        )

    def add_revision(self, policy: AutomationPolicy) -> None:
        self._session.add(AutomationPolicyModel(**self._values(policy)))

    def _base(self, policy_key: AutomationPolicyKey) -> sa.Select[tuple[AutomationPolicyModel]]:
        return sa.select(AutomationPolicyModel).where(
            AutomationPolicyModel.policy_key == policy_key.value
        )

    def get_revision(
        self,
        policy_key: AutomationPolicyKey,
        revision: int,
    ) -> AutomationPolicy | None:
        return self._one(self._base(policy_key).where(AutomationPolicyModel.revision == revision))

    def get_operational(
        self,
        policy_key: AutomationPolicyKey,
    ) -> AutomationPolicy | None:
        return self._one(
            self._base(policy_key).where(AutomationPolicyModel.status.in_(("enabled", "paused")))
        )

    def list_latest(self) -> Sequence[AutomationPolicy]:
        candidate = aliased(AutomationPolicyModel)
        latest_revision = (
            sa.select(sa.func.max(candidate.revision))
            .where(candidate.policy_key == AutomationPolicyModel.policy_key)
            .correlate(AutomationPolicyModel)
            .scalar_subquery()
        )
        return self._many(
            sa.select(AutomationPolicyModel)
            .where(AutomationPolicyModel.revision == latest_revision)
            .order_by(AutomationPolicyModel.policy_key)
        )

    def list_revisions(
        self,
        policy_key: AutomationPolicyKey,
    ) -> Sequence[AutomationPolicy]:
        return self._many(self._base(policy_key).order_by(AutomationPolicyModel.revision))

    def update_draft(
        self,
        policy: AutomationPolicy,
        *,
        expected_lock_version: int,
    ) -> bool:
        values = self._values(policy)
        for key in (
            "id",
            "policy_key",
            "revision",
            "status",
            "created_by",
            "created_at",
        ):
            values.pop(key, None)
        return self._cas_update(
            AutomationPolicyModel.id == policy.id,
            AutomationPolicyModel.status == "draft",
            AutomationPolicyModel.lock_version == expected_lock_version,
            values=values,
        )

    def update_runtime(
        self,
        policy: AutomationPolicy,
        *,
        expected_lock_version: int,
    ) -> bool:
        return self._cas_update(
            AutomationPolicyModel.id == policy.id,
            AutomationPolicyModel.lock_version == expected_lock_version,
            values={
                "status": policy.status.value,
                "next_fire_at": policy.next_fire_at,
                "last_fire_at": policy.last_fire_at,
                "updated_at": policy.updated_at,
                "lock_version": policy.lock_version,
            },
        )

    def list_due(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> Sequence[AutomationPolicy]:
        return self._many(
            sa.select(AutomationPolicyModel)
            .where(
                AutomationPolicyModel.status == "enabled",
                AutomationPolicyModel.next_fire_at.is_not(None),
                AutomationPolicyModel.next_fire_at <= due_at,
            )
            .order_by(
                AutomationPolicyModel.next_fire_at,
                AutomationPolicyModel.priority.desc(),
                AutomationPolicyModel.policy_key,
            )
            .limit(limit)
        )

    def list_enabled_by_trigger(
        self,
        trigger_type: AutomationTriggerType,
        *,
        limit: int,
    ) -> Sequence[AutomationPolicy]:
        return self._many(
            sa.select(AutomationPolicyModel)
            .where(
                AutomationPolicyModel.status == "enabled",
                AutomationPolicyModel.trigger_type == trigger_type.value,
            )
            .order_by(
                AutomationPolicyModel.priority.desc(),
                AutomationPolicyModel.policy_key,
            )
            .limit(limit)
        )


class SqlAlchemyAutomationFiringRepository(_Repository[AutomationFiring, AutomationFiringModel]):
    domain_type = AutomationFiring
    model_type = AutomationFiringModel

    def append(self, firing: AutomationFiring) -> None:
        self._add(firing)

    def get_by_key(
        self,
        automation_policy_id: str,
        automation_policy_revision: int,
        firing_key: str,
    ) -> AutomationFiring | None:
        return self._one(
            sa.select(AutomationFiringModel).where(
                AutomationFiringModel.automation_policy_id == automation_policy_id,
                AutomationFiringModel.automation_policy_revision == automation_policy_revision,
                AutomationFiringModel.firing_key == firing_key,
            )
        )

    def list_for_policy(
        self,
        automation_policy_id: str,
        automation_policy_revision: int,
        *,
        limit: int,
    ) -> Sequence[AutomationFiring]:
        return self._many(
            sa.select(AutomationFiringModel)
            .where(
                AutomationFiringModel.automation_policy_id == automation_policy_id,
                AutomationFiringModel.automation_policy_revision == automation_policy_revision,
            )
            .order_by(AutomationFiringModel.evaluated_at.desc())
            .limit(limit)
        )


class SqlAlchemyDataRunRepository(_Repository[DataRun, DataRunModel]):
    domain_type = DataRun
    model_type = DataRunModel

    def _domain(
        self,
        model: DataRunModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> DataRun:
        return domain_from_model(
            model,
            DataRun,
            overrides={
                "frozen_source_bindings": tuple(
                    domain_from_model(binding, FrozenSourceBinding)
                    for binding in model.source_bindings
                ),
                **dict(overrides or {}),
            },
        )

    def _base(self) -> sa.Select[tuple[DataRunModel]]:
        return sa.select(DataRunModel).options(selectinload(DataRunModel.source_bindings))

    def add(self, run: DataRun) -> None:
        model = model_from_domain(
            run,
            DataRunModel,
            exclude=frozenset({"frozen_source_bindings"}),
        )
        model.source_bindings = [
            DataRunSourceBindingModel(
                run_id=run.id,
                data_contract_id=run.data_contract_id,
                source_selection_policy_id=run.source_selection_policy_id,
                policy_entry_priority=binding.policy_entry_priority,
                materialization_definition_id=binding.materialization_definition_id,
                source_id=binding.source_id,
                source_lock_version=binding.source_lock_version,
                source_stream_id=binding.source_stream_id,
                source_stream_lock_version=binding.source_stream_lock_version,
            )
            for binding in run.frozen_source_bindings
        ]
        self._session.add(model)

    def get(self, run_id: str) -> DataRun | None:
        return self._one(self._base().where(DataRunModel.id == run_id))

    def get_by_idempotency(
        self,
        namespace: str,
        idempotency_key: str,
    ) -> DataRun | None:
        return self._one(
            self._base().where(
                DataRunModel.idempotency_namespace == namespace,
                DataRunModel.idempotency_key == idempotency_key,
            )
        )

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[DataRun]:
        return self._many(
            self._base()
            .where(DataRunModel.data_asset_id == data_asset_id)
            .order_by(DataRunModel.created_at.desc())
            .limit(limit)
        )

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        trigger_origin: str | None,
        before_created_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[DataRun]:
        statement = self._base()
        if data_asset_id is not None:
            statement = statement.where(DataRunModel.data_asset_id == data_asset_id)
        if status is not None:
            statement = statement.where(DataRunModel.status == status)
        if trigger_origin is not None:
            statement = statement.where(DataRunModel.trigger_origin == trigger_origin)
        if before_created_at is not None and before_id is not None:
            statement = statement.where(
                sa.or_(
                    DataRunModel.created_at < before_created_at,
                    sa.and_(
                        DataRunModel.created_at == before_created_at,
                        DataRunModel.id < before_id,
                    ),
                )
            )
        return self._many(
            statement.order_by(DataRunModel.created_at.desc(), DataRunModel.id.desc()).limit(limit)
        )

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        status: str | None,
        trigger_origin: str | None,
    ) -> int:
        statement = sa.select(sa.func.count()).select_from(DataRunModel)
        if data_asset_id is not None:
            statement = statement.where(DataRunModel.data_asset_id == data_asset_id)
        if status is not None:
            statement = statement.where(DataRunModel.status == status)
        if trigger_origin is not None:
            statement = statement.where(DataRunModel.trigger_origin == trigger_origin)
        return int(self._session.scalar(statement) or 0)

    def list_active_for_automation(
        self,
        automation_policy_id: str,
        automation_policy_revision: int,
    ) -> Sequence[DataRun]:
        return self._many(
            self._base()
            .where(
                DataRunModel.automation_policy_id == automation_policy_id,
                DataRunModel.automation_policy_revision == automation_policy_revision,
                DataRunModel.status.in_(
                    (
                        "queued",
                        "planning",
                        "waiting_quota",
                        "running",
                        "validating",
                        "publishing",
                    )
                ),
            )
            .order_by(DataRunModel.created_at)
        )

    def update_state(self, run: DataRun, *, expected_lock_version: int) -> bool:
        mutable = {
            "status",
            "degraded",
            "degradation_reasons",
            "summary",
            "error_code",
            "error_message",
            "started_at",
            "finished_at",
            "lock_version",
        }
        values = domain_to_model_values(run, DataRunModel)
        return self._cas_update(
            DataRunModel.id == run.id,
            DataRunModel.lock_version == expected_lock_version,
            values={key: value for key, value in values.items() if key in mutable},
        )


class SqlAlchemyDataOutboxEventRepository(_Repository[DataOutboxEvent, DataOutboxEventModel]):
    domain_type = DataOutboxEvent
    model_type = DataOutboxEventModel

    def append(self, event: DataOutboxEvent) -> None:
        self._add(event)

    def get(self, event_id: str) -> DataOutboxEvent | None:
        return self._one(sa.select(DataOutboxEventModel).where(DataOutboxEventModel.id == event_id))

    def get_for_aggregate(
        self,
        aggregate_id: str,
        event_type: str,
        event_version: int,
    ) -> DataOutboxEvent | None:
        return self._one(
            sa.select(DataOutboxEventModel).where(
                DataOutboxEventModel.aggregate_id == aggregate_id,
                DataOutboxEventModel.event_type == event_type,
                DataOutboxEventModel.event_version == event_version,
            )
        )

    def list_available(
        self,
        *,
        available_at: datetime,
        limit: int,
    ) -> Sequence[DataOutboxEvent]:
        return self._many(
            sa.select(DataOutboxEventModel)
            .where(
                DataOutboxEventModel.status == OutboxEventStatus.PENDING.value,
                DataOutboxEventModel.available_at <= available_at,
            )
            .order_by(DataOutboxEventModel.available_at, DataOutboxEventModel.created_at)
            .limit(limit)
        )

    def list_expired_claims(
        self,
        *,
        expired_at: datetime,
        limit: int,
    ) -> Sequence[DataOutboxEvent]:
        return self._many(
            sa.select(DataOutboxEventModel)
            .where(
                DataOutboxEventModel.status == OutboxEventStatus.PUBLISHING.value,
                DataOutboxEventModel.claim_expires_at.is_not(None),
                DataOutboxEventModel.claim_expires_at <= expired_at,
            )
            .order_by(
                DataOutboxEventModel.claim_expires_at,
                DataOutboxEventModel.created_at,
            )
            .limit(limit)
        )

    def update_delivery(
        self,
        event: DataOutboxEvent,
        *,
        expected_lock_version: int,
    ) -> bool:
        mutable = {
            "status",
            "available_at",
            "claimed_by",
            "claim_expires_at",
            "published_at",
            "attempt_count",
            "last_error_code",
            "lock_version",
        }
        values = domain_to_model_values(event, DataOutboxEventModel)
        return self._cas_update(
            DataOutboxEventModel.id == event.id,
            DataOutboxEventModel.lock_version == expected_lock_version,
            values={key: value for key, value in values.items() if key in mutable},
        )


def _checkpoint_values(
    checkpoint: CommittedCheckpoint | None,
) -> dict[str, object]:
    if checkpoint is None:
        return {
            "checkpoint": {},
            "checkpoint_version": 0,
            "checkpoint_hash": None,
            "checkpoint_committed_at": None,
        }
    return {
        "checkpoint": encode_json_value(checkpoint),
        "checkpoint_version": checkpoint.version,
        "checkpoint_hash": str(checkpoint.checkpoint_hash),
        "checkpoint_committed_at": checkpoint.committed_at,
    }


class SqlAlchemyRunPartitionRepository(_Repository[RunPartition, RunPartitionModel]):
    domain_type = RunPartition
    model_type = RunPartitionModel

    def _domain(
        self,
        model: RunPartitionModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> RunPartition:
        return domain_from_model(
            model,
            RunPartition,
            overrides={
                "checkpoint": None if model.checkpoint_version == 0 else model.checkpoint,
                **dict(overrides or {}),
            },
        )

    def _model(self, partition: RunPartition) -> RunPartitionModel:
        return model_from_domain(
            partition,
            RunPartitionModel,
            overrides=_checkpoint_values(partition.checkpoint),
        )

    def add_many(self, partitions: Sequence[RunPartition]) -> None:
        self._session.add_all(self._model(partition) for partition in partitions)

    def get(self, partition_id: str) -> RunPartition | None:
        return self._one(sa.select(RunPartitionModel).where(RunPartitionModel.id == partition_id))

    def list_for_run(self, run_id: str) -> Sequence[RunPartition]:
        return self._many(
            sa.select(RunPartitionModel)
            .where(RunPartitionModel.run_id == run_id)
            .order_by(RunPartitionModel.logical_partition_key)
        )

    def update(
        self,
        partition: RunPartition,
        *,
        expected_lock_version: int,
    ) -> bool:
        immutable = {
            "id",
            "run_id",
            "data_contract_id",
            "source_selection_policy_id",
            "logical_partition_key",
            "partition_key",
            "partition_key_hash",
            "scope",
            "scope_hash",
            "created_at",
        }
        values = domain_to_model_values(
            partition,
            RunPartitionModel,
            exclude=frozenset(immutable),
            overrides=_checkpoint_values(partition.checkpoint),
        )
        return self._cas_update(
            RunPartitionModel.id == partition.id,
            RunPartitionModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemyDataWatermarkRepository(_Repository[DataWatermark, DataWatermarkModel]):
    domain_type = DataWatermark
    model_type = DataWatermarkModel

    def add(self, watermark: DataWatermark) -> None:
        self._add(watermark)

    def get(
        self,
        data_asset_id: str,
        data_contract_id: str,
        materialization_definition_id: str,
        logical_scope_hash: ContentHash,
        partition_key_hash: ContentHash,
        release_channel: ReleaseChannel,
    ) -> DataWatermark | None:
        return self._one(
            sa.select(DataWatermarkModel).where(
                DataWatermarkModel.data_asset_id == data_asset_id,
                DataWatermarkModel.data_contract_id == data_contract_id,
                DataWatermarkModel.materialization_definition_id == materialization_definition_id,
                DataWatermarkModel.logical_scope_hash == logical_scope_hash.value,
                DataWatermarkModel.partition_key_hash == partition_key_hash.value,
                DataWatermarkModel.release_channel == release_channel.value,
            )
        )

    def list_for_asset(
        self,
        data_asset_id: str,
        release_channel: ReleaseChannel,
    ) -> Sequence[DataWatermark]:
        return self._many(
            sa.select(DataWatermarkModel)
            .where(
                DataWatermarkModel.data_asset_id == data_asset_id,
                DataWatermarkModel.release_channel == release_channel.value,
            )
            .order_by(
                DataWatermarkModel.materialization_definition_id,
                DataWatermarkModel.logical_scope_hash,
                DataWatermarkModel.partition_key_hash,
            )
        )

    def update(
        self,
        watermark: DataWatermark,
        *,
        expected_lock_version: int,
    ) -> bool:
        values = domain_to_model_values(
            watermark,
            DataWatermarkModel,
            exclude=frozenset(
                {
                    "id",
                    "data_asset_id",
                    "data_contract_id",
                    "materialization_definition_id",
                    "logical_scope",
                    "logical_scope_hash",
                    "partition_key",
                    "partition_key_hash",
                    "release_channel",
                }
            ),
        )
        return self._cas_update(
            DataWatermarkModel.id == watermark.id,
            DataWatermarkModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemySourceQuotaAccountRepository(
    _Repository[SourceQuotaAccount, SourceQuotaAccountModel]
):
    domain_type = SourceQuotaAccount
    model_type = SourceQuotaAccountModel

    def add(self, account: SourceQuotaAccount) -> None:
        self._add(account)

    def get(self, account_id: str) -> SourceQuotaAccount | None:
        return self._one(
            sa.select(SourceQuotaAccountModel).where(SourceQuotaAccountModel.id == account_id)
        )

    def get_for_stream(
        self,
        source_id: str,
        source_stream_id: str,
    ) -> SourceQuotaAccount | None:
        return self._one(
            sa.select(SourceQuotaAccountModel).where(
                SourceQuotaAccountModel.source_id == source_id,
                SourceQuotaAccountModel.source_stream_id == source_stream_id,
            )
        )

    def update(
        self,
        account: SourceQuotaAccount,
        *,
        expected_lock_version: int,
    ) -> bool:
        values = domain_to_model_values(
            account,
            SourceQuotaAccountModel,
            exclude=frozenset({"id", "source_id", "source_stream_id"}),
        )
        return self._cas_update(
            SourceQuotaAccountModel.id == account.id,
            SourceQuotaAccountModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemySourceQuotaLedgerRepository(
    _Repository[SourceQuotaLedgerEntry, SourceQuotaLedgerEntryModel]
):
    domain_type = SourceQuotaLedgerEntry
    model_type = SourceQuotaLedgerEntryModel

    def _domain(
        self,
        model: SourceQuotaLedgerEntryModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> SourceQuotaLedgerEntry:
        return domain_from_model(
            model,
            SourceQuotaLedgerEntry,
            overrides={
                "estimate": QuotaEstimate(
                    request_count=model.request_count,
                    row_count=model.row_count,
                    byte_count=model.byte_count,
                    concurrency_units=model.concurrency_units,
                ),
                **dict(overrides or {}),
            },
        )

    def append(self, entry: SourceQuotaLedgerEntry) -> None:
        self._add(
            entry,
            exclude=frozenset({"estimate"}),
            overrides={
                "request_count": entry.estimate.request_count,
                "row_count": entry.estimate.row_count,
                "byte_count": entry.estimate.byte_count,
                "concurrency_units": entry.estimate.concurrency_units,
            },
        )

    def get_by_idempotency_key(
        self,
        idempotency_key: str,
    ) -> SourceQuotaLedgerEntry | None:
        return self._one(
            sa.select(SourceQuotaLedgerEntryModel).where(
                SourceQuotaLedgerEntryModel.idempotency_key == idempotency_key
            )
        )

    def list_for_run(self, run_id: str) -> Sequence[SourceQuotaLedgerEntry]:
        return self._many(
            sa.select(SourceQuotaLedgerEntryModel)
            .where(SourceQuotaLedgerEntryModel.run_id == run_id)
            .order_by(
                SourceQuotaLedgerEntryModel.occurred_at,
                SourceQuotaLedgerEntryModel.id,
            )
        )


class SqlAlchemyDataTaskRunRepository(_Repository[DataTaskRun, DataTaskRunModel]):
    domain_type = DataTaskRun
    model_type = DataTaskRunModel

    def _domain(
        self,
        model: DataTaskRunModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> DataTaskRun:
        return domain_from_model(
            model,
            DataTaskRun,
            overrides={
                "checkpoint": None if model.checkpoint_version == 0 else model.checkpoint,
                **dict(overrides or {}),
            },
        )

    def _model(self, task: DataTaskRun) -> DataTaskRunModel:
        return model_from_domain(
            task,
            DataTaskRunModel,
            overrides=_checkpoint_values(task.checkpoint),
        )

    def add_many(self, tasks: Sequence[DataTaskRun]) -> None:
        self._session.add_all(self._model(task) for task in tasks)

    def get(self, task_run_id: str) -> DataTaskRun | None:
        return self._one(sa.select(DataTaskRunModel).where(DataTaskRunModel.id == task_run_id))

    def list_for_run(self, run_id: str) -> Sequence[DataTaskRun]:
        return self._many(
            sa.select(DataTaskRunModel)
            .where(DataTaskRunModel.run_id == run_id)
            .order_by(DataTaskRunModel.sequence)
        )

    def list_ready(self, *, limit: int) -> Sequence[DataTaskRun]:
        return self._many(
            sa.select(DataTaskRunModel)
            .where(DataTaskRunModel.status == "ready")
            .order_by(
                DataTaskRunModel.created_at,
                DataTaskRunModel.run_id,
                DataTaskRunModel.sequence,
            )
            .limit(limit)
        )

    def list_retry_due(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> Sequence[DataTaskRun]:
        return self._many(
            sa.select(DataTaskRunModel)
            .where(
                DataTaskRunModel.status == "waiting_retry",
                DataTaskRunModel.next_retry_at.is_not(None),
                DataTaskRunModel.next_retry_at <= due_at,
            )
            .order_by(
                DataTaskRunModel.next_retry_at,
                DataTaskRunModel.created_at,
            )
            .limit(limit)
        )

    def update_state(
        self,
        task: DataTaskRun,
        *,
        expected_lock_version: int,
    ) -> bool:
        immutable = {
            "id",
            "run_id",
            "run_partition_id",
            "task_key",
            "task_kind",
            "sequence",
            "idempotency_key",
            "dependency_keys",
            "input_refs",
            "created_at",
        }
        values = domain_to_model_values(
            task,
            DataTaskRunModel,
            exclude=frozenset(immutable),
            overrides=_checkpoint_values(task.checkpoint),
        )
        return self._cas_update(
            DataTaskRunModel.id == task.id,
            DataTaskRunModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemyDataExecutionAttemptRepository(
    _Repository[DataExecutionAttempt, DataExecutionAttemptModel]
):
    domain_type = DataExecutionAttempt
    model_type = DataExecutionAttemptModel

    def append(self, attempt: DataExecutionAttempt) -> None:
        self._add(attempt)

    def get(self, attempt_id: str) -> DataExecutionAttempt | None:
        return self._one(
            sa.select(DataExecutionAttemptModel).where(DataExecutionAttemptModel.id == attempt_id)
        )

    def list_for_task(self, task_run_id: str) -> Sequence[DataExecutionAttempt]:
        return self._many(
            sa.select(DataExecutionAttemptModel)
            .where(DataExecutionAttemptModel.task_run_id == task_run_id)
            .order_by(DataExecutionAttemptModel.attempt_number)
        )

    def list_for_run(self, run_id: str) -> Sequence[DataExecutionAttempt]:
        return self._many(
            sa.select(DataExecutionAttemptModel)
            .join(
                DataTaskRunModel,
                DataTaskRunModel.id == DataExecutionAttemptModel.task_run_id,
            )
            .where(DataTaskRunModel.run_id == run_id)
            .order_by(
                DataTaskRunModel.sequence,
                DataExecutionAttemptModel.attempt_number,
            )
        )

    def get_active_for_task(
        self,
        task_run_id: str,
    ) -> DataExecutionAttempt | None:
        return self._one(
            sa.select(DataExecutionAttemptModel).where(
                DataExecutionAttemptModel.task_run_id == task_run_id,
                DataExecutionAttemptModel.status.in_(("claimed", "running")),
            )
        )

    def list_expired_active(
        self,
        *,
        expired_at: datetime,
        limit: int,
    ) -> Sequence[DataExecutionAttempt]:
        return self._many(
            sa.select(DataExecutionAttemptModel)
            .where(
                DataExecutionAttemptModel.status.in_(("claimed", "running")),
                DataExecutionAttemptModel.lease_expires_at <= expired_at,
            )
            .order_by(
                DataExecutionAttemptModel.lease_expires_at,
                DataExecutionAttemptModel.id,
            )
            .limit(limit)
        )

    def update_active(
        self,
        attempt: DataExecutionAttempt,
        *,
        expected_lock_version: int,
    ) -> bool:
        immutable = {
            "id",
            "task_run_id",
            "attempt_number",
            "queue_name",
            "worker_id",
            "lease_token_hash",
            "lease_acquired_at",
            "created_at",
        }
        values = domain_to_model_values(
            attempt,
            DataExecutionAttemptModel,
            exclude=frozenset(immutable),
        )
        return self._cas_update(
            DataExecutionAttemptModel.id == attempt.id,
            DataExecutionAttemptModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemyRawObjectRepository(_Repository[RawObject, RawObjectModel]):
    domain_type = RawObject
    model_type = RawObjectModel

    def add(self, raw_object: RawObject) -> None:
        self._add(raw_object)

    def get(self, raw_object_id: str) -> RawObject | None:
        return self._one(sa.select(RawObjectModel).where(RawObjectModel.id == raw_object_id))

    def get_by_content_identity(
        self,
        sha256: str,
        media_type: str,
        content_encoding: str,
        retention_class: str,
    ) -> RawObject | None:
        return self._one(
            sa.select(RawObjectModel).where(
                RawObjectModel.sha256 == sha256,
                RawObjectModel.media_type == media_type,
                RawObjectModel.content_encoding == content_encoding,
                RawObjectModel.retention_class == retention_class,
            )
        )


class SqlAlchemyRawObjectWriteIntentRepository(
    _Repository[RawObjectWriteIntent, RawObjectWriteIntentModel]
):
    domain_type = RawObjectWriteIntent
    model_type = RawObjectWriteIntentModel

    def add(self, intent: RawObjectWriteIntent) -> None:
        self._add(intent)

    def get(self, intent_id: str) -> RawObjectWriteIntent | None:
        return self._one(
            sa.select(RawObjectWriteIntentModel).where(RawObjectWriteIntentModel.id == intent_id)
        )

    def get_by_idempotency_key(self, idempotency_key: str) -> RawObjectWriteIntent | None:
        return self._one(
            sa.select(RawObjectWriteIntentModel).where(
                RawObjectWriteIntentModel.idempotency_key == idempotency_key
            )
        )

    def list_reclaimable(
        self,
        *,
        due_at: datetime,
        limit: int,
    ) -> Sequence[RawObjectWriteIntent]:
        return self._many(
            sa.select(RawObjectWriteIntentModel)
            .where(
                RawObjectWriteIntentModel.status.in_(
                    (
                        RawObjectWriteStatus.STAGED.value,
                        RawObjectWriteStatus.OBJECT_COMMITTED.value,
                        RawObjectWriteStatus.RECLAIMING.value,
                    )
                ),
                RawObjectWriteIntentModel.reclaim_after <= due_at,
            )
            .order_by(
                RawObjectWriteIntentModel.reclaim_after,
                RawObjectWriteIntentModel.id,
            )
            .limit(limit)
        )

    def update_state(
        self,
        intent: RawObjectWriteIntent,
        *,
        expected_status: RawObjectWriteStatus,
        expected_lock_version: int,
    ) -> bool:
        values = domain_to_model_values(
            intent,
            RawObjectWriteIntentModel,
            exclude=frozenset(
                {
                    "id",
                    "idempotency_key",
                    "run_id",
                    "task_run_id",
                    "run_partition_id",
                    "extraction_event_id",
                    "staging_key",
                    "object_key",
                    "object_uri",
                    "sha256",
                    "media_type",
                    "content_encoding",
                    "byte_size",
                    "retention_class",
                    "reclaim_after",
                    "created_at",
                }
            ),
        )
        return self._cas_update(
            RawObjectWriteIntentModel.id == intent.id,
            RawObjectWriteIntentModel.status == expected_status.value,
            RawObjectWriteIntentModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemyExtractionEventRepository(_Repository[ExtractionEvent, ExtractionEventModel]):
    domain_type = ExtractionEvent
    model_type = ExtractionEventModel

    def append(self, event: ExtractionEvent) -> None:
        self._add(event)

    def get(self, event_id: str) -> ExtractionEvent | None:
        return self._one(sa.select(ExtractionEventModel).where(ExtractionEventModel.id == event_id))

    def list_for_task(self, task_run_id: str) -> Sequence[ExtractionEvent]:
        return self._many(
            sa.select(ExtractionEventModel)
            .where(ExtractionEventModel.task_run_id == task_run_id)
            .order_by(ExtractionEventModel.event_sequence)
        )

    def list_for_raw_object(self, raw_object_id: str) -> Sequence[ExtractionEvent]:
        return self._many(
            sa.select(ExtractionEventModel)
            .where(ExtractionEventModel.raw_object_id == raw_object_id)
            .order_by(ExtractionEventModel.created_at)
        )


class SqlAlchemyAssetMaterializationRepository(
    _Repository[AssetMaterialization, AssetMaterializationModel]
):
    domain_type = AssetMaterialization
    model_type = AssetMaterializationModel

    def add(self, materialization: AssetMaterialization) -> None:
        self._add(materialization)

    def get(self, materialization_id: str) -> AssetMaterialization | None:
        return self._one(
            sa.select(AssetMaterializationModel).where(
                AssetMaterializationModel.id == materialization_id
            )
        )

    def list_for_run(self, run_id: str) -> Sequence[AssetMaterialization]:
        return self._many(
            sa.select(AssetMaterializationModel)
            .where(AssetMaterializationModel.run_id == run_id)
            .order_by(AssetMaterializationModel.created_at)
        )

    def list_for_asset(self, data_asset_id: str) -> Sequence[AssetMaterialization]:
        return self._many(
            sa.select(AssetMaterializationModel)
            .where(AssetMaterializationModel.data_asset_id == data_asset_id)
            .order_by(
                AssetMaterializationModel.created_at.desc(),
                AssetMaterializationModel.id.desc(),
            )
        )

    def update_state(
        self,
        materialization: AssetMaterialization,
        *,
        expected_lock_version: int,
    ) -> bool:
        immutable = {
            "id",
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
            "materialization_definition_id",
            "created_at",
        }
        values = domain_to_model_values(
            materialization,
            AssetMaterializationModel,
            exclude=frozenset(immutable),
        )
        return self._cas_update(
            AssetMaterializationModel.id == materialization.id,
            AssetMaterializationModel.lock_version == expected_lock_version,
            values=values,
        )


def _time_range_values(
    effective: TimeRange,
    known: TimeRange,
    ingested: TimeRange,
) -> dict[str, object]:
    return {
        "effective_start": effective.start,
        "effective_end": effective.end,
        "known_start": known.start,
        "known_end": known.end,
        "ingested_start": ingested.start,
        "ingested_end": ingested.end,
    }


type _TimeRangeModel = CanonicalPartitionModel | DatasetSnapshotModel


def _time_range_overrides(model: _TimeRangeModel) -> dict[str, object]:
    return {
        "effective_time_range": TimeRange(
            model.effective_start,
            model.effective_end,
        ),
        "known_time_range": TimeRange(
            model.known_start,
            model.known_end,
        ),
        "ingested_time_range": TimeRange(
            model.ingested_start,
            model.ingested_end,
        ),
    }


class SqlAlchemyCanonicalPartitionRepository(
    _Repository[CanonicalPartition, CanonicalPartitionModel]
):
    domain_type = CanonicalPartition
    model_type = CanonicalPartitionModel

    def _domain(
        self,
        model: CanonicalPartitionModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> CanonicalPartition:
        return domain_from_model(
            model,
            CanonicalPartition,
            overrides={
                **_time_range_overrides(model),
                **dict(overrides or {}),
            },
        )

    def append(self, partition: CanonicalPartition) -> None:
        quality_policy_version_id = self._session.scalar(
            sa.select(AssetMaterializationModel.quality_policy_version_id).where(
                AssetMaterializationModel.id == partition.asset_materialization_id
            )
        )
        if quality_policy_version_id is None:
            raise DataConcurrencyError("CanonicalPartition 引用的 AssetMaterialization 不存在。")
        self._add(
            partition,
            exclude=frozenset(
                {
                    "effective_time_range",
                    "known_time_range",
                    "ingested_time_range",
                }
            ),
            overrides={
                "quality_policy_version_id": quality_policy_version_id,
                **_time_range_values(
                    partition.effective_time_range,
                    partition.known_time_range,
                    partition.ingested_time_range,
                ),
            },
        )

    def get(self, partition_id: str) -> CanonicalPartition | None:
        return self._one(
            sa.select(CanonicalPartitionModel).where(CanonicalPartitionModel.id == partition_id)
        )

    def list_for_materialization(
        self,
        asset_materialization_id: str,
    ) -> Sequence[CanonicalPartition]:
        return self._many(
            sa.select(CanonicalPartitionModel)
            .where(CanonicalPartitionModel.asset_materialization_id == asset_materialization_id)
            .order_by(CanonicalPartitionModel.created_at)
        )


class SqlAlchemySourceReplicaCoverageRepository(
    _Repository[SourceReplicaCoverageEvidence, SourceReplicaCoverageEvidenceModel]
):
    domain_type = SourceReplicaCoverageEvidence
    model_type = SourceReplicaCoverageEvidenceModel

    def append(self, evidence: SourceReplicaCoverageEvidence) -> None:
        self._add(
            evidence,
            overrides={"scope_hash": evidence.scope_hash.value},
        )

    def get(self, evidence_id: str) -> SourceReplicaCoverageEvidence | None:
        return self._one(
            sa.select(SourceReplicaCoverageEvidenceModel).where(
                SourceReplicaCoverageEvidenceModel.id == evidence_id
            )
        )

    def find_reusable(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        source_stream_id: str,
        scope: DataScope,
        materialization_fingerprint: ContentHash,
        at: datetime,
    ) -> SourceReplicaCoverageEvidence | None:
        return self._one(
            sa.select(SourceReplicaCoverageEvidenceModel)
            .where(
                SourceReplicaCoverageEvidenceModel.data_asset_id == data_asset_id,
                SourceReplicaCoverageEvidenceModel.data_contract_id == data_contract_id,
                SourceReplicaCoverageEvidenceModel.source_stream_id == source_stream_id,
                SourceReplicaCoverageEvidenceModel.scope_hash == stable_hash(scope).value,
                SourceReplicaCoverageEvidenceModel.materialization_fingerprint
                == materialization_fingerprint.value,
                SourceReplicaCoverageEvidenceModel.fresh_until > at,
            )
            .order_by(SourceReplicaCoverageEvidenceModel.recorded_at.desc())
            .limit(1)
        )

    def list_reusable_partitions(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        source_stream_id: str,
        expectations: Sequence[SourceReplicaCoverageExpectation],
        at: datetime,
        limit: int = 1000,
    ) -> Sequence[SourceReplicaCoverageEvidence]:
        if isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        identities = tuple(
            (item.scope_hash.value, item.materialization_fingerprint.value) for item in expectations
        )
        if not identities:
            return ()
        return self._many(
            sa.select(SourceReplicaCoverageEvidenceModel)
            .where(
                SourceReplicaCoverageEvidenceModel.data_asset_id == data_asset_id,
                SourceReplicaCoverageEvidenceModel.data_contract_id == data_contract_id,
                SourceReplicaCoverageEvidenceModel.source_stream_id == source_stream_id,
                sa.tuple_(
                    SourceReplicaCoverageEvidenceModel.scope_hash,
                    SourceReplicaCoverageEvidenceModel.materialization_fingerprint,
                ).in_(identities),
                SourceReplicaCoverageEvidenceModel.fresh_until > at,
            )
            .order_by(
                SourceReplicaCoverageEvidenceModel.scope_hash,
                SourceReplicaCoverageEvidenceModel.recorded_at.desc(),
            )
            .limit(limit)
        )

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[SourceReplicaCoverageEvidence]:
        if isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        return self._many(
            sa.select(SourceReplicaCoverageEvidenceModel)
            .where(SourceReplicaCoverageEvidenceModel.data_asset_id == data_asset_id)
            .order_by(SourceReplicaCoverageEvidenceModel.recorded_at.desc())
            .limit(limit)
        )


class SqlAlchemyStandardDataCoverageRepository(
    _Repository[StandardDataCoverageEvidence, StandardDataCoverageEvidenceModel]
):
    domain_type = StandardDataCoverageEvidence
    model_type = StandardDataCoverageEvidenceModel

    def append(self, evidence: StandardDataCoverageEvidence) -> None:
        self._add(
            evidence,
            overrides={
                "scope_hash": evidence.scope_hash.value,
                "scope_identity_hash": evidence.scope_identity_hash.value,
                "range_start": evidence.scope.time_range.start,
                "range_end": evidence.scope.time_range.end,
            },
        )

    def get(self, evidence_id: str) -> StandardDataCoverageEvidence | None:
        return self._one(
            sa.select(StandardDataCoverageEvidenceModel).where(
                StandardDataCoverageEvidenceModel.id == evidence_id
            )
        )

    def find_reusable(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        scope: DataScope,
        input_snapshot_hash: ContentHash,
        materialization_fingerprint: ContentHash,
        at: datetime,
    ) -> StandardDataCoverageEvidence | None:
        return self._one(
            sa.select(StandardDataCoverageEvidenceModel)
            .where(
                StandardDataCoverageEvidenceModel.data_asset_id == data_asset_id,
                StandardDataCoverageEvidenceModel.data_contract_id == data_contract_id,
                StandardDataCoverageEvidenceModel.scope_hash == stable_hash(scope).value,
                StandardDataCoverageEvidenceModel.input_snapshot_hash == input_snapshot_hash.value,
                StandardDataCoverageEvidenceModel.materialization_fingerprint
                == materialization_fingerprint.value,
                StandardDataCoverageEvidenceModel.fresh_until > at,
            )
            .order_by(StandardDataCoverageEvidenceModel.recorded_at.desc())
            .limit(1)
        )

    def list_reusable_partitions(
        self,
        *,
        data_asset_id: str,
        data_contract_id: str,
        expectations: Sequence[StandardDataCoverageExpectation],
        at: datetime,
        limit: int = 1000,
    ) -> Sequence[StandardDataCoverageEvidence]:
        if isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        identities = tuple(
            (
                item.scope_hash.value,
                item.input_snapshot_hash.value,
                item.materialization_fingerprint.value,
            )
            for item in expectations
        )
        if not identities:
            return ()
        return self._many(
            sa.select(StandardDataCoverageEvidenceModel)
            .where(
                StandardDataCoverageEvidenceModel.data_asset_id == data_asset_id,
                StandardDataCoverageEvidenceModel.data_contract_id == data_contract_id,
                sa.tuple_(
                    StandardDataCoverageEvidenceModel.scope_hash,
                    StandardDataCoverageEvidenceModel.input_snapshot_hash,
                    StandardDataCoverageEvidenceModel.materialization_fingerprint,
                ).in_(identities),
                StandardDataCoverageEvidenceModel.fresh_until > at,
            )
            .order_by(
                StandardDataCoverageEvidenceModel.scope_hash,
                StandardDataCoverageEvidenceModel.recorded_at.desc(),
            )
            .limit(limit)
        )

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[StandardDataCoverageEvidence]:
        if isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        return self._many(
            sa.select(StandardDataCoverageEvidenceModel)
            .where(StandardDataCoverageEvidenceModel.data_asset_id == data_asset_id)
            .order_by(StandardDataCoverageEvidenceModel.recorded_at.desc())
            .limit(limit)
        )


class SqlAlchemyDatasetSnapshotRepository(_Repository[DatasetSnapshot, DatasetSnapshotModel]):
    domain_type = DatasetSnapshot
    model_type = DatasetSnapshotModel

    def _domain(
        self,
        model: DatasetSnapshotModel,
        *,
        overrides: Mapping[str, object] | None = None,
    ) -> DatasetSnapshot:
        return domain_from_model(
            model,
            DatasetSnapshot,
            overrides={
                **_time_range_overrides(model),
                **dict(overrides or {}),
            },
        )

    def append(self, snapshot: DatasetSnapshot) -> None:
        self._add(
            snapshot,
            exclude=frozenset(
                {
                    "effective_time_range",
                    "known_time_range",
                    "ingested_time_range",
                }
            ),
            overrides=_time_range_values(
                snapshot.effective_time_range,
                snapshot.known_time_range,
                snapshot.ingested_time_range,
            ),
        )

    def get(self, snapshot_id: str) -> DatasetSnapshot | None:
        return self._one(
            sa.select(DatasetSnapshotModel).where(DatasetSnapshotModel.id == snapshot_id)
        )

    def get_by_materialization(
        self,
        asset_materialization_id: str,
    ) -> DatasetSnapshot | None:
        return self._one(
            sa.select(DatasetSnapshotModel).where(
                DatasetSnapshotModel.asset_materialization_id == asset_materialization_id
            )
        )

    def list_for_asset(
        self,
        data_asset_id: str,
        *,
        limit: int,
    ) -> Sequence[DatasetSnapshot]:
        return self._many(
            sa.select(DatasetSnapshotModel)
            .where(DatasetSnapshotModel.data_asset_id == data_asset_id)
            .order_by(DatasetSnapshotModel.created_at.desc())
            .limit(limit)
        )

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        degraded: bool | None,
        before_created_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[DatasetSnapshot]:
        statement = sa.select(DatasetSnapshotModel)
        if data_asset_id is not None:
            statement = statement.where(DatasetSnapshotModel.data_asset_id == data_asset_id)
        if degraded is not None:
            statement = statement.where(DatasetSnapshotModel.degraded == degraded)
        if before_created_at is not None and before_id is not None:
            statement = statement.where(
                sa.tuple_(DatasetSnapshotModel.created_at, DatasetSnapshotModel.id)
                < (before_created_at, before_id)
            )
        return self._many(
            statement.order_by(
                DatasetSnapshotModel.created_at.desc(),
                DatasetSnapshotModel.id.desc(),
            ).limit(limit)
        )

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        degraded: bool | None,
    ) -> int:
        statement = sa.select(sa.func.count()).select_from(DatasetSnapshotModel)
        if data_asset_id is not None:
            statement = statement.where(DatasetSnapshotModel.data_asset_id == data_asset_id)
        if degraded is not None:
            statement = statement.where(DatasetSnapshotModel.degraded == degraded)
        return int(self._session.scalar(statement) or 0)


class SqlAlchemyAssetReleaseRepository(_Repository[AssetRelease, AssetReleaseModel]):
    domain_type = AssetRelease
    model_type = AssetReleaseModel

    def append(self, release: AssetRelease) -> None:
        self._add(release)

    def get(self, release_id: str) -> AssetRelease | None:
        return self._one(sa.select(AssetReleaseModel).where(AssetReleaseModel.id == release_id))

    def get_generation(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        generation: int,
    ) -> AssetRelease | None:
        return self._one(
            sa.select(AssetReleaseModel).where(
                AssetReleaseModel.data_asset_id == data_asset_id,
                AssetReleaseModel.channel == channel.value,
                AssetReleaseModel.generation == generation,
            )
        )

    def get_latest_at(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        *,
        published_at: datetime,
    ) -> AssetRelease | None:
        return self._one(
            sa.select(AssetReleaseModel)
            .where(
                AssetReleaseModel.data_asset_id == data_asset_id,
                AssetReleaseModel.channel == channel.value,
                AssetReleaseModel.published_at <= published_at,
            )
            .order_by(AssetReleaseModel.generation.desc())
            .limit(1)
        )

    def get_latest_for_snapshot(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        snapshot_id: str,
        *,
        published_at: datetime,
    ) -> AssetRelease | None:
        return self._one(
            sa.select(AssetReleaseModel)
            .where(
                AssetReleaseModel.data_asset_id == data_asset_id,
                AssetReleaseModel.channel == channel.value,
                AssetReleaseModel.snapshot_id == snapshot_id,
                AssetReleaseModel.published_at <= published_at,
            )
            .order_by(AssetReleaseModel.generation.desc())
            .limit(1)
        )

    def list_for_channel(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
        *,
        limit: int,
    ) -> Sequence[AssetRelease]:
        return self._many(
            sa.select(AssetReleaseModel)
            .where(
                AssetReleaseModel.data_asset_id == data_asset_id,
                AssetReleaseModel.channel == channel.value,
            )
            .order_by(AssetReleaseModel.generation.desc())
            .limit(limit)
        )

    def list_page(
        self,
        *,
        data_asset_id: str | None,
        channel: ReleaseChannel | None,
        before_published_at: datetime | None,
        before_id: str | None,
        limit: int,
    ) -> Sequence[AssetRelease]:
        statement = sa.select(AssetReleaseModel)
        if data_asset_id is not None:
            statement = statement.where(AssetReleaseModel.data_asset_id == data_asset_id)
        if channel is not None:
            statement = statement.where(AssetReleaseModel.channel == channel.value)
        if before_published_at is not None and before_id is not None:
            statement = statement.where(
                sa.tuple_(AssetReleaseModel.published_at, AssetReleaseModel.id)
                < (before_published_at, before_id)
            )
        return self._many(
            statement.order_by(
                AssetReleaseModel.published_at.desc(),
                AssetReleaseModel.id.desc(),
            ).limit(limit)
        )

    def count_filtered(
        self,
        *,
        data_asset_id: str | None,
        channel: ReleaseChannel | None,
    ) -> int:
        statement = sa.select(sa.func.count()).select_from(AssetReleaseModel)
        if data_asset_id is not None:
            statement = statement.where(AssetReleaseModel.data_asset_id == data_asset_id)
        if channel is not None:
            statement = statement.where(AssetReleaseModel.channel == channel.value)
        return int(self._session.scalar(statement) or 0)


class SqlAlchemyAssetReleaseHeadRepository(_Repository[AssetReleaseHead, AssetReleaseHeadModel]):
    domain_type = AssetReleaseHead
    model_type = AssetReleaseHeadModel

    def get(
        self,
        data_asset_id: str,
        channel: ReleaseChannel,
    ) -> AssetReleaseHead | None:
        return self._one(
            sa.select(AssetReleaseHeadModel).where(
                AssetReleaseHeadModel.data_asset_id == data_asset_id,
                AssetReleaseHeadModel.channel == channel.value,
            )
        )

    def initialize(self, head: AssetReleaseHead) -> None:
        self._add(head)

    def compare_and_swap(
        self,
        head: AssetReleaseHead,
        *,
        expected_generation: int,
        expected_lock_version: int,
    ) -> bool:
        values = domain_to_model_values(
            head,
            AssetReleaseHeadModel,
            exclude=frozenset({"data_asset_id", "channel"}),
        )
        return self._cas_update(
            AssetReleaseHeadModel.data_asset_id == head.data_asset_id,
            AssetReleaseHeadModel.channel == head.channel.value,
            AssetReleaseHeadModel.generation == expected_generation,
            AssetReleaseHeadModel.lock_version == expected_lock_version,
            values=values,
        )


class SqlAlchemyLineageEventRepository(_Repository[LineageEvent, LineageEventModel]):
    domain_type = LineageEvent
    model_type = LineageEventModel

    def append(self, event: LineageEvent) -> None:
        self._add(event)

    def get(self, event_id: str) -> LineageEvent | None:
        return self._one(sa.select(LineageEventModel).where(LineageEventModel.id == event_id))

    def list_for_run(
        self,
        run_id: str,
        *,
        limit: int | None = None,
    ) -> Sequence[LineageEvent]:
        statement = (
            sa.select(LineageEventModel)
            .where(LineageEventModel.run_id == run_id)
            .order_by(LineageEventModel.event_time)
        )
        if limit is not None:
            statement = statement.limit(limit)
        return self._many(statement)

    def list_for_dataset(
        self,
        dataset_kind: str,
        internal_id: str,
        *,
        limit: int,
    ) -> Sequence[LineageEvent]:
        statement = sa.select(LineageEventModel).order_by(LineageEventModel.event_time.desc())
        matched: list[LineageEvent] = []
        for model in self._session.scalars(statement):
            event = self._domain(model)
            datasets = (*event.inputs, *event.outputs)
            if any(
                item.kind.value == dataset_kind and item.internal_id == internal_id
                for item in datasets
            ):
                matched.append(event)
                if len(matched) == limit:
                    break
        return tuple(matched)


class SqlAlchemyQueryReceiptRepository(_Repository[QueryReceipt, QueryReceiptModel]):
    domain_type = QueryReceipt
    model_type = QueryReceiptModel

    def append(self, receipt: QueryReceipt) -> None:
        self._add(
            receipt,
            overrides={
                "scope_start": receipt.scope.time_range.start,
                "scope_end": receipt.scope.time_range.end,
                "scope_hash": str(stable_hash(receipt.scope)),
            },
        )

    def get(self, receipt_id: str) -> QueryReceipt | None:
        return self._one(sa.select(QueryReceiptModel).where(QueryReceiptModel.id == receipt_id))

    def list_for_consumer(
        self,
        consumer_type: str,
        consumer_id: str,
    ) -> Sequence[QueryReceipt]:
        return self._many(
            sa.select(QueryReceiptModel)
            .where(
                QueryReceiptModel.consumer_type == consumer_type,
                QueryReceiptModel.consumer_id == consumer_id,
            )
            .order_by(QueryReceiptModel.created_at.desc())
        )

    def list_for_snapshot(
        self,
        snapshot_id: str,
        *,
        limit: int,
    ) -> Sequence[QueryReceipt]:
        return self._many(
            sa.select(QueryReceiptModel)
            .where(QueryReceiptModel.snapshot_id == snapshot_id)
            .order_by(QueryReceiptModel.created_at.desc())
            .limit(limit)
        )
