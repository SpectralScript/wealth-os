"""L2 标准数据按需物化：L2 查缺、L1 查缺、Parquet 与不可变 Snapshot。"""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from threading import Lock
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from app.application.data.credential_resolution import (
    CredentialResolutionError,
    SourceCredentialResolver,
    resolve_connector_credentials,
)
from app.application.data.fixed_partition_planning import plan_fixed_partitions
from app.application.data.source_packages import SourcePackageRegistry, SourcePackageRegistryError
from app.application.data.source_replica_catalog import source_replica_api_contract
from app.application.data.standard_data_catalog import (
    STANDARD_DATA_TIME_FIELDS,
    StandardDataCatalog,
    StandardDataExpirationPolicy,
    StandardDataItem,
    StandardDataItemNotFoundError,
)
from app.application.data.standard_data_converters import (
    StandardDataConversionError,
    convert_standard_data,
    standard_exchange_code,
    standard_index_code,
    standard_security_code,
)
from app.application.data.standard_data_coverage import merge_standard_data_rows
from app.application.data.standard_data_filters import StandardDataFilter, filter_standard_data_rows
from app.application.data.standard_data_runtime import (
    StandardDataRequestError,
    StandardDataSourceUnavailableError,
    fetch_standard_package_payloads,
    standard_package_request_plans,
)
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import (
    ConnectorCode,
    ContentHash,
    Source,
    SourceConnector,
    TimeRange,
    stable_hash,
)

_EMPTY_PARTITION_TTL = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class SourceReplicaPartition:
    partition_id: str
    asset_key: str
    source_id: str
    connector_code: str
    api_name: str
    scope_identity: str
    partition_key: str
    request_hash: ContentHash
    primary_key: tuple[str, ...]
    range_start: datetime
    range_end: datetime
    fetched_at: datetime
    fresh_until: datetime
    object_uri: str | None
    object_hash: ContentHash | None
    byte_size: int
    row_count: int


@dataclass(frozen=True, slots=True)
class StandardDataPartition:
    partition_id: str
    item_code: str
    scope_kind: str
    scope_identity: str
    partition_key: str
    input_hash: ContentHash
    converter_ref: str
    primary_key: tuple[str, ...]
    range_start: datetime
    range_end: datetime
    materialized_at: datetime
    fresh_until: datetime
    object_uri: str | None
    object_hash: ContentHash | None
    byte_size: int
    row_count: int
    source_partition_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StandardDataSnapshot:
    snapshot_id: str
    item_code: str
    manifest_hash: ContentHash
    manifest_uri: str
    partition_ids: tuple[str, ...]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class StandardDataMaterializationResult:
    item_code: str
    materialization_status: Literal["reused", "partial_materialized", "materialized"]
    storage_scope: str
    object_ids: tuple[str, ...]
    snapshot_id: str
    snapshot_hash: str
    partition_ids: tuple[str, ...]
    materialized_at: datetime
    fresh_until: datetime
    partition_row_count: int
    range_row_count: int
    matched_row_count: int
    empty_reason: Literal[
        "materialized_partitions_empty",
        "no_rows_in_range",
        "filters_excluded_all",
    ] | None
    rows: tuple[dict[str, object], ...]
    row_count: int
    truncated: bool


@dataclass(frozen=True, slots=True)
class StandardDataPartitionOverview:
    item_code: str
    entries: tuple[StandardDataPartition, ...]
    total: int
    fresh_count: int
    stale_count: int
    row_count: int


