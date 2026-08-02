"""标准数据按需读取与数据库缓存。"""

from __future__ import annotations

import json
from calendar import monthrange
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from threading import Lock
from typing import Protocol
from zoneinfo import ZoneInfo

from app.application.data.credential_resolution import (
    CredentialResolutionError,
    SourceCredentialResolver,
    resolve_connector_credentials,
)
from app.application.data.source_packages import SourcePackageRegistry, SourcePackageRegistryError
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
from app.application.data.standard_data_filters import (
    StandardDataFilter,
    filter_standard_data_rows,
)
from app.application.data.standard_data_runtime import (
    StandardDataRequestError,
    StandardDataSourceUnavailableError,
    fetch_standard_package_payload_bundle,
)
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import ConnectorCode, Source, SourceConnector


@dataclass(frozen=True, slots=True)
class StandardDataCacheEntry:
    item_code: str
    scope_kind: str
    scope_identity: str
    range_start: datetime
    range_end: datetime
    fetched_at: datetime
    fresh_until: datetime
    source_id: str
    connector_code: str
    api_names: tuple[str, ...]
    converter_ref: str
    rows: tuple[dict[str, object], ...]


@dataclass(frozen=True, slots=True)
class StandardDataCacheRecord:
    cache_id: str
    item_code: str
    scope_kind: str
    scope_identity: str
    range_start: datetime
    range_end: datetime
    fetched_at: datetime
    fresh_until: datetime
    source_id: str
    connector_code: str
    api_names: tuple[str, ...]
    converter_ref: str
    row_count: int
    is_fresh: bool


@dataclass(frozen=True, slots=True)
class StandardDataCacheOverview:
    item_code: str
    entries: tuple[StandardDataCacheRecord, ...]
    total: int
    fresh_count: int
    expired_count: int
    row_count: int


class StandardDataCacheStore(Protocol):
    def get_fresh(
        self,
        *,
        item_code: str,
        scope_kind: str,
        scope_identity: str,
        range_start: datetime,
        range_end: datetime,
        converter_ref: str,
        now: datetime,
    ) -> StandardDataCacheEntry | None: ...

    def get(self, *, item_code: str, cache_id: str) -> StandardDataCacheEntry | None: ...

    def list(self, *, item_code: str, now: datetime) -> tuple[StandardDataCacheRecord, ...]: ...

    def delete(self, *, item_code: str, cache_id: str) -> bool: ...

    def delete_expired(self, *, item_code: str, now: datetime) -> int: ...

    def put(self, entry: StandardDataCacheEntry) -> None: ...


@dataclass(frozen=True, slots=True)
class CachedStandardDataResult:
    item_code: str
    cache_status: str
    cache_scope: str
    object_ids: tuple[str, ...]
    fetched_at: datetime
    fresh_until: datetime
    rows: tuple[dict[str, object], ...]
    row_count: int
    truncated: bool


def calculate_standard_data_fresh_until(
    policy: StandardDataExpirationPolicy,
    *,
    fetched_at: datetime,
) -> datetime:
    """按目录中的通用过期策略计算缓存有效截止时间。"""

    fetched_at_utc = fetched_at.astimezone(UTC)
    if policy.mode == "duration":
        if policy.duration_seconds is None or policy.duration_seconds <= 0:
            raise ValueError("固定时长过期策略缺少有效的 duration_seconds。")
        return fetched_at_utc + timedelta(seconds=policy.duration_seconds)

    if policy.cutoff_time is None or policy.timezone is None:
        raise ValueError("截止时间过期策略缺少 cutoff_time 或 timezone。")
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
        raise ValueError("无法计算下一个每日或每周缓存截止时间。")

    if policy.mode == "monthly_cutoff":
        if policy.day_of_month is None or not 1 <= policy.day_of_month <= 31:
            raise ValueError("每月截止过期策略缺少有效的 day_of_month。")
        year, month = local_now.year, local_now.month
        for _ in range(2):
            candidate_date = date(
                year,
                month,
                min(policy.day_of_month, monthrange(year, month)[1]),
            )
            candidate = datetime.combine(candidate_date, cutoff, tzinfo=timezone)
            if candidate > local_now:
                return candidate.astimezone(UTC)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        raise ValueError("无法计算下一个每月缓存截止时间。")

    raise ValueError(f"不支持的缓存过期策略：{policy.mode}。")


