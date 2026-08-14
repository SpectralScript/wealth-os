"""数据资产与来源目录的 HTTP 无关应用查询边界。"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime
from uuid import uuid4

from app.application.data.commands.sources import (
    ConfigureSourceCommand,
    ConfigureSourceStreamCommand,
    SetSourceEnabledCommand,
    SourceConnectionTestResult,
    SourceHealthCheckRead,
    SourceHealthService,
    SourceManager,
    SourceProbeRejectedError,
    SourceProbeTarget,
    SourceRead,
    SourceStreamRead,
)
from app.application.data.credential_resolution import (
    CredentialResolutionError,
    SourceCredentialProtector,
)
from app.application.data.standard_data_catalog import (
    STANDARD_DATA_SOURCE_REFERENCES_BY_API,
    STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API,
)
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    AssetKey,
    AssetMaterialization,
    AssetMaterializationStatus,
    CapabilityCode,
    ConnectorCode,
    CredentialRef,
    DataAsset,
    DataContract,
    MaterializationDefinition,
    Source,
    SourceEnvironment,
    StreamDefinition,
    StreamKey,
    to_canonical_value,
)

_VIEW_ROLES = frozenset({"viewer", "researcher", "operator", "trader", "admin"})
_RUN_ROLES = frozenset({"researcher", "operator", "trader", "admin"})
_SOURCE_WRITE_ROLES = frozenset({"operator", "admin"})
_ADMIN_ROLES = frozenset({"admin"})
_MAX_PAGE_SIZE = 200
_ASSET_KINDS = frozenset({"reference", "timeseries", "event", "document", "derived"})
_DATA_LAYERS = frozenset({"source_replica", "standard", "derived", "application_dataset"})
_ASSET_LIFECYCLE_STATUSES = frozenset({"active", "deprecated", "retired"})
_DEFINITION_LIFECYCLE_STATUSES = frozenset(
    {"draft", "validating", "testing", "active", "deprecated", "retired"}
)
_SOURCE_ENVIRONMENTS = frozenset({"development", "test", "staging", "production"})
_SOURCE_HEALTH_STATUSES = frozenset({"healthy", "degraded", "unhealthy", "unknown"})


class CatalogAccessError(RuntimeError):
    """目录访问的稳定应用错误基类。"""


class CatalogNotFoundError(CatalogAccessError):
    """请求的目录资源不存在。"""


class CatalogValidationError(CatalogAccessError):
    """查询或写入参数无效。"""


class CatalogPermissionDeniedError(CatalogAccessError):
    """当前主体没有执行目标动作的权限。"""


class CatalogCursorError(CatalogValidationError):
    """游标无效、过期或与当前筛选条件不匹配。"""


class CatalogServiceUnavailableError(CatalogAccessError):
    """目录依赖的运行时能力尚未配置。"""


@dataclass(frozen=True, slots=True)
class CatalogPrincipal:
    subject: str
    roles: frozenset[str]

    def __post_init__(self) -> None:
        if not self.subject or not self.roles:
            raise ValueError("目录访问主体必须包含稳定 subject 和至少一个 role。")


@dataclass(frozen=True, slots=True)
class CatalogPageRequest:
    limit: int = 50
    cursor: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.limit, bool) or not 1 <= self.limit <= _MAX_PAGE_SIZE:
            raise CatalogValidationError(f"limit 必须在 1 到 {_MAX_PAGE_SIZE} 之间。")


@dataclass(frozen=True, slots=True)
class CatalogPage[T]:
    items: tuple[T, ...]
    total: int
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class AssetCatalogFilter:
    domain: str | None = None
    asset_kind: str | None = None
    data_layer: str | None = None
    lifecycle_status: str | None = None
    search: str | None = None


@dataclass(frozen=True, slots=True)
class SourceCatalogFilter:
    connector_code: str | None = None
    environment: str | None = None
    health_status: str | None = None
    search: str | None = None


@dataclass(frozen=True, slots=True)
class AssetCatalogRead:
    id: str
    asset_key: str
    name: str
    description: str
    domain: str
    owner: str
    asset_kind: str
    data_layer: str
    asset_subtype: str | None
    classification: str
    visibility: str
    lifecycle_status: str
    created_at: datetime
    allowed_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AssetHealthFacetRead:
    code: str
    status: str
    summary: str


@dataclass(frozen=True, slots=True)
class AssetCatalogHealthRead:
    status: str
    facets: tuple[AssetHealthFacetRead, ...]
    evaluated_context: None = None


@dataclass(frozen=True, slots=True)
class DataContractCatalogRead:
    id: str
    data_asset_id: str
    version: int
    lifecycle_status: str
    schema_definition: Mapping[str, object]
    primary_key: tuple[str, ...]
    entity_keys: tuple[str, ...]
    grain: Mapping[str, object]
    partition_spec: Mapping[str, object]
    sort_spec: Mapping[str, object]
    effective_time_field: str
    known_time_field: str
    ingested_time_field: str
    timezone: str
    frequency: str
    currency_semantics: Mapping[str, object]
    normalization_semantics: Mapping[str, object]
    contract_constraints: Mapping[str, object]
    freshness_policy: Mapping[str, object]
    retention_policy: Mapping[str, object]
    storage_policy: Mapping[str, object]
    preview_policy: Mapping[str, object]
    access_policy: Mapping[str, object]
    default_quality_policy_version_id: str | None
    compatibility: str | None
    created_by: str
    published_at: datetime | None
    created_at: datetime
    schema_hash: str | None
    definition_hash: str | None


@dataclass(frozen=True, slots=True)
class MaterializationInputCatalogRead:
    input_name: str
    sequence: int
    input_kind: str
    stream_capability_code: str | None
    upstream_asset_key: str | None
    required: bool
    join_role: str
    request_mapping: Mapping[str, object]
    selection_policy: Mapping[str, object]
    required_schema_hash: str
    allow_empty: bool
    completeness_rule: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class MaterializationDefinitionCatalogRead:
    id: str
    data_contract_id: str
    code: str
    version: int
    lifecycle_status: str
    materialization_kind: str
    transform_ref: str
    transform_version: int
    code_hash: str
    parameter_schema: Mapping[str, object]
    default_parameters: Mapping[str, object]
    output_schema_hash: str
    resource_policy: Mapping[str, object]
    partition_planner_ref: str
    asset_check_codes: tuple[str, ...]
    deterministic: bool
    inputs: tuple[MaterializationInputCatalogRead, ...]
    created_by: str
    created_at: datetime
    activated_at: datetime | None
    definition_hash: str | None


@dataclass(frozen=True, slots=True)
class AssetMaterializationCatalogRead:
    id: str
    run_id: str
    data_asset_id: str
    data_contract_id: str
    quality_policy_version_id: str
    materialization_definition_id: str
    status: str
    coverage: Mapping[str, object] | None
    partition_manifest_hash: str | None
    row_count: int
    byte_count: int
    file_count: int
    schema_hash: str | None
    input_hash: str | None
    final_check_summary: Mapping[str, object]
    created_at: datetime
    finalized_at: datetime | None
    lock_version: int


@dataclass(frozen=True, slots=True)
class AssetCatalogDetailRead:
    asset: AssetCatalogRead
    active_contract: DataContractCatalogRead | None
    active_materialization_definitions: tuple[MaterializationDefinitionCatalogRead, ...]
    health: AssetCatalogHealthRead
    default_fitness: None = None
    default_fitness_context: None = None


@dataclass(frozen=True, slots=True)
class StreamDefinitionCatalogRead:
    id: str
    stream_key: str
    revision: int
    display_name: str
    description: str
    documentation_url: str | None
    capability_code: str
    response_schema_hash: str
    pagination_mode: str
    page_limit: int | None
    supports_incremental: bool
    supports_backfill: bool
    lifecycle_status: str


@dataclass(frozen=True, slots=True)
class SourceApiParameterCatalogRead:
    name: str
    type: str
    description: str


@dataclass(frozen=True, slots=True)
class SourceApiStandardDataReferenceCatalogRead:
    item_code: str
    item_name: str


@dataclass(frozen=True, slots=True)
class SourceApiCatalogRead:
    api_name: str
    display_name: str
    description: str
    documentation_url: str | None
    category_path: tuple[str, ...]
    parameters: tuple[SourceApiParameterCatalogRead, ...]
    referenced_by: tuple[SourceApiStandardDataReferenceCatalogRead, ...]
    source_replica_asset_keys: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SourceApiGroupCatalogRead:
    code: str
    title: str
    documentation_url: str | None
    apis: tuple[SourceApiCatalogRead, ...]


@dataclass(frozen=True, slots=True)
class SourceConnectorCatalogRead:
    code: str
    revision: int
    package_name: str
    access_mode: str
    package_documentation_url: str | None
    connector_version: str
    version_label: str
    version_source: str
    lifecycle_status: str
    capability_schema: Mapping[str, object]
    config_schema: Mapping[str, object]
    credential_field_names: tuple[str, ...]
    streams: tuple[StreamDefinitionCatalogRead, ...]
    api_count: int
    allowed_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SourceConnectorApiCatalogRead:
    connector_code: str
    connector_revision: int
    package_name: str
    package_version: str
    access_mode: str
    package_documentation_url: str | None
    groups: tuple[SourceApiGroupCatalogRead, ...]


@dataclass(frozen=True, slots=True)
class SourceApiParameterPresentation:
    name: str
    type: str
    description: str


@dataclass(frozen=True, slots=True)
class SourceApiPresentation:
    display_name: str
    description: str
    documentation_url: str | None = None
    category_path: tuple[str, ...] = ()
    parameters: tuple[SourceApiParameterPresentation, ...] = ()


@dataclass(frozen=True, slots=True)
class SourceApiGroupPresentation:
    code: str
    title: str
    documentation_url: str | None
    apis: Mapping[str, SourceApiPresentation]


@dataclass(frozen=True, slots=True)
class SourceConnectorPresentation:
    connector_version: str
    version_label: str
    version_source: str
    apis: Mapping[str, SourceApiPresentation]
    package_name: str = ""
    access_mode: str = "native_package"
    package_documentation_url: str | None = None
    api_groups: tuple[SourceApiGroupPresentation, ...] = ()


@dataclass(frozen=True, slots=True)
class SourceCatalogRead:
    source: SourceRead
    allowed_actions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SourceStreamCatalogRead:
    source_stream: SourceStreamRead
    allowed_actions: tuple[str, ...]
    dependent_asset_keys: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SourceHealthCheckBatchRead:
    source_id: str
    results: tuple[SourceHealthCheckRead, ...]


@dataclass(frozen=True, slots=True)
class SourceConnectionTestRequest:
    connector_code: str
    connector_revision: int
    credential_ref: str | None
    config: Mapping[str, object]
    credentials: Mapping[str, str] | None = field(default=None, repr=False)
    source_id: str | None = None


@dataclass(frozen=True, slots=True)
class SourceConnectionTestRead:
    connector_code: str
    connector_revision: int
    results: tuple[SourceConnectionTestResult, ...]


@dataclass(frozen=True, slots=True)
class ConfigureSourceRequest:
    connector_revision: int
    expected_lock_version: int | None
    name: str
    environment: str
    credential_ref: str | None
    config: Mapping[str, object]
    enabled: bool
    health_check_interval_seconds: int
    quota_policy: Mapping[str, object]
    compliance_policy: Mapping[str, object]
    credentials: Mapping[str, str] | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class SetSourceEnabledRequest:
    expected_lock_version: int
    enabled: bool


class DataCatalogService:
    """统一承载目录权限、筛选、分页、DTO 和来源控制用例。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        source_manager: SourceManager | None = None,
        source_health_service: SourceHealthService | None = None,
        source_credential_protector: SourceCredentialProtector | None = None,
        source_connector_presentations: Mapping[str, SourceConnectorPresentation] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._source_manager = source_manager or SourceManager(unit_of_work_factory)
        self._source_health_service = source_health_service
        self._source_credential_protector = source_credential_protector
        self._source_connector_presentations = dict(source_connector_presentations or {})

    def list_assets(
        self,
        filters: AssetCatalogFilter,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
    ) -> CatalogPage[AssetCatalogRead]:
        self._require(principal, _VIEW_ROLES, "查看数据资产")
        _validate_filter(filters.asset_kind, _ASSET_KINDS, field="asset_kind")
        _validate_filter(
            filters.data_layer,
            _DATA_LAYERS,
            field="data_layer",
        )
        _validate_filter(
            filters.lifecycle_status,
            _ASSET_LIFECYCLE_STATUSES,
            field="lifecycle_status",
        )
        with self._unit_of_work_factory() as unit_of_work:
            assets = unit_of_work.data_assets.list_all()
        normalized_search = _normalized_search(filters.search)
        filtered = tuple(
            item
            for item in assets
            if (filters.domain is None or item.domain == filters.domain)
            and (filters.asset_kind is None or item.asset_kind.value == filters.asset_kind)
            and (filters.data_layer is None or item.data_layer.value == filters.data_layer)
            and (filters.lifecycle_status is None or item.status.value == filters.lifecycle_status)
            and (
                normalized_search is None
                or normalized_search
                in f"{item.asset_key.value} {item.name} {item.description}".lower()
            )
        )
        return _page_by_key(
            tuple(_asset_read(item, principal) for item in filtered),
            page=page,
            resource="assets",
            filter_value=filters,
            key=lambda item: item.asset_key,
        )

    def get_asset(
        self,
        asset_key: str,
        principal: CatalogPrincipal,
    ) -> AssetCatalogDetailRead:
        self._require(principal, _VIEW_ROLES, "查看数据资产")
        key = _asset_key(asset_key)
        with self._unit_of_work_factory() as unit_of_work:
            asset = unit_of_work.data_assets.get_by_key(key)
            if asset is None:
                raise CatalogNotFoundError("DataAsset 不存在。")
            contract = unit_of_work.data_contracts.get_active(key)
            definitions = (
                ()
                if contract is None
                else unit_of_work.materialization_definitions.list_active_for_contract(contract.id)
            )
        return AssetCatalogDetailRead(
            asset=_asset_read(asset, principal),
            active_contract=None if contract is None else _contract_read(contract),
            active_materialization_definitions=tuple(
                _materialization_read(item) for item in definitions
            ),
            health=_catalog_health(contract=contract, definitions=definitions),
        )

    def list_contracts(
        self,
        asset_key: str,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        lifecycle_status: str | None = None,
    ) -> CatalogPage[DataContractCatalogRead]:
        self._require(principal, _VIEW_ROLES, "查看数据契约")
        _validate_filter(
            lifecycle_status,
            _DEFINITION_LIFECYCLE_STATUSES,
            field="lifecycle_status",
        )
        key = _asset_key(asset_key)
        with self._unit_of_work_factory() as unit_of_work:
            if unit_of_work.data_assets.get_by_key(key) is None:
                raise CatalogNotFoundError("DataAsset 不存在。")
            contracts = unit_of_work.data_contracts.list_revisions(key)
        filtered = tuple(
            item
            for item in contracts
            if lifecycle_status is None or item.status.value == lifecycle_status
        )
        return _page_by_key(
            tuple(_contract_read(item) for item in filtered),
            page=page,
            resource=f"assets/{asset_key}/contracts",
            filter_value={"lifecycle_status": lifecycle_status},
            key=lambda item: f"{item.version:010d}",
        )

    def list_materialization_definitions(
        self,
        asset_key: str,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        lifecycle_status: str | None = None,
    ) -> CatalogPage[MaterializationDefinitionCatalogRead]:
        self._require(principal, _VIEW_ROLES, "查看物化定义")
        _validate_filter(
            lifecycle_status,
            _DEFINITION_LIFECYCLE_STATUSES,
            field="lifecycle_status",
        )
        key = _asset_key(asset_key)
        with self._unit_of_work_factory() as unit_of_work:
            asset = unit_of_work.data_assets.get_by_key(key)
            if asset is None:
                raise CatalogNotFoundError("DataAsset 不存在。")
            definitions = unit_of_work.materialization_definitions.list_for_asset(asset.id)
        filtered = tuple(
            item
            for item in definitions
            if lifecycle_status is None or item.status.value == lifecycle_status
        )
        return _page_by_key(
            tuple(_materialization_read(item) for item in filtered),
            page=page,
            resource=f"assets/{asset_key}/materialization-definitions",
            filter_value={"lifecycle_status": lifecycle_status},
            key=lambda item: f"{item.code}:{item.version:010d}",
        )

    def list_asset_materializations(
        self,
        asset_key: str,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
        *,
        status: str | None = None,
    ) -> CatalogPage[AssetMaterializationCatalogRead]:
        self._require(principal, _VIEW_ROLES, "查看资产物化历史")
        _validate_filter(
            status,
            frozenset(item.value for item in AssetMaterializationStatus),
            field="status",
        )
        key = _asset_key(asset_key)
        with self._unit_of_work_factory() as unit_of_work:
            asset = unit_of_work.data_assets.get_by_key(key)
            if asset is None:
                raise CatalogNotFoundError("DataAsset 不存在。")
            materializations = unit_of_work.asset_materializations.list_for_asset(asset.id)
        filtered = tuple(
            item for item in materializations if status is None or item.status.value == status
        )
        return _page_by_key(
            tuple(_asset_materialization_read(item) for item in filtered),
            page=page,
            resource=f"assets/{asset_key}/materializations",
            filter_value={"status": status},
            key=lambda item: f"{item.created_at.isoformat()}:{item.id}",
            reverse=True,
        )

    def list_source_connectors(
        self,
        principal: CatalogPrincipal,
    ) -> tuple[SourceConnectorCatalogRead, ...]:
        self._require(principal, _VIEW_ROLES, "查看来源连接器")
        with self._unit_of_work_factory() as unit_of_work:
            connectors = unit_of_work.source_connectors.list_active()
            streams = unit_of_work.stream_definitions.list_active()
        streams_by_connector: dict[tuple[str, int], list[StreamDefinition]] = {}
        for stream in streams:
            streams_by_connector.setdefault(
                (stream.connector_code.value, stream.connector_revision), []
            ).append(stream)
        return tuple(
            SourceConnectorCatalogRead(
                code=item.code.value,
                revision=item.revision,
                package_name=(
                    self._source_connector_presentations[item.code.value].package_name
                    if item.code.value in self._source_connector_presentations
                    else item.code.value
                ),
                access_mode=(
                    self._source_connector_presentations[item.code.value].access_mode
                    if item.code.value in self._source_connector_presentations
                    else "connector_adapter"
                ),
                package_documentation_url=(
                    self._source_connector_presentations[item.code.value].package_documentation_url
                    if item.code.value in self._source_connector_presentations
                    else None
                ),
                connector_version=(
                    self._source_connector_presentations[item.code.value].connector_version
                    if item.code.value in self._source_connector_presentations
                    else item.connector_version
                ),
                version_label=(
                    self._source_connector_presentations[item.code.value].version_label
                    if item.code.value in self._source_connector_presentations
                    else item.connector_version
                ),
                version_source=(
                    self._source_connector_presentations[item.code.value].version_source
                    if item.code.value in self._source_connector_presentations
                    else "connector_definition"
                ),
                lifecycle_status=item.status.value,
                capability_schema=_json_mapping(item.capability_schema),
                config_schema=_json_mapping(item.config_schema),
                credential_field_names=_credential_field_names(item.credential_schema),
                streams=tuple(
                    _stream_definition_read(
                        stream,
                        (
                            self._source_connector_presentations[item.code.value].apis.get(
                                stream.stream_key.value
                            )
                            if item.code.value in self._source_connector_presentations
                            else None
                        ),
                    )
                    for stream in streams_by_connector.get((item.code.value, item.revision), ())
                ),
                api_count=_source_api_count(
                    self._source_connector_presentations.get(item.code.value),
                    item.code.value,
                ),
                allowed_actions=(
                    ("view", "configure")
                    if principal.roles & _ADMIN_ROLES
                    else ("view",)
                ),
            )
            for item in connectors
        )

    def get_source_connector_apis(
        self,
        connector_code: str,
        connector_revision: int,
        principal: CatalogPrincipal,
    ) -> SourceConnectorApiCatalogRead:
        self._require(principal, _VIEW_ROLES, "查看来源连接器 API")
        try:
            code = ConnectorCode(connector_code)
        except (TypeError, ValueError) as exc:
            raise CatalogValidationError(str(exc)) from None
        with self._unit_of_work_factory() as unit_of_work:
            connector = unit_of_work.source_connectors.get_revision(
                code,
                connector_revision,
            )
        if connector is None:
            raise CatalogNotFoundError("SourceConnector 不存在。")
        presentation = self._source_connector_presentations.get(connector_code)
        return SourceConnectorApiCatalogRead(
            connector_code=connector_code,
            connector_revision=connector_revision,
            package_name=(connector_code if presentation is None else presentation.package_name),
            package_version=(
                connector.connector_version
                if presentation is None
                else presentation.connector_version
            ),
            access_mode=("connector_adapter" if presentation is None else presentation.access_mode),
            package_documentation_url=(
                None if presentation is None else presentation.package_documentation_url
            ),
            groups=(
                ()
                if presentation is None
                else _source_api_group_reads(presentation, connector_code)
            ),
        )

    def list_sources(
        self,
        filters: SourceCatalogFilter,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
    ) -> CatalogPage[SourceCatalogRead]:
        self._require(principal, _VIEW_ROLES, "查看数据来源")
        _validate_filter(
            filters.environment,
            _SOURCE_ENVIRONMENTS,
            field="environment",
        )
        _validate_filter(
            filters.health_status,
            _SOURCE_HEALTH_STATUSES,
            field="health_status",
        )
        with self._unit_of_work_factory() as unit_of_work:
            sources = unit_of_work.sources.list_all()
        search = _normalized_search(filters.search)
        filtered = tuple(
            item
            for item in sources
            if (
                filters.connector_code is None
                or item.connector_code.value == filters.connector_code
            )
            and (filters.environment is None or item.environment.value == filters.environment)
            and (filters.health_status is None or item.health_status.value == filters.health_status)
            and (search is None or search in f"{item.source_key.value} {item.name}".lower())
        )
        return _page_by_key(
            tuple(
                SourceCatalogRead(
                    source=_source_read(item),
                    allowed_actions=_source_actions(principal, item),
                )
                for item in filtered
            ),
            page=page,
            resource="sources",
            filter_value=filters,
            key=lambda item: item.source.source_key,
        )

    def get_source(self, source_id: str, principal: CatalogPrincipal) -> SourceCatalogRead:
        self._require(principal, _VIEW_ROLES, "查看数据来源")
        source = self._source_manager.get(source_id)
        return SourceCatalogRead(
            source=source,
            allowed_actions=_source_actions(principal, source),
        )

    def configure_source(
        self,
        connector_code: str,
        request: ConfigureSourceRequest,
        principal: CatalogPrincipal,
    ) -> SourceCatalogRead:
        self._require(principal, _ADMIN_ROLES, "配置数据来源")
        try:
            code = ConnectorCode(connector_code)
            with self._unit_of_work_factory() as unit_of_work:
                configured = tuple(unit_of_work.sources.list_by_connector(code))
            if len(configured) > 1:
                raise CatalogValidationError("连接器存在多份配置，请先修复数据一致性。")
            current = configured[0] if configured else None
            if request.credential_ref is not None or request.credentials is not None:
                credential_ref = self._credential_ref_from_input(
                    connector_code=code,
                    connector_revision=request.connector_revision,
                    credential_ref=request.credential_ref,
                    credentials=request.credentials,
                )
            elif current is not None:
                credential_ref = current.credential_ref
            else:
                raise CatalogValidationError("首次配置数据源时必须填写 Token 或凭证引用。")
            result = self._source_manager.configure(
                ConfigureSourceCommand(
                    connector_code=code,
                    connector_revision=request.connector_revision,
                    name=request.name,
                    environment=SourceEnvironment(request.environment),
                    credential_ref=credential_ref,
                    config=request.config,
                    enabled=request.enabled,
                    health_check_interval_seconds=request.health_check_interval_seconds,
                    quota_policy=request.quota_policy,
                    compliance_policy=request.compliance_policy,
                    actor=principal.subject,
                    expected_lock_version=request.expected_lock_version,
                )
            )
        except (CredentialResolutionError, TypeError, ValueError) as exc:
            raise CatalogValidationError(str(exc)) from None
        with self._unit_of_work_factory() as unit_of_work:
            stream_definitions = tuple(
                item
                for item in unit_of_work.stream_definitions.list_active()
                if item.connector_code.value == connector_code
                and item.connector_revision == request.connector_revision
            )
        if current is None:
            for definition in stream_definitions:
                self._source_manager.configure_stream(
                    ConfigureSourceStreamCommand(
                        source_id=result.source.id,
                        stream_key=definition.stream_key,
                        stream_revision=definition.revision,
                        enabled=True,
                        rate_limit_override={},
                        timeout_override={},
                        coverage_constraints={},
                        permission_evidence={},
                        actor=principal.subject,
                    )
                )
        return SourceCatalogRead(
            source=result.source,
            allowed_actions=_source_actions(principal, result.source),
        )

    def test_source_connection(
        self,
        request: SourceConnectionTestRequest,
        principal: CatalogPrincipal,
    ) -> SourceConnectionTestRead:
        self._require(
            principal,
            _ADMIN_ROLES if request.source_id is None else _SOURCE_WRITE_ROLES,
            "测试数据来源连接",
        )
        if request.credential_ref is not None or request.credentials is not None:
            self._require(principal, _ADMIN_ROLES, "使用新的来源凭证执行连接测试")
        if self._source_health_service is None:
            raise CatalogServiceUnavailableError("数据来源健康检查运行时尚未配置。")
        try:
            connector_code = ConnectorCode(request.connector_code)
            current_source: Source | None = None
            if request.source_id is not None:
                with self._unit_of_work_factory() as unit_of_work:
                    current_source = unit_of_work.sources.get(request.source_id)
                if current_source is None:
                    raise CatalogNotFoundError("DataSource 不存在。")
                if (
                    current_source.connector_code != connector_code
                    or current_source.connector_revision != request.connector_revision
                ):
                    raise CatalogValidationError("数据源与待测试的连接器不匹配。")
            if request.credentials is not None:
                credential_ref = self._credential_ref_from_input(
                    connector_code=connector_code,
                    connector_revision=request.connector_revision,
                    credential_ref=request.credential_ref,
                    credentials=request.credentials,
                )
            else:
                credential_value = request.credential_ref or (
                    None if current_source is None else current_source.credential_ref.value
                )
                if credential_value is None:
                    raise CatalogValidationError("测试新连接时必须提供 Token。")
                credential_ref = CredentialRef(credential_value)
            self._source_manager.validate_config(
                connector_code,
                request.connector_revision,
                request.config,
            )
        except (CredentialResolutionError, TypeError, ValueError) as exc:
            raise CatalogValidationError(str(exc)) from None
        with self._unit_of_work_factory() as unit_of_work:
            stream_definitions = tuple(
                item
                for item in unit_of_work.stream_definitions.list_active()
                if item.connector_code == connector_code
                and item.connector_revision == request.connector_revision
            )
        if not stream_definitions:
            raise CatalogValidationError("连接器没有可用于测试的来源 API。")
        timeout_seconds = request.config.get("timeout_seconds", 10)
        targets = tuple(
            SourceProbeTarget(
                source_id=str(uuid4()),
                source_stream_id=str(uuid4()),
                connector_code=connector_code,
                connector_revision=request.connector_revision,
                stream_definition=definition,
                credential_ref=credential_ref,
                source_config=request.config,
                quota_policy={},
                rate_limit_override={},
                timeout_override={"timeout_seconds": timeout_seconds},
            )
            for definition in stream_definitions
        )
        return SourceConnectionTestRead(
            connector_code=request.connector_code,
            connector_revision=request.connector_revision,
            results=self._source_health_service.test_connection(targets),
        )

    def set_source_enabled(
        self,
        source_id: str,
        request: SetSourceEnabledRequest,
        principal: CatalogPrincipal,
    ) -> SourceCatalogRead:
        self._require(principal, _SOURCE_WRITE_ROLES, "启用或禁用数据来源")
        result = self._source_manager.set_enabled(
            SetSourceEnabledCommand(
                source_id=source_id,
                expected_lock_version=request.expected_lock_version,
                enabled=request.enabled,
                actor=principal.subject,
            )
        )
        return SourceCatalogRead(
            source=result.source,
            allowed_actions=_source_actions(principal, result.source),
        )

    def _credential_ref_from_input(
        self,
        *,
        connector_code: ConnectorCode,
        connector_revision: int,
        credential_ref: str | None,
        credentials: Mapping[str, str] | None,
    ) -> CredentialRef:
        if credential_ref is not None and credentials is not None:
            raise CatalogValidationError("不能同时提交 Token 和旧凭证引用。")
        if credentials is None:
            if credential_ref is None:
                raise CatalogValidationError("请填写 Token。")
            return CredentialRef(credential_ref)
        if self._source_credential_protector is None:
            raise CatalogServiceUnavailableError("数据源 Token 加密服务尚未配置。")
        self._source_manager.validate_credentials(
            connector_code,
            connector_revision,
            credentials,
        )
        return self._source_credential_protector.protect(credentials)

    def list_source_streams(
        self,
        source_id: str,
        principal: CatalogPrincipal,
    ) -> tuple[SourceStreamCatalogRead, ...]:
        self._require(principal, _VIEW_ROLES, "查看来源数据流")
        source = self._source_manager.get(source_id)
        streams = self._source_manager.list_streams(source_id)
        stream_capabilities: dict[str, CapabilityCode] = {}
        with self._unit_of_work_factory() as unit_of_work:
            for stream in streams:
                definition = unit_of_work.stream_definitions.get_revision(
                    ConnectorCode(source.connector_code),
                    source.connector_revision,
                    StreamKey(stream.stream_key),
                    stream.stream_revision,
                )
                if definition is None or definition.id != stream.stream_definition_id:
                    raise CatalogServiceUnavailableError(
                        "SourceStream 引用的 StreamDefinition 不存在或已漂移。"
                    )
                stream_capabilities[stream.id] = definition.capability_code
            dependencies = (
                unit_of_work.materialization_definitions
                .list_asset_dependencies_for_stream_capabilities(
                    frozenset(stream_capabilities.values())
                )
            )
        actions = (
            ("view", "configure", "health_check")
            if principal.roles & _SOURCE_WRITE_ROLES
            else ("view",)
        )
        return tuple(
            SourceStreamCatalogRead(
                source_stream=item,
                allowed_actions=actions,
                dependent_asset_keys=tuple(
                    asset_key.value
                    for asset_key in dependencies.get(stream_capabilities[item.id], ())
                ),
            )
            for item in streams
        )

    def run_source_health_check(
        self,
        source_id: str,
        principal: CatalogPrincipal,
        *,
        source_stream_id: str | None = None,
    ) -> SourceHealthCheckBatchRead:
        self._require(principal, _SOURCE_WRITE_ROLES, "执行来源健康检查")
        source = self._source_manager.get(source_id)
        if not source.enabled:
            raise SourceProbeRejectedError("已禁用的数据源不能执行健康检查。")
        if self._source_health_service is None:
            raise CatalogServiceUnavailableError("数据来源探测网关尚未配置。")
        streams = self._source_manager.list_streams(source_id)
        targets = tuple(
            item
            for item in streams
            if item.enabled and (source_stream_id is None or item.id == source_stream_id)
        )
        if source_stream_id is not None and not any(
            item.id == source_stream_id for item in streams
        ):
            raise CatalogNotFoundError("SourceStream 不属于指定 Source。")
        if not targets:
            raise CatalogValidationError("指定 Source 没有可探测的已启用 SourceStream。")
        return SourceHealthCheckBatchRead(
            source_id=source_id,
            results=tuple(
                self._source_health_service.probe(item.id).health_check for item in targets
            ),
        )

    @staticmethod
    def _require(
        principal: CatalogPrincipal,
        roles: frozenset[str],
        action: str,
    ) -> None:
        if not principal.roles & roles:
            raise CatalogPermissionDeniedError(f"当前主体无权{action}。")