class LayeredDataPartitionStore(Protocol):
    def find_source_partition(
        self,
        *,
        connector_code: str,
        api_name: str,
        scope_identity: str,
        partition_key: str,
        request_hash: ContentHash,
        now: datetime,
    ) -> SourceReplicaPartition | None: ...

    def write_source_partition(
        self,
        partition: SourceReplicaPartition,
        rows: Sequence[Mapping[str, object]],
    ) -> SourceReplicaPartition: ...

    def read_source_partition(
        self,
        partition: SourceReplicaPartition,
    ) -> tuple[dict[str, object], ...]: ...

    def find_standard_partition(
        self,
        *,
        item_code: str,
        scope_identity: str,
        partition_key: str,
        input_hash: ContentHash,
        converter_ref: str,
        now: datetime,
    ) -> StandardDataPartition | None: ...

    def find_latest_standard_partition(
        self,
        *,
        item_code: str,
        scope_identity: str,
        partition_key: str,
    ) -> StandardDataPartition | None: ...

    def write_standard_partition(
        self,
        partition: StandardDataPartition,
        rows: Sequence[Mapping[str, object]],
        item: StandardDataItem,
    ) -> StandardDataPartition: ...

    def read_standard_partition(
        self,
        partition: StandardDataPartition,
    ) -> tuple[dict[str, object], ...]: ...

    def list_standard_partitions(
        self,
        *,
        item_code: str,
        now: datetime,
        status: Literal["all", "fresh", "stale"],
    ) -> tuple[StandardDataPartition, ...]: ...

    def create_snapshot(
        self,
        *,
        item_code: str,
        scope: Mapping[str, object],
        partitions: Sequence[StandardDataPartition],
        created_at: datetime,
    ) -> StandardDataSnapshot: ...


def calculate_standard_data_fresh_until(
    policy: StandardDataExpirationPolicy,
    *,
    fetched_at: datetime,
) -> datetime:
    fetched_at_utc = fetched_at.astimezone(UTC)
    if policy.mode == "duration":
        if policy.duration_seconds is None or policy.duration_seconds <= 0:
            raise ValueError("固定时长更新策略缺少有效的 duration_seconds。")
        return fetched_at_utc + timedelta(seconds=policy.duration_seconds)
    if policy.cutoff_time is None or policy.timezone is None:
        raise ValueError("截止时间更新策略缺少 cutoff_time 或 timezone。")
    hour, minute = (int(part) for part in policy.cutoff_time.split(":"))
    cutoff = time(hour=hour, minute=minute)
    timezone = ZoneInfo(policy.timezone)
    local_now = fetched_at_utc.astimezone(timezone)
    if policy.mode in {"daily_cutoff", "weekly_cutoff"}:
        allowed_weekdays = policy.weekdays or tuple(range(1, 8))
        for offset in range(8):
            candidate_date = local_now.date() + timedelta(days=offset)
            if candidate_date.isoweekday() not in allowed_weekdays:
                continue
            candidate = datetime.combine(candidate_date, cutoff, tzinfo=timezone)
            if candidate > local_now:
                return candidate.astimezone(UTC)
        raise ValueError("无法计算下一个每日或每周更新截止时间。")
    if policy.mode == "monthly_cutoff":
        if policy.day_of_month is None or not 1 <= policy.day_of_month <= 31:
            raise ValueError("每月截止策略缺少有效的 day_of_month。")
        year, month = local_now.year, local_now.month
        for _ in range(2):
            candidate_date = date(year, month, min(policy.day_of_month, monthrange(year, month)[1]))
            candidate = datetime.combine(candidate_date, cutoff, tzinfo=timezone)
            if candidate > local_now:
                return candidate.astimezone(UTC)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        raise ValueError("无法计算下一个每月更新截止时间。")
    raise ValueError(f"不支持的更新策略：{policy.mode}。")