class CachedStandardDataService:
    """缓存优先；仅对缺失或过期对象调用固定来源包 API。"""

    def __init__(
        self,
        *,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        cache_store: StandardDataCacheStore,
        package_registry: SourcePackageRegistry,
        credential_resolver: SourceCredentialResolver,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._cache = cache_store
        self._packages = package_registry
        self._credentials = credential_resolver
        self._clock = clock or (lambda: datetime.now(UTC))
        self._catalog = StandardDataCatalog()
        self._locks_guard = Lock()
        self._locks: dict[str, Lock] = {}

    def list_cache(
        self,
        item_code: str,
        *,
        status: str = "all",
    ) -> StandardDataCacheOverview:
        item = self._cached_item(item_code)
        if status not in {"all", "fresh", "expired"}:
            raise StandardDataRequestError("status 必须是 all、fresh 或 expired。")
        now = self._clock().astimezone(UTC)
        all_entries = tuple(
            entry
            for entry in self._cache.list(item_code=item_code, now=now)
            if entry.converter_ref == item.converter_ref
        )
        entries = tuple(
            entry
            for entry in all_entries
            if status == "all"
            or (status == "fresh" and entry.is_fresh)
            or (status == "expired" and not entry.is_fresh)
        )
        return StandardDataCacheOverview(
            item_code=item_code,
            entries=entries,
            total=len(all_entries),
            fresh_count=sum(entry.is_fresh for entry in all_entries),
            expired_count=sum(not entry.is_fresh for entry in all_entries),
            row_count=sum(entry.row_count for entry in all_entries),
        )

    def refresh_cache_entry(
        self,
        item_code: str,
        cache_id: str,
        *,
        limit: int = 20_000,
    ) -> CachedStandardDataResult:
        self._cached_item(item_code)
        entry = self._cache.get(item_code=item_code, cache_id=cache_id)
        if entry is None:
            raise StandardDataRequestError("指定的缓存记录不存在或已经被清理。")
        object_ids = () if entry.scope_identity == "__global__" else (entry.scope_identity,)
        return self.read(
            item_code,
            object_ids=object_ids,
            start=entry.range_start,
            end=entry.range_end,
            refresh="force",
            limit=limit,
        )

    def delete_cache_entry(self, item_code: str, cache_id: str) -> bool:
        self._cached_item(item_code)
        return self._cache.delete(item_code=item_code, cache_id=cache_id)

    def delete_expired_cache(self, item_code: str) -> int:
        self._cached_item(item_code)
        return self._cache.delete_expired(
            item_code=item_code,
            now=self._clock().astimezone(UTC),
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
    ) -> CachedStandardDataResult:
        if start.tzinfo is None or end.tzinfo is None or start >= end:
            raise StandardDataRequestError("start 和 end 必须是带时区的有效时间范围。")
        if refresh not in {"if_stale", "force", "cache_only"}:
            raise StandardDataRequestError("refresh 必须是 if_stale、force 或 cache_only。")
        if not 1 <= limit <= 20_000:
            raise StandardDataRequestError("limit 必须在 1 到 20000 之间。")
        item = self._cached_item(item_code)
        policy = item.update_policy
        assert policy.cache_scope is not None and policy.expiration_policy is not None
        try:
            normalized_objects = tuple(
                dict.fromkeys(
                    _normalize_object_id(item, value.strip())
                    for value in object_ids
                    if value.strip()
                )
            )
        except StandardDataConversionError as error:
            raise StandardDataRequestError(str(error)) from None
        if len(normalized_objects) > 100:
            raise StandardDataRequestError("单次最多读取 100 个数据对象。")
        if policy.requires_object_ids and not normalized_objects:
            raise StandardDataRequestError(
                f"{item.name} 必须指定 object_ids；对象类型为 {policy.cache_scope}。"
            )
        scope_identities = normalized_objects or ("__global__",)
        now = self._clock().astimezone(UTC)
        start_utc = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)
        entries: list[StandardDataCacheEntry] = []
        hit_count = 0
        for scope_identity in scope_identities:
            entry = None
            if refresh != "force":
                entry = self._cache.get_fresh(
                    item_code=item.code,
                    scope_kind=policy.cache_scope,
                    scope_identity=scope_identity,
                    range_start=start_utc,
                    range_end=end_utc,
                    converter_ref=item.converter_ref,
                    now=now,
                )
            if entry is not None:
                hit_count += 1
                entries.append(entry)
                continue
            if refresh == "cache_only":
                raise StandardDataRequestError(
                    f"{item.name} 的 {scope_identity} 缓存不存在或已经过期。"
                )
            entries.append(
                self._refresh_one(
                    item,
                    scope_identity=scope_identity,
                    start=start_utc,
                    end=end_utc,
                    now=now,
                    allow_existing=refresh != "force",
                )
            )
        rows = tuple(
            row
            for entry in entries
            for row in _rows_in_range(item.code, entry.rows, start_utc, end_utc)
        )
        filtered_rows = filter_standard_data_rows(item, rows, filters)
        limited = filtered_rows[:limit]
        status = "hit" if hit_count == len(entries) else "refreshed"
        if 0 < hit_count < len(entries):
            status = "partial_hit"
        return CachedStandardDataResult(
            item_code=item.code,
            cache_status=status,
            cache_scope=policy.cache_scope,
            object_ids=normalized_objects,
            fetched_at=min(entry.fetched_at for entry in entries),
            fresh_until=min(entry.fresh_until for entry in entries),
            rows=limited,
            row_count=len(limited),
            truncated=len(filtered_rows) > limit,
        )

    def _cached_item(self, item_code: str) -> StandardDataItem:
        try:
            item = self._catalog.get_item(item_code)
        except StandardDataItemNotFoundError as error:
            raise StandardDataRequestError(str(error)) from None
        policy = item.update_policy
        if policy.storage_mode != "persisted" or policy.trigger != "on_request_cached":
            raise StandardDataRequestError("该标准数据不使用数据库按需缓存。")
        if policy.cache_scope is None or policy.expiration_policy is None:
            raise StandardDataRequestError("该标准数据缺少缓存策略。")
        return item

    def _refresh_one(
        self,
        item: StandardDataItem,
        *,
        scope_identity: str,
        start: datetime,
        end: datetime,
        now: datetime,
        allow_existing: bool,
    ) -> StandardDataCacheEntry:
        lock_key = f"{item.code}:{scope_identity}:{start.isoformat()}:{end.isoformat()}"
        with self._locks_guard:
            lock = self._locks.setdefault(lock_key, Lock())
        with lock:
            if allow_existing:
                cached = self._cache.get_fresh(
                    item_code=item.code,
                    scope_kind=item.update_policy.cache_scope or "global",
                    scope_identity=scope_identity,
                    range_start=start,
                    range_end=end,
                    converter_ref=item.converter_ref,
                    now=now,
                )
                if cached is not None:
                    return cached
            source, definition = self._select_primary_source(item)
            connector_code = source.connector_code
            try:
                credentials = resolve_connector_credentials(
                    definition,
                    self._credentials,
                    source.credential_ref,
                )
                client = self._packages.open_client(connector_code, credentials)
                body, _ = fetch_standard_package_payload_bundle(
                    item,
                    connector_code=connector_code.value,
                    client=client,
                    start=start,
                    end=end,
                    fetched_at=now,
                    object_ids=(() if scope_identity == "__global__" else (scope_identity,)),
                )
                document = json.loads(body)
                payloads = document["payloads"]
                security_codes = _security_code_mapping(payloads, scope_identity)
                converted = convert_standard_data(
                    item.code,
                    payloads,
                    fetched_at=now,
                    security_code_by_alias=security_codes,
                )
            except StandardDataSourceUnavailableError:
                raise
            except CredentialResolutionError as error:
                raise StandardDataSourceUnavailableError(
                    "外部数据源凭证无法读取。",
                    item_code=item.code,
                    stage="resolve_credentials",
                    connector_code=connector_code.value,
                    original_error=error,
                ) from error
            except SourcePackageRegistryError as error:
                raise StandardDataSourceUnavailableError(
                    str(error),
                    item_code=item.code,
                    stage="open_source_client",
                    connector_code=connector_code.value,
                    original_error=error,
                ) from error
            except StandardDataConversionError as error:
                raise StandardDataSourceUnavailableError(
                    f"外部数据结构无法转换为标准数据：{error}",
                    item_code=item.code,
                    stage="convert",
                    connector_code=connector_code.value,
                    original_error=error,
                ) from error
            except Exception as error:
                raise StandardDataSourceUnavailableError(
                    f"外部数据源调用失败（{type(error).__name__}）。",
                    item_code=item.code,
                    stage="refresh_cache",
                    connector_code=connector_code.value,
                    original_error=error,
                ) from error
            expiration_policy = item.update_policy.expiration_policy
            assert expiration_policy is not None and item.update_policy.cache_scope is not None
            entry = StandardDataCacheEntry(
                item_code=item.code,
                scope_kind=item.update_policy.cache_scope,
                scope_identity=scope_identity,
                range_start=start,
                range_end=end,
                fetched_at=now,
                fresh_until=calculate_standard_data_fresh_until(
                    expiration_policy,
                    fetched_at=now,
                ),
                source_id=source.id,
                connector_code=connector_code.value,
                api_names=tuple(
                    binding.api_name
                    for binding in item.sources
                    if binding.connector_code == connector_code.value
                ),
                converter_ref=item.converter_ref,
                rows=tuple(_json_row(row) for row in converted),
            )
            self._cache.put(entry)
            return entry

    def _select_primary_source(self, item: StandardDataItem) -> tuple[Source, SourceConnector]:
        primary = next(binding for binding in item.sources if binding.role == "primary")
        connector_code = ConnectorCode(primary.connector_code)
        with self._uow_factory() as unit_of_work:
            sources = tuple(
                source
                for source in unit_of_work.sources.list_by_connector(connector_code)
                if not source.is_retired
            )
            definitions = tuple(unit_of_work.source_connectors.list_revisions(connector_code))
        if not sources:
            raise StandardDataSourceUnavailableError(
                f"尚未配置可用的 {primary.package_name} 外部数据源。",
                item_code=item.code,
                stage="select_source",
                connector_code=primary.connector_code,
            )
        source = sorted(
            sources,
            key=lambda candidate: (
                candidate.health_status.value != "healthy",
                -(candidate.last_checked_at.timestamp() if candidate.last_checked_at else 0),
                candidate.source_key.value,
            ),
        )[0]
        definition = next(
            (value for value in definitions if value.revision == source.connector_revision),
            None,
        )
        if definition is None:
            raise StandardDataSourceUnavailableError(
                "外部数据源的连接器定义不存在。",
                item_code=item.code,
                stage="select_source",
                connector_code=connector_code.value,
            )
        return source, definition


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
    if item.update_policy.cache_scope == "index":
        return standard_index_code(value)
    if parameter == "ts_code":
        return standard_security_code(value)
    return value


def _json_row(row: Mapping[str, object]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in row.items():
        if isinstance(value, datetime):
            result[name] = value.astimezone(UTC).isoformat()
        elif hasattr(value, "isoformat"):
            result[name] = value.isoformat()
        else:
            result[name] = value
    return result


def _rows_in_range(
    item_code: str,
    rows: Sequence[dict[str, object]],
    start: datetime,
    end: datetime,
) -> tuple[dict[str, object], ...]:
    field = STANDARD_DATA_TIME_FIELDS[item_code]
    selected = []
    for row in rows:
        value = row.get(field)
        if value is None:
            continue
        try:
            observed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            observed = datetime.fromisoformat(f"{value}T00:00:00+00:00")
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        if start <= observed.astimezone(UTC) < end:
            selected.append(row)
    return tuple(selected)


__all__ = (
    "CachedStandardDataResult",
    "CachedStandardDataService",
    "StandardDataCacheEntry",
    "StandardDataCacheOverview",
    "StandardDataCacheRecord",
    "StandardDataCacheStore",
)
