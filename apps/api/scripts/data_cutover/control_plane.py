"""把冻结 bundle 的控制面幂等迁入正式数据平台定义。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from uuid import NAMESPACE_URL, uuid5

from app.application.data import (
    AssetDefinitionCompiler,
    CatalogDeployer,
    DataPlatformUnitOfWorkFactory,
    DefinitionRegistry,
)
from app.application.data.asset_definitions import (
    G6_EXTENDED_ASSET_SPECS,
    DailyBarsSourceBinding,
    InstrumentRegistrySourceBinding,
    TradeCalendarSourceBinding,
    build_cn_a_daily_bars_automation_policy,
    build_cn_a_daily_bars_quality_policy,
    build_cn_a_daily_bars_source_selection_policy,
    build_cn_a_instruments_automation_policy,
    build_cn_a_instruments_quality_policy,
    build_cn_a_instruments_source_selection_policy,
    build_cn_a_trade_calendar_quality_policy,
    build_cn_a_trade_calendar_source_selection_policy,
    build_extended_quality_policy,
    build_extended_source_selection_policy,
    register_cn_a_daily_bars_definition,
    register_cn_a_instruments_definition,
    register_cn_a_trade_calendar_definition,
    register_extended_asset_definitions,
)
from app.domain.data import (
    ConnectorCode,
    CredentialRef,
    DefinitionStatus,
    Source,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
    SourceSelectionPolicy,
    SourceStream,
    StreamDefinition,
    stable_hash,
)
from app.infrastructure.data import (
    akshare_connector_definition,
    akshare_hist_stream_definition,
    cn_a_market_calendar_connector_definition,
    cn_a_market_calendar_stream_definition,
    g6_extended_connector_definitions,
    g6_extended_stream_definitions,
    instrument_registry_connector_definition,
    instrument_registry_stream_definition,
    tushare_connector_definition,
    tushare_daily_stream_definition,
)
from scripts.data_cutover.bundle import (
    CutoverBundle,
    CutoverDisposition,
    ExportedRecord,
)

_CONTROL_TABLES = frozenset(
    {
        "data_providers",
        "data_provider_health",
        "data_source_selections",
        "data_product_specs",
        "data_source_policy_versions",
        "data_quality_issues",
    }
)
_PROVIDER_ALIASES = {
    "tushare": "tushare",
    "akshare": "akshare",
    "fred": "fx_rate_registry",
    "fred_h10": "fx_rate_registry",
    "gics": "licensed_gics_file_registry",
    "licensed_gics": "licensed_gics_file_registry",
    "etf_disclosure": "etf_holding_registry",
}


class ControlPlaneImportError(RuntimeError):
    """控制面 bundle 与目标定义冲突或无法形成完整处置。"""


def _id(manifest_hash: str, *parts: str) -> str:
    return str(uuid5(NAMESPACE_URL, ":".join(("wealth-quant", "g8", manifest_hash, *parts))))


@dataclass(frozen=True, slots=True)
class ImportDisposition:
    source_table: str
    source_key: str
    disposition: CutoverDisposition
    target_refs: tuple[str, ...]
    evidence_hash: str

    def to_json(self) -> Mapping[str, object]:
        return {
            "source_table": self.source_table,
            "source_key": self.source_key,
            "disposition": self.disposition.value,
            "target_refs": self.target_refs,
            "evidence_hash": self.evidence_hash,
        }


@dataclass(frozen=True, slots=True)
class ControlPlaneImportReceipt:
    manifest_hash: str
    catalog_hash: str
    source_ids: tuple[str, ...]
    source_stream_ids: tuple[str, ...]
    dispositions: tuple[ImportDisposition, ...]
    receipt_hash: str

    @classmethod
    def build(
        cls,
        *,
        manifest_hash: str,
        catalog_hash: str,
        source_ids: Sequence[str],
        source_stream_ids: Sequence[str],
        dispositions: Sequence[ImportDisposition],
    ) -> ControlPlaneImportReceipt:
        ordered = tuple(
            sorted(
                dispositions,
                key=lambda item: (item.source_table, item.source_key),
            )
        )
        payload = {
            "manifest_hash": manifest_hash,
            "catalog_hash": catalog_hash,
            "source_ids": sorted(source_ids),
            "source_stream_ids": sorted(source_stream_ids),
            "dispositions": [item.to_json() for item in ordered],
        }
        return cls(
            manifest_hash=manifest_hash,
            catalog_hash=catalog_hash,
            source_ids=tuple(sorted(source_ids)),
            source_stream_ids=tuple(sorted(source_stream_ids)),
            dispositions=ordered,
            receipt_hash=str(stable_hash(payload)),
        )


class ControlPlaneImporter:
    def __init__(
        self,
        *,
        bundle: CutoverBundle,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._bundle = bundle
        self._uow_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._manifest_hash = bundle.manifest.manifest_hash

    def import_all(self) -> ControlPlaneImportReceipt:
        connectors = self._connector_definitions()
        streams = self._stream_definitions()
        provider_records = self._provider_records()
        source_by_connector, stream_by_key = self._install_sources(
            connectors=connectors,
            streams=streams,
            provider_records=provider_records,
        )
        catalog = self._install_catalog()
        self._install_policies(
            source_by_connector=source_by_connector,
            stream_by_key=stream_by_key,
        )
        dispositions = self._dispositions(
            provider_records=provider_records,
            source_by_connector=source_by_connector,
            catalog_hash=str(catalog.catalog_hash),
        )
        return ControlPlaneImportReceipt.build(
            manifest_hash=self._manifest_hash,
            catalog_hash=str(catalog.catalog_hash),
            source_ids=tuple(source.id for source in source_by_connector.values()),
            source_stream_ids=tuple(stream.id for stream in stream_by_key.values()),
            dispositions=dispositions,
        )

    def _install_sources(
        self,
        *,
        connectors: Sequence[object],
        streams: Sequence[StreamDefinition],
        provider_records: Sequence[ExportedRecord],
    ) -> tuple[Mapping[str, Source], Mapping[str, SourceStream]]:
        provider_by_connector: dict[str, ExportedRecord] = {}
        for record in provider_records:
            code = str(record.payload.get("code", "")).strip().lower()
            connector = _PROVIDER_ALIASES.get(code, code)
            if connector:
                provider_by_connector.setdefault(connector, record)

        source_by_connector: dict[str, Source] = {}
        stream_by_key: dict[str, SourceStream] = {}
        with self._uow_factory() as uow:
            for raw_connector in connectors:
                connector = raw_connector
                assert hasattr(connector, "code")
                existing_connector = uow.source_connectors.get_revision(
                    connector.code,
                    connector.revision,
                )
                if existing_connector is None:
                    uow.source_connectors.add_revision(connector)
                elif existing_connector != connector:
                    raise ControlPlaneImportError(
                        f"Connector {connector.code.value} revision 冲突。"
                    )
            uow.flush()
            for stream in streams:
                existing_stream = uow.stream_definitions.get_revision(
                    stream.connector_code,
                    stream.connector_revision,
                    stream.stream_key,
                    stream.revision,
                )
                if existing_stream is None:
                    uow.stream_definitions.add_revision(stream)
                elif existing_stream != stream:
                    raise ControlPlaneImportError(
                        f"Stream {stream.stream_key.value} revision 冲突。"
                    )
            uow.flush()
            for raw_connector in connectors:
                connector = raw_connector
                code = connector.code.value
                provider = provider_by_connector.get(code)
                source = self._source(connector.code, provider)
                existing_source = uow.sources.get_by_key(source.source_key)
                if existing_source is None:
                    uow.sources.add(source)
                elif existing_source != source:
                    raise ControlPlaneImportError(f"Source {source.source_key.value} 冲突。")
                source_by_connector[code] = existing_source or source
            uow.flush()
            for stream in streams:
                source = source_by_connector[stream.connector_code.value]
                configured = self._source_stream(source, stream)
                existing_configured = uow.source_streams.get_by_definition(
                    source.id,
                    stream.id,
                )
                if existing_configured is None:
                    uow.source_streams.add(configured)
                elif existing_configured != configured:
                    raise ControlPlaneImportError(f"SourceStream {stream.stream_key.value} 冲突。")
                actual = existing_configured or configured
                stream_by_key[stream.stream_key.value] = actual
            uow.commit()
        return MappingProxyType(source_by_connector), MappingProxyType(stream_by_key)

    def _install_catalog(self) -> object:
        registry = DefinitionRegistry()
        register_cn_a_instruments_definition(registry)
        register_cn_a_trade_calendar_definition(registry)
        register_cn_a_daily_bars_definition(registry)
        register_extended_asset_definitions(registry)
        catalog = AssetDefinitionCompiler().compile(registry)
        deployer = CatalogDeployer(
            self._uow_factory,
            clock=self._clock,
            id_factory=lambda: _id(self._manifest_hash, "catalog"),
        )
        deployer.deploy(catalog, created_by="system:data-cutover")
        deployer.activate(
            catalog.catalog_hash,
            activated_by="system:data-cutover",
        )
        return catalog

    def _install_policies(
        self,
        *,
        source_by_connector: Mapping[str, Source],
        stream_by_key: Mapping[str, SourceStream],
    ) -> None:
        quality_policies = (
            build_cn_a_instruments_quality_policy(),
            build_cn_a_trade_calendar_quality_policy(),
            build_cn_a_daily_bars_quality_policy(),
            *(build_extended_quality_policy(spec.key) for spec in G6_EXTENDED_ASSET_SPECS),
        )
        source_policies: list[SourceSelectionPolicy] = [
            build_cn_a_instruments_source_selection_policy(
                InstrumentRegistrySourceBinding(
                    source_by_connector["instrument_registry"].id,
                    stream_by_key["instrument_identities"].id,
                )
            ),
            build_cn_a_trade_calendar_source_selection_policy(
                TradeCalendarSourceBinding(
                    source_by_connector["cn_market_calendar_registry"].id,
                    stream_by_key["market_sessions"].id,
                )
            ),
            build_cn_a_daily_bars_source_selection_policy(
                DailyBarsSourceBinding(
                    tushare_source_id=source_by_connector["tushare"].id,
                    tushare_stream_id=stream_by_key["daily"].id,
                    akshare_source_id=source_by_connector["akshare"].id,
                    akshare_stream_id=stream_by_key["stock_zh_a_hist"].id,
                )
            ),
        ]
        for spec in G6_EXTENDED_ASSET_SPECS:
            if spec.streams:
                source_policies.append(
                    build_extended_source_selection_policy(
                        spec.key,
                        source_bindings={
                            item.stream_key: (
                                source_by_connector[
                                    stream_by_key[item.stream_key].connector_code.value
                                ].id,
                                stream_by_key[item.stream_key].id,
                            )
                            for item in spec.streams
                        },
                    )
                )
        automations = (
            build_cn_a_instruments_automation_policy(),
            build_cn_a_daily_bars_automation_policy(
                calendar_asset_id="32000000-0000-4000-8000-000000000001",
            ),
        )
        with self._uow_factory() as uow:
            for policy in quality_policies:
                current = uow.quality_policy_versions.get_revision(
                    policy.data_contract_id,
                    policy.version,
                )
                if current is None:
                    uow.quality_policy_versions.add_revision(policy)
                elif current.definition_hash != policy.definition_hash:
                    raise ControlPlaneImportError("QualityPolicy revision 冲突。")
            for policy in source_policies:
                current = uow.source_selection_policies.get_revision(
                    policy.data_contract_id,
                    policy.version,
                )
                if current is None:
                    uow.source_selection_policies.add_revision(policy)
                elif current.definition_hash != policy.definition_hash:
                    raise ControlPlaneImportError("SourceSelectionPolicy revision 冲突。")
            for automation in automations:
                current = uow.automation_policies.get_revision(
                    automation.policy_key,
                    automation.revision,
                )
                if current is None:
                    uow.automation_policies.add_revision(automation)
                elif current.definition_hash != automation.definition_hash:
                    raise ControlPlaneImportError("AutomationPolicy revision 冲突。")
            uow.commit()
        self._activate_definition_policies(quality_policies, source_policies)

    def _activate_definition_policies(
        self,
        quality_policies: Sequence[object],
        source_policies: Sequence[SourceSelectionPolicy],
    ) -> None:
        with self._uow_factory() as uow:
            for raw_policy in quality_policies:
                policy = raw_policy
                current = uow.quality_policy_versions.get_revision(
                    policy.data_contract_id,
                    policy.version,
                )
                assert current is not None
                if current.status is DefinitionStatus.DRAFT:
                    uow.quality_policy_versions.transition_status(
                        policy.data_contract_id,
                        policy.version,
                        expected=DefinitionStatus.DRAFT,
                        target=DefinitionStatus.VALIDATING,
                    )
                    current = policy
                if current.status in {
                    DefinitionStatus.DRAFT,
                    DefinitionStatus.VALIDATING,
                }:
                    uow.quality_policy_versions.transition_status(
                        policy.data_contract_id,
                        policy.version,
                        expected=DefinitionStatus.VALIDATING,
                        target=DefinitionStatus.ACTIVE,
                    )
            for policy in source_policies:
                current = uow.source_selection_policies.get_revision(
                    policy.data_contract_id,
                    policy.version,
                )
                assert current is not None
                if current.status is DefinitionStatus.DRAFT:
                    uow.source_selection_policies.transition_status(
                        policy.data_contract_id,
                        policy.version,
                        expected=DefinitionStatus.DRAFT,
                        target=DefinitionStatus.VALIDATING,
                    )
                    current = policy
                if current.status in {
                    DefinitionStatus.DRAFT,
                    DefinitionStatus.VALIDATING,
                }:
                    uow.source_selection_policies.transition_status(
                        policy.data_contract_id,
                        policy.version,
                        expected=DefinitionStatus.VALIDATING,
                        target=DefinitionStatus.ACTIVE,
                    )
            uow.commit()

    def _source(
        self,
        connector_code: ConnectorCode,
        provider: ExportedRecord | None,
    ) -> Source:
        payload = provider.payload if provider is not None else {}
        credential = payload.get("credential_ref")
        has_credential = isinstance(credential, str) and credential.startswith("vault://")
        if not has_credential:
            credential = f"vault://data-cutover/unconfigured/{connector_code.value}"
        config = payload.get("config", {})
        if not isinstance(config, Mapping):
            config = {}
        enabled = bool(payload.get("enabled", False)) and has_credential
        return Source(
            id=_id(self._manifest_hash, "source", connector_code.value),
            connector_code=connector_code,
            connector_revision=1,
            source_key=SourceKey(connector_code.value),
            name=str(payload.get("name") or connector_code.value),
            environment=SourceEnvironment.PRODUCTION,
            credential_ref=CredentialRef(str(credential)),
            config=dict(config),
            enabled=enabled,
            health_status=SourceHealthStatus.UNKNOWN,
            last_checked_at=None,
            quota_policy={},
            compliance_policy={"migration_manifest_hash": self._manifest_hash},
            created_by="system:data-cutover",
            updated_by="system:data-cutover",
            lock_version=1,
        )

    def _source_stream(
        self,
        source: Source,
        stream: StreamDefinition,
    ) -> SourceStream:
        return SourceStream(
            id=_id(
                self._manifest_hash,
                "source-stream",
                source.connector_code.value,
                stream.stream_key.value,
            ),
            source_id=source.id,
            source_key=source.source_key,
            connector_code=source.connector_code,
            connector_revision=source.connector_revision,
            stream_definition_id=stream.id,
            stream_key=stream.stream_key,
            stream_revision=stream.revision,
            enabled=source.enabled,
            rate_limit_override={},
            timeout_override={},
            coverage_constraints={},
            permission_evidence={"migration_manifest_hash": self._manifest_hash},
            health_status=SourceHealthStatus.UNKNOWN,
            last_schema_probe_at=None,
            lock_version=1,
        )

    def _provider_records(self) -> tuple[ExportedRecord, ...]:
        table = next(
            (item for item in self._bundle.manifest.tables if item.name == "data_providers"),
            None,
        )
        return () if table is None else self._bundle.records(table)

    def _dispositions(
        self,
        *,
        provider_records: Sequence[ExportedRecord],
        source_by_connector: Mapping[str, Source],
        catalog_hash: str,
    ) -> tuple[ImportDisposition, ...]:
        provider_targets: dict[str, str] = {}
        for record in provider_records:
            legacy_code = str(record.payload.get("code", "")).strip().lower()
            connector = _PROVIDER_ALIASES.get(legacy_code, legacy_code)
            source = source_by_connector.get(connector)
            if source is not None:
                provider_targets[record.source_key] = f"source:{source.id}"
        dispositions: list[ImportDisposition] = []
        for table in self._bundle.manifest.tables:
            if table.name not in _CONTROL_TABLES:
                continue
            for record in self._bundle.records(table):
                if table.name == "data_providers" and record.source_key in provider_targets:
                    disposition = CutoverDisposition.IMPORTED
                    refs = (provider_targets[record.source_key],)
                elif table.name in {
                    "data_product_specs",
                    "data_source_policy_versions",
                    "data_source_selections",
                }:
                    disposition = CutoverDisposition.RECOMPUTED
                    refs = (f"catalog:{catalog_hash}",)
                else:
                    disposition = CutoverDisposition.ARCHIVED
                    refs = ()
                dispositions.append(
                    ImportDisposition(
                        source_table=table.name,
                        source_key=record.source_key,
                        disposition=disposition,
                        target_refs=refs,
                        evidence_hash=str(
                            stable_hash(
                                {
                                    "manifest_hash": self._manifest_hash,
                                    "source_table": table.name,
                                    "source_key": record.source_key,
                                    "disposition": disposition,
                                    "target_refs": refs,
                                }
                            )
                        ),
                    )
                )
        return tuple(dispositions)

    @staticmethod
    def _connector_definitions() -> tuple[object, ...]:
        definitions = (
            instrument_registry_connector_definition(),
            cn_a_market_calendar_connector_definition(),
            tushare_connector_definition(),
            akshare_connector_definition(),
            *g6_extended_connector_definitions(),
        )
        by_code = {item.code.value: item for item in definitions}
        return tuple(by_code[key] for key in sorted(by_code))

    @staticmethod
    def _stream_definitions() -> tuple[StreamDefinition, ...]:
        definitions = (
            instrument_registry_stream_definition(),
            cn_a_market_calendar_stream_definition(),
            tushare_daily_stream_definition(),
            akshare_hist_stream_definition(),
            *g6_extended_stream_definitions(),
        )
        return tuple(
            sorted(
                definitions,
                key=lambda item: (
                    item.connector_code.value,
                    item.stream_key.value,
                    item.revision,
                ),
            )
        )