def _asset_key(value: str) -> AssetKey:
    try:
        return AssetKey(value)
    except (TypeError, ValueError) as exc:
        raise CatalogValidationError(str(exc)) from None


def _normalized_search(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    if not normalized:
        raise CatalogValidationError("search 不能为空字符串。")
    if len(normalized) > 160:
        raise CatalogValidationError("search 长度不能超过 160。")
    return normalized


def _validate_filter(
    value: str | None,
    allowed: frozenset[str],
    *,
    field: str,
) -> None:
    if value is not None and value not in allowed:
        raise CatalogValidationError(f"{field} 必须是以下值之一：{', '.join(sorted(allowed))}。")


def _filter_hash(value: object) -> str:
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    canonical = json.dumps(
        to_canonical_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def _encode_cursor(*, resource: str, filter_hash: str, after: str) -> str:
    payload = json.dumps(
        {"v": 1, "resource": resource, "filter": filter_hash, "after": after},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def _decode_cursor(
    value: str,
    *,
    resource: str,
    filter_hash: str,
) -> str:
    try:
        padded = value + "=" * (-len(value) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode())
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        raise CatalogCursorError("cursor 格式无效。") from None
    if (
        not isinstance(payload, dict)
        or payload.get("v") != 1
        or payload.get("resource") != resource
        or payload.get("filter") != filter_hash
        or not isinstance(payload.get("after"), str)
    ):
        raise CatalogCursorError("cursor 与当前资源或筛选条件不匹配。")
    after = payload["after"]
    assert isinstance(after, str)
    return after


def _page_by_key[T](
    items: tuple[T, ...],
    *,
    page: CatalogPageRequest,
    resource: str,
    filter_value: object,
    key: Callable[[T], str],
    reverse: bool = False,
) -> CatalogPage[T]:
    ordered = tuple(sorted(items, key=key, reverse=reverse))
    fingerprint = _filter_hash(filter_value)
    start = 0
    if page.cursor is not None:
        after = _decode_cursor(
            page.cursor,
            resource=resource,
            filter_hash=fingerprint,
        )
        start = next(
            (index + 1 for index, item in enumerate(ordered) if key(item) == after),
            -1,
        )
        if start < 0:
            raise CatalogCursorError("cursor 指向的目录位置已不存在。")
    selected = ordered[start : start + page.limit]
    has_more = start + page.limit < len(ordered)
    next_cursor = (
        _encode_cursor(
            resource=resource,
            filter_hash=fingerprint,
            after=key(selected[-1]),
        )
        if selected and has_more
        else None
    )
    return CatalogPage(items=selected, total=len(ordered), next_cursor=next_cursor)


def _json_mapping(value: Mapping[str, object]) -> Mapping[str, object]:
    converted = to_canonical_value(value)
    assert isinstance(converted, dict)
    return converted


def _asset_read(asset: DataAsset, principal: CatalogPrincipal) -> AssetCatalogRead:
    actions = [
        "view",
        "view_contracts",
        "view_materialization_definitions",
        "view_materializations",
        "evaluate_fitness",
    ]
    if principal.roles & _RUN_ROLES:
        actions.append("create_run")
    return AssetCatalogRead(
        id=asset.id,
        asset_key=asset.asset_key.value,
        name=asset.name,
        description=asset.description,
        domain=asset.domain,
        owner=asset.owner,
        asset_kind=asset.asset_kind.value,
        data_layer=asset.data_layer.value,
        asset_subtype=asset.asset_subtype,
        classification=asset.classification.value,
        visibility=asset.visibility.value,
        lifecycle_status=asset.status.value,
        created_at=asset.created_at,
        allowed_actions=tuple(actions),
    )


def _contract_read(contract: DataContract) -> DataContractCatalogRead:
    return DataContractCatalogRead(
        id=contract.id,
        data_asset_id=contract.data_asset_id,
        version=int(contract.version),
        lifecycle_status=contract.status.value,
        schema_definition=_json_mapping(contract.schema_definition),
        primary_key=contract.primary_key,
        entity_keys=contract.entity_keys,
        grain=_json_mapping(contract.grain),
        partition_spec=_json_mapping(contract.partition_spec),
        sort_spec=_json_mapping(contract.sort_spec),
        effective_time_field=contract.effective_time_field,
        known_time_field=contract.known_time_field,
        ingested_time_field=contract.ingested_time_field,
        timezone=contract.timezone,
        frequency=contract.frequency,
        currency_semantics=_json_mapping(contract.currency_semantics),
        normalization_semantics=_json_mapping(contract.normalization_semantics),
        contract_constraints=_json_mapping(contract.contract_constraints),
        freshness_policy=_json_mapping(contract.freshness_policy),
        retention_policy=_json_mapping(contract.retention_policy),
        storage_policy=_json_mapping(contract.storage_policy),
        preview_policy=_json_mapping(contract.preview_policy),
        access_policy=_json_mapping(contract.access_policy),
        default_quality_policy_version_id=contract.default_quality_policy_version_id,
        compatibility=(None if contract.compatibility is None else contract.compatibility.value),
        created_by=contract.created_by,
        published_at=contract.published_at,
        created_at=contract.created_at,
        schema_hash=None if contract.schema_hash is None else contract.schema_hash.value,
        definition_hash=(
            None if contract.definition_hash is None else contract.definition_hash.value
        ),
    )


def _materialization_read(
    definition: MaterializationDefinition,
) -> MaterializationDefinitionCatalogRead:
    return MaterializationDefinitionCatalogRead(
        id=definition.id,
        data_contract_id=definition.data_contract_id,
        code=definition.code.value,
        version=definition.version,
        lifecycle_status=definition.status.value,
        materialization_kind=definition.materialization_kind.value,
        transform_ref=definition.transform_ref.value,
        transform_version=definition.transform_version,
        code_hash=definition.code_hash.value,
        parameter_schema=_json_mapping(definition.parameter_schema),
        default_parameters=_json_mapping(definition.default_parameters),
        output_schema_hash=definition.output_schema_hash.value,
        resource_policy=definition.resource_policy.to_canonical_value(),
        partition_planner_ref=definition.partition_planner_ref.value,
        asset_check_codes=tuple(item.value for item in definition.asset_check_codes),
        deterministic=definition.deterministic,
        inputs=tuple(
            MaterializationInputCatalogRead(
                input_name=item.input_name,
                sequence=item.sequence,
                input_kind=item.input_kind.value,
                stream_capability_code=(
                    None
                    if item.stream_capability_code is None
                    else item.stream_capability_code.value
                ),
                upstream_asset_key=(
                    None if item.upstream_asset_key is None else item.upstream_asset_key.value
                ),
                required=item.required,
                join_role=item.join_role.value,
                request_mapping=_json_mapping(item.request_mapping),
                selection_policy=_json_mapping(item.selection_policy),
                required_schema_hash=item.required_schema_hash.value,
                allow_empty=item.allow_empty,
                completeness_rule=_json_mapping(item.completeness_rule),
            )
            for item in definition.inputs
        ),
        created_by=definition.created_by,
        created_at=definition.created_at,
        activated_at=definition.activated_at,
        definition_hash=(
            None if definition.definition_hash is None else definition.definition_hash.value
        ),
    )


def _asset_materialization_read(
    materialization: AssetMaterialization,
) -> AssetMaterializationCatalogRead:
    coverage = (
        None if materialization.coverage is None else to_canonical_value(materialization.coverage)
    )
    assert coverage is None or isinstance(coverage, dict)
    return AssetMaterializationCatalogRead(
        id=materialization.id,
        run_id=materialization.run_id,
        data_asset_id=materialization.data_asset_id,
        data_contract_id=materialization.data_contract_id,
        quality_policy_version_id=materialization.quality_policy_version_id,
        materialization_definition_id=materialization.materialization_definition_id,
        status=materialization.status.value,
        coverage=coverage,
        partition_manifest_hash=(
            None
            if materialization.partition_manifest_hash is None
            else materialization.partition_manifest_hash.value
        ),
        row_count=materialization.row_count,
        byte_count=materialization.byte_count,
        file_count=materialization.file_count,
        schema_hash=(
            None if materialization.schema_hash is None else materialization.schema_hash.value
        ),
        input_hash=(
            None if materialization.input_hash is None else materialization.input_hash.value
        ),
        final_check_summary=_json_mapping(materialization.final_check_summary),
        created_at=materialization.created_at,
        finalized_at=materialization.finalized_at,
        lock_version=materialization.lock_version,
    )


def _stream_definition_read(
    stream: StreamDefinition,
    presentation: SourceApiPresentation | None = None,
) -> StreamDefinitionCatalogRead:
    return StreamDefinitionCatalogRead(
        id=stream.id,
        stream_key=stream.stream_key.value,
        revision=stream.revision,
        display_name=(
            presentation.display_name if presentation is not None else stream.stream_key.value
        ),
        description=(
            presentation.description
            if presentation is not None
            else "平台本地已实现的来源 API。"
        ),
        documentation_url=(presentation.documentation_url if presentation is not None else None),
        capability_code=stream.capability_code.value,
        response_schema_hash=stream.response_schema_hash.value,
        pagination_mode=stream.pagination_mode.value,
        page_limit=stream.page_limit,
        supports_incremental=stream.supports_incremental,
        supports_backfill=stream.supports_backfill,
        lifecycle_status=stream.status.value,
    )


def _source_api_group_reads(
    presentation: SourceConnectorPresentation,
    connector_code: str,
) -> tuple[SourceApiGroupCatalogRead, ...]:
    groups: list[SourceApiGroupCatalogRead] = []
    for group in presentation.api_groups:
        apis = tuple(
            SourceApiCatalogRead(
                api_name=api_name,
                display_name=api.display_name,
                description=api.description,
                documentation_url=api.documentation_url,
                category_path=api.category_path,
                parameters=tuple(
                    SourceApiParameterCatalogRead(
                        name=parameter.name,
                        type=parameter.type,
                        description=parameter.description,
                    )
                    for parameter in api.parameters
                ),
                referenced_by=tuple(
                    SourceApiStandardDataReferenceCatalogRead(
                        item_code=reference.item_code,
                        item_name=reference.item_name,
                    )
                    for reference in STANDARD_DATA_SOURCE_REFERENCES_BY_API.get(
                        (connector_code, api_name), ()
                    )
                ),
                source_replica_asset_keys=STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API.get(
                    (connector_code, api_name), ()
                ),
            )
            for api_name, api in group.apis.items()
            if (connector_code, api_name) in STANDARD_DATA_SOURCE_REFERENCES_BY_API
        )
        if not apis:
            continue
        groups.append(
            SourceApiGroupCatalogRead(
                code=group.code,
                title=group.title,
                documentation_url=group.documentation_url,
                apis=apis,
            )
        )
    return tuple(groups)


def _source_api_count(
    presentation: SourceConnectorPresentation | None,
    connector_code: str,
) -> int:
    if presentation is None:
        return 0
    return sum(
        1
        for group in presentation.api_groups
        for api_name in group.apis
        if (connector_code, api_name) in STANDARD_DATA_SOURCE_REFERENCES_BY_API
    )


def _credential_field_names(schema: Mapping[str, object]) -> tuple[str, ...]:
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return ()
    return tuple(sorted(key for key in properties if isinstance(key, str)))


def _source_read(source: Source) -> SourceRead:
    return SourceRead(
        id=source.id,
        connector_code=source.connector_code.value,
        connector_revision=source.connector_revision,
        source_key=source.source_key.value,
        name=source.name,
        environment=source.environment.value,
        credential_configured=True,
        config=_json_mapping(source.config),
        health_status=source.health_status.value,
        last_checked_at=source.last_checked_at,
        health_check_interval_seconds=source.health_check_interval_seconds,
        quota_policy=_json_mapping(source.quota_policy),
        compliance_policy=_json_mapping(source.compliance_policy),
        enabled=source.enabled,
        created_by=source.created_by,
        updated_by=source.updated_by,
        lock_version=source.lock_version,
    )


def _source_actions(principal: CatalogPrincipal, source: Source | SourceRead) -> tuple[str, ...]:
    actions = ["view", "view_streams"]
    if principal.roles & _SOURCE_WRITE_ROLES:
        actions.append("disable" if source.enabled else "enable")
        if source.enabled:
            actions.append("health_check")
    if principal.roles & _ADMIN_ROLES:
        actions.append("configure")
    return tuple(actions)


def _catalog_health(
    *,
    contract: DataContract | None,
    definitions: Sequence[MaterializationDefinition],
) -> AssetCatalogHealthRead:
    contract_healthy = contract is not None and bool(definitions)
    contract_facet = AssetHealthFacetRead(
        code="contract",
        status="healthy" if contract_healthy else "unhealthy",
        summary=(
            "存在 active 数据契约和物化定义。"
            if contract_healthy
            else "缺少 active 数据契约或物化定义。"
        ),
    )
    contextual = tuple(
        AssetHealthFacetRead(
            code=code,
            status="unknown",
            summary="需要 release channel 与查询 scope 才能计算。",
        )
        for code in (
            "availability",
            "freshness",
            "quality",
            "schema",
            "lineage",
            "reproducibility",
        )
    )
    return AssetCatalogHealthRead(
        status="unknown" if contract_healthy else "unhealthy",
        facets=(contract_facet, *contextual),
    )