class MaterializedStandardDataService:
    """正式 L2 读取入口；只有 L1 可访问外部来源包。"""

    def __init__(
        self,
        *,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        store: LayeredDataPartitionStore,
        package_registry: SourcePackageRegistry,
        credential_resolver: SourceCredentialResolver,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._store = store
        self._packages = package_registry
        self._credentials = credential_resolver
        self._clock = clock or (lambda: datetime.now(UTC))
        self._catalog = StandardDataCatalog()
        self._locks_guard = Lock()
        self._locks: dict[str, Lock] = {}

    def list_partitions(
        self,
        item_code: str,
        *,
        status: Literal["all", "fresh", "stale"] = "all",
    ) -> StandardDataPartitionOverview:
        self._persisted_item(item_code)
        now = self._clock().astimezone(UTC)
        entries = self._store.list_standard_partitions(
            item_code=item_code,
            now=now,
            status=status,
        )
        all_entries = self._store.list_standard_partitions(
            item_code=item_code,
            now=now,
            status="all",
        )
        return StandardDataPartitionOverview(
            item_code=item_code,
            entries=entries,
            total=len(all_entries),
            fresh_count=sum(entry.fresh_until > now for entry in all_entries),
            stale_count=sum(entry.fresh_until <= now for entry in all_entries),
            row_count=sum(entry.row_count for entry in all_entries),
        )

    def read(
        self,
        item_code: str,
        *,
        object_ids: Sequence[str],
        start: datetime,
        end: datetime,
        refresh: str,
        limit: int,
        filters: Sequence[StandardDataFilter] = (),
    ) -> StandardDataMaterializationResult:
        if start.tzinfo is None or end.tzinfo is None or start >= end:
            raise StandardDataRequestError("start 和 end 必须是带时区的有效时间范围。")
        if refresh not in {"if_missing_or_stale", "rematerialize", "stored_only"}:
            raise StandardDataRequestError(
                "refresh 必须是 if_missing_or_stale、rematerialize 或 stored_only。"
            )
        if not 1 <= limit <= 20_000:
            raise StandardDataRequestError("limit 必须在 1 到 20000 之间。")
        item = self._persisted_item(item_code)
        normalized_objects = self._normalize_objects(item, object_ids)
        if len(normalized_objects) > 100:
            raise StandardDataRequestError("单次最多读取 100 个数据对象。")
        if item.update_policy.requires_object_ids and not normalized_objects:
            raise StandardDataRequestError(f"{item.name} 必须指定 object_ids。")
        now = self._clock().astimezone(UTC)
        start_utc, end_utc = start.astimezone(UTC), end.astimezone(UTC)
        expiration = item.update_policy.expiration_policy
        assert expiration is not None
        strategy = item.storage_strategy
        assert strategy is not None
        scopes = normalized_objects or ("__global__",)
        entries: list[StandardDataPartition] = []
        reused_count = 0
        created_count = 0
        for scope_identity in scopes:
            lock_key = f"{item.code}:{scope_identity}"
            with self._locks_guard:
                lock = self._locks.setdefault(lock_key, Lock())
            with lock:
                for planned in plan_fixed_partitions(
                    TimeRange(start_utc, end_utc),
                    strategy.partition_granularity,
                    partition_timezone=strategy.partition_timezone,
                ):
                    entry, reused = self._ensure_l2_partition(
                        item,
                        scope_identity=scope_identity,
                        partition_key=planned.key,
                        start=planned.time_range.start,
                        end=planned.time_range.end,
                        now=now,
                        refresh=refresh,
                    )
                    entries.append(entry)
                    reused_count += int(reused)
                    created_count += int(not reused)
        fragments = tuple(
            (entry.materialized_at, self._store.read_standard_partition(entry)) for entry in entries
        )
        merged = merge_standard_data_rows(item, fragments)
        ranged = _rows_in_range(
            item,
            merged,
            start_utc,
            end_utc,
            timezone_name=strategy.partition_timezone,
        )
        filtered = filter_standard_data_rows(item, ranged, filters)
        snapshot = self._store.create_snapshot(
            item_code=item.code,
            scope={
                "object_ids": normalized_objects,
                "start": start_utc.isoformat(),
                "end": end_utc.isoformat(),
            },
            partitions=entries,
            created_at=now,
        )
        status: Literal["reused", "partial_materialized", "materialized"] = "materialized"
        if created_count == 0:
            status = "reused"
        elif reused_count:
            status = "partial_materialized"
        limited = filtered[:limit]
        partition_row_count = sum(entry.row_count for entry in entries)
        empty_reason: Literal[
            "materialized_partitions_empty",
            "no_rows_in_range",
            "filters_excluded_all",
        ] | None = None
        if not filtered:
            if partition_row_count == 0:
                empty_reason = "materialized_partitions_empty"
            elif not ranged:
                empty_reason = "no_rows_in_range"
            else:
                empty_reason = "filters_excluded_all"
        return StandardDataMaterializationResult(
            item_code=item.code,
            materialization_status=status,
            storage_scope=item.update_policy.storage_scope or "global",
            object_ids=normalized_objects,
            snapshot_id=snapshot.snapshot_id,
            snapshot_hash=str(snapshot.manifest_hash),
            partition_ids=tuple(entry.partition_id for entry in entries),
            materialized_at=min(entry.materialized_at for entry in entries),
            fresh_until=min(entry.fresh_until for entry in entries),
            partition_row_count=partition_row_count,
            range_row_count=len(ranged),
            matched_row_count=len(filtered),
            empty_reason=empty_reason,
            rows=limited,
            row_count=len(limited),
            truncated=len(filtered) > limit,
        )

    def _ensure_l2_partition(
        self,
        item: StandardDataItem,
        *,
        scope_identity: str,
        partition_key: str,
        start: datetime,
        end: datetime,
        now: datetime,
        refresh: str,
    ) -> tuple[StandardDataPartition, bool]:
        latest = None
        if refresh != "rematerialize":
            latest = self._store.find_latest_standard_partition(
                item_code=item.code,
                scope_identity=scope_identity,
                partition_key=partition_key,
            )
        if latest is not None:
            if refresh == "stored_only":
                return latest, True
            if latest.converter_ref == item.converter_ref and latest.fresh_until > now:
                return latest, True
            if self._has_disabled_fixed_source(item):
                # 禁用来源只阻止新的外部拉取；已有 L2 即使待更新也必须仍可读取。
                return latest, True
        elif refresh == "stored_only":
            raise StandardDataRequestError(
                f"{item.name} 的 {scope_identity}/{partition_key} 尚无已存储的 L2 分区。"
            )

        source_partitions, payloads = self._ensure_l1_inputs(
            item,
            scope_identity=scope_identity,
            partition_key=partition_key,
            start=start,
            end=end,
            now=now,
            refresh=refresh,
        )
        input_hash = stable_hash(
            tuple(
                (
                    entry.asset_key,
                    entry.request_hash,
                    entry.object_hash,
                    entry.row_count,
                )
                for entry in sorted(source_partitions, key=lambda value: value.asset_key)
            )
        )
        existing = None
        if refresh != "rematerialize":
            existing = self._store.find_standard_partition(
                item_code=item.code,
                scope_identity=scope_identity,
                partition_key=partition_key,
                input_hash=input_hash,
                converter_ref=item.converter_ref,
                now=now,
            )
        if existing is not None:
            return existing, True
        security_codes = _security_code_mapping(payloads, scope_identity)
        try:
            converted = convert_standard_data(
                item.code,
                payloads,
                fetched_at=now,
                security_code_by_alias=security_codes,
            )
        except StandardDataConversionError as error:
            raise StandardDataSourceUnavailableError(
                f"L1 来源副本无法转换为 L2 标准数据：{error}",
                item_code=item.code,
                stage="materialize_l2",
                original_error=error,
            ) from error
        rows = _deduplicate_rows(converted, item.primary_key, label=f"L2 {item.code}")
        strategy = item.storage_strategy
        assert strategy is not None
        expiration = item.update_policy.expiration_policy
        assert expiration is not None
        stored_rows = (
            rows
            if strategy.coverage_mode == "snapshot"
            else _rows_in_range(
                item,
                rows,
                start,
                end,
                timezone_name=strategy.partition_timezone,
            )
        )
        fresh_until = calculate_standard_data_fresh_until(expiration, fetched_at=now)
        if not stored_rows:
            fresh_until = min(fresh_until, now + _EMPTY_PARTITION_TTL)
        candidate = StandardDataPartition(
            partition_id="pending",
            item_code=item.code,
            scope_kind=item.update_policy.storage_scope or "global",
            scope_identity=scope_identity,
            partition_key=partition_key,
            input_hash=input_hash,
            converter_ref=item.converter_ref,
            primary_key=item.primary_key,
            range_start=start,
            range_end=end,
            materialized_at=now,
            fresh_until=fresh_until,
            object_uri=None,
            object_hash=None,
            byte_size=0,
            row_count=len(stored_rows),
            source_partition_ids=tuple(entry.partition_id for entry in source_partitions),
        )
        return self._store.write_standard_partition(candidate, stored_rows, item), False

    def _ensure_l1_inputs(
        self,
        item: StandardDataItem,
        *,
        scope_identity: str,
        partition_key: str,
        start: datetime,
        end: datetime,
        now: datetime,
        refresh: str,
    ) -> tuple[tuple[SourceReplicaPartition, ...], dict[str, list[dict[str, object]]]]:
        result: list[SourceReplicaPartition] = []
        payloads: dict[str, list[dict[str, object]]] = {}
        for connector_code in dict.fromkeys(binding.connector_code for binding in item.sources):
            source, definition = self._configured_source(item, connector_code)
            api_names = tuple(
                binding.api_name
                for binding in item.sources
                if binding.connector_code == connector_code
            )
            object_ids = () if scope_identity == "__global__" else (scope_identity,)
            strategy = item.storage_strategy
            assert strategy is not None
            partition_timezone = ZoneInfo(strategy.partition_timezone)
            plans = standard_package_request_plans(
                item,
                connector_code=connector_code,
                start=start.astimezone(partition_timezone),
                end=end.astimezone(partition_timezone),
                object_ids=object_ids,
            )
            plans_by_api = {
                api_name: tuple(parameters for name, parameters in plans if name == api_name)
                for api_name in api_names
            }
            existing_by_api: dict[str, SourceReplicaPartition] = {}
            missing: list[str] = []
            for api_name in api_names:
                request_hash = stable_hash(plans_by_api[api_name])
                existing = None
                if refresh != "rematerialize":
                    existing = self._store.find_source_partition(
                        connector_code=connector_code,
                        api_name=api_name,
                        scope_identity=scope_identity,
                        partition_key=partition_key,
                        request_hash=request_hash,
                        now=now,
                    )
                if existing is None:
                    missing.append(api_name)
                else:
                    existing_by_api[api_name] = existing
            if missing and refresh == "stored_only":
                raise StandardDataRequestError(
                    f"L1 来源副本缺少 {connector_code}.{'/'.join(missing)} "
                    f"的 {scope_identity}/{partition_key} 分区。"
                )
            fetched: dict[str, list[dict[str, object]]] = {}
            if missing:
                if not source.enabled:
                    raise StandardDataSourceUnavailableError(
                        f"{item.name} 的固定数据源 {connector_code} 已禁用，无法拉取新的 L1 数据。"
                        "已存储的标准数据仍可读取；需要补齐或刷新时请先启用该数据源。",
                        item_code=item.code,
                        stage="source_disabled",
                        connector_code=connector_code,
                    )
                try:
                    credentials = resolve_connector_credentials(
                        definition,
                        self._credentials,
                        source.credential_ref,
                    )
                    client = self._packages.open_client(ConnectorCode(connector_code), credentials)
                    fetched = fetch_standard_package_payloads(
                        item,
                        connector_code=connector_code,
                        client=client,
                        start=start.astimezone(partition_timezone),
                        end=end.astimezone(partition_timezone),
                        object_ids=object_ids,
                        api_names=missing,
                    )
                except StandardDataSourceUnavailableError:
                    raise
                except (CredentialResolutionError, SourcePackageRegistryError) as error:
                    raise StandardDataSourceUnavailableError(
                        "L1 来源副本无法连接外部数据源。",
                        item_code=item.code,
                        stage="materialize_l1",
                        connector_code=connector_code,
                        original_error=error,
                    ) from error
            for api_name in api_names:
                entry = existing_by_api.get(api_name)
                payload_key = f"{connector_code}.{api_name}"
                if entry is None:
                    contract = source_replica_api_contract(connector_code, api_name)
                    rows = _deduplicate_rows(
                        fetched.get(payload_key, ()),
                        contract.primary_key,
                        label=f"L1 {payload_key}",
                    )
                    expiration = item.update_policy.expiration_policy
                    assert expiration is not None
                    fresh_until = calculate_standard_data_fresh_until(expiration, fetched_at=now)
                    if not rows:
                        fresh_until = min(fresh_until, now + _EMPTY_PARTITION_TTL)
                    entry = self._store.write_source_partition(
                        SourceReplicaPartition(
                            partition_id="pending",
                            asset_key=contract.asset_key,
                            source_id=source.id,
                            connector_code=connector_code,
                            api_name=api_name,
                            scope_identity=scope_identity,
                            partition_key=partition_key,
                            request_hash=stable_hash(plans_by_api[api_name]),
                            primary_key=contract.primary_key,
                            range_start=start,
                            range_end=end,
                            fetched_at=now,
                            fresh_until=fresh_until,
                            object_uri=None,
                            object_hash=None,
                            byte_size=0,
                            row_count=len(rows),
                        ),
                        rows,
                    )
                result.append(entry)
                payloads[payload_key] = list(self._store.read_source_partition(entry))
        return tuple(result), payloads

    def _persisted_item(self, item_code: str) -> StandardDataItem:
        try:
            item = self._catalog.get_item(item_code)
        except StandardDataItemNotFoundError as error:
            raise StandardDataRequestError(str(error)) from None
        if item.update_policy.storage_mode != "persisted" or item.storage_strategy is None:
            raise StandardDataRequestError("该标准数据不是正式持久化 L2 数据项。")
        if item.update_policy.expiration_policy is None:
            raise StandardDataRequestError("该标准数据缺少更新策略。")
        return item

    @staticmethod
    def _normalize_objects(item: StandardDataItem, object_ids: Sequence[str]) -> tuple[str, ...]:
        try:
            return tuple(
                dict.fromkeys(
                    _normalize_object_id(item, value.strip())
                    for value in object_ids
                    if value.strip()
                )
            )
        except StandardDataConversionError as error:
            raise StandardDataRequestError(str(error)) from None

    def _configured_source(
        self,
        item: StandardDataItem,
        connector_code_value: str,
    ) -> tuple[Source, SourceConnector]:
        connector_code = ConnectorCode(connector_code_value)
        with self._uow_factory() as unit_of_work:
            sources = tuple(unit_of_work.sources.list_by_connector(connector_code))
            definitions = tuple(unit_of_work.source_connectors.list_revisions(connector_code))
        if not sources:
            raise StandardDataSourceUnavailableError(
                f"尚未配置固定的 {connector_code_value} 外部数据源。",
                item_code=item.code,
                stage="select_source",
                connector_code=connector_code_value,
            )
        if len(sources) != 1:
            raise StandardDataSourceUnavailableError(
                f"{connector_code_value} 存在多份数据源配置，违反固定单实例约束。",
                item_code=item.code,
                stage="select_source",
                connector_code=connector_code_value,
            )
        source = sources[0]
        definition = next(
            (value for value in definitions if value.revision == source.connector_revision),
            None,
        )
        if definition is None:
            raise StandardDataSourceUnavailableError(
                "外部数据源的连接器定义不存在。",
                item_code=item.code,
                stage="select_source",
                connector_code=connector_code_value,
            )
        return source, definition

    def _has_disabled_fixed_source(self, item: StandardDataItem) -> bool:
        connector_codes = tuple(dict.fromkeys(binding.connector_code for binding in item.sources))
        with self._uow_factory() as unit_of_work:
            for connector_code_value in connector_codes:
                sources = tuple(
                    unit_of_work.sources.list_by_connector(ConnectorCode(connector_code_value))
                )
                if len(sources) == 1 and not sources[0].enabled:
                    return True
        return False


def _deduplicate_rows(
    rows: Sequence[Mapping[str, object]],
    primary_key: Sequence[str],
    *,
    label: str,
) -> tuple[dict[str, object], ...]:
    indexed: dict[tuple[object, ...], dict[str, object]] = {}
    for row in rows:
        key = tuple(row.get(field) for field in primary_key)
        if any(value is None or value == "" for value in key):
            raise StandardDataSourceUnavailableError(
                f"{label} 的来源行缺少业务主键字段：{', '.join(primary_key)}。",
                stage="validate_primary_key",
            )
        indexed[key] = dict(row)
    return tuple(indexed[key] for key in sorted(indexed, key=lambda value: tuple(map(str, value))))


def _security_code_mapping(payloads: Mapping[str, object], requested: str) -> Mapping[str, str]:
    values = set()
    if requested != "__global__":
        values.add(requested)
    for payload in payloads.values():
        if not isinstance(payload, Sequence) or isinstance(payload, (str, bytes, bytearray)):
            continue
        for row in payload:
            if not isinstance(row, Mapping):
                continue
            for field in ("ts_code", "con_code", "symbol", "代码"):
                value = row.get(field)
                if isinstance(value, str) and value:
                    values.add(value)
    mapping: dict[str, str] = {}
    requested_with_suffix = requested if "." in requested else None
    for value in values:
        canonical = (
            requested_with_suffix
            if requested_with_suffix and value == requested.split(".")[0]
            else value
        )
        try:
            external_code = standard_security_code(canonical)
        except StandardDataConversionError:
            continue
        mapping[value.upper()] = external_code
        mapping[value.split(".")[0].upper()] = external_code
    return mapping


def _normalize_object_id(item: StandardDataItem, value: str) -> str:
    parameter = item.update_policy.object_id_parameter
    if parameter == "exchange":
        return standard_exchange_code(value)
    if item.update_policy.storage_scope == "index":
        return standard_index_code(value)
    if parameter == "ts_code":
        return standard_security_code(value)
    return value


def _rows_in_range(
    item: StandardDataItem,
    rows: Sequence[Mapping[str, object]],
    start: datetime,
    end: datetime,
    *,
    timezone_name: str,
) -> tuple[dict[str, object], ...]:
    field = STANDARD_DATA_TIME_FIELDS[item.code]
    timezone = ZoneInfo(timezone_name)
    requested_start = start.astimezone(timezone)
    requested_end = end.astimezone(timezone)
    interval_end_field = (
        "valid_to" if any(value.name == "valid_to" for value in item.fields) else None
    )
    selected: list[dict[str, object]] = []
    for row in rows:
        value = row.get(field)
        if value is None:
            continue
        observed = _standard_data_datetime(value, timezone)
        if interval_end_field is None:
            matches = requested_start <= observed < requested_end
        else:
            interval_end_value = row.get(interval_end_field)
            interval_end = (
                None
                if interval_end_value is None or interval_end_value == ""
                else _standard_data_datetime(interval_end_value, timezone) + timedelta(days=1)
            )
            matches = observed < requested_end and (
                interval_end is None or interval_end > requested_start
            )
        if matches:
            selected.append(dict(row))
    return tuple(selected)


def _standard_data_datetime(value: object, timezone: ZoneInfo) -> datetime:
    if isinstance(value, datetime):
        observed = value
    elif isinstance(value, date):
        observed = datetime.combine(value, time.min, tzinfo=timezone)
    else:
        try:
            observed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            observed = datetime.fromisoformat(f"{value}T00:00:00")
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone)
    return observed.astimezone(timezone)


__all__ = (
    "LayeredDataPartitionStore",
    "MaterializedStandardDataService",
    "SourceReplicaPartition",
    "StandardDataMaterializationResult",
    "StandardDataPartition",
    "StandardDataPartitionOverview",
    "StandardDataSnapshot",
    "calculate_standard_data_fresh_until",
)
