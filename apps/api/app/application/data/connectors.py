"""SourceConnector 数据面协议、受控注册表与安全值对象。"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from uuid import UUID

from app.domain.data import (
    ConnectorCode,
    ConnectorImplementationRef,
    ContentHash,
    PaginationMode,
    PublishedDefinitionStatus,
    RawRetentionClass,
    RunErrorCode,
    SourceConnector,
    StreamKey,
)
from app.domain.data.canonical import stable_hash
from app.domain.data.configuration import freeze_non_secret_json

_SAFE_CODE_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MEDIA_TYPE_PATTERN = re.compile(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+")
_ENCODING_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]*")
_SECRET_KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,127}")


class RawEnvelopeStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    EMPTY = "empty"
    FAILED = "failed"


class ConnectorContractError(RuntimeError):
    """Connector 违反稳定协议时暴露的安全错误。"""


class ConnectorRegistryError(ConnectorContractError):
    pass


class ConnectorNotRegisteredError(ConnectorRegistryError):
    pass


class ConnectorDefinitionMismatchError(ConnectorRegistryError):
    pass


@dataclass(frozen=True, slots=True, init=False)
class ConnectorCredentials:
    """仅供 Connector 调用期间读取的凭证；repr 和 str 永不暴露值。"""

    _values: Mapping[str, str] = field(repr=False, compare=False)

    def __init__(self, values: Mapping[str, str]) -> None:
        normalized: dict[str, str] = {}
        for key, value in values.items():
            if not isinstance(key, str) or _SECRET_KEY_PATTERN.fullmatch(key) is None:
                raise ValueError("credential key 必须是小写 snake_case。")
            if not isinstance(value, str) or not value:
                raise ValueError("credential value 必须是非空字符串。")
            normalized[key] = value
        object.__setattr__(self, "_values", MappingProxyType(normalized))

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._values))

    def require(self, key: str) -> str:
        try:
            return self._values[key]
        except KeyError:
            raise ConnectorContractError(f"缺少 Connector 凭证字段：{key}。") from None

    def optional(self, key: str) -> str | None:
        return self._values.get(key)

    def __repr__(self) -> str:
        return f"ConnectorCredentials(keys={self.keys!r}, values=<redacted>)"

    def __str__(self) -> str:
        return "<ConnectorCredentials redacted>"


@dataclass(frozen=True, slots=True)
class ConnectorRequest:
    request_id: str
    source_id: str
    source_stream_id: str
    connector_code: ConnectorCode
    connector_revision: int
    stream_key: StreamKey
    stream_revision: int
    parameters: Mapping[str, object] = field(repr=False)
    page_cursor: Mapping[str, object] = field(repr=False)
    expected_schema_hash: ContentHash
    config: Mapping[str, object] = field(repr=False)
    credentials: ConnectorCredentials = field(repr=False)
    deadline: datetime

    def __post_init__(self) -> None:
        for name in ("request_id", "source_id", "source_stream_id"):
            _validate_uuid(getattr(self, name), field_name=f"connector_request.{name}")
        if not isinstance(self.connector_code, ConnectorCode):
            raise TypeError("connector_request.connector_code 类型无效。")
        _validate_positive_int(self.connector_revision, field_name="connector_revision")
        if not isinstance(self.stream_key, StreamKey):
            raise TypeError("connector_request.stream_key 类型无效。")
        _validate_positive_int(self.stream_revision, field_name="stream_revision")
        if not isinstance(self.expected_schema_hash, ContentHash):
            raise TypeError("expected_schema_hash 必须是 ContentHash。")
        if not isinstance(self.credentials, ConnectorCredentials):
            raise TypeError("credentials 必须是 ConnectorCredentials。")
        _validate_aware(self.deadline, field_name="connector_request.deadline")
        for name in ("parameters", "page_cursor", "config"):
            object.__setattr__(
                self,
                name,
                freeze_non_secret_json(
                    getattr(self, name),
                    field=f"connector_request.{name}",
                ),
            )

    @property
    def fingerprint(self) -> ContentHash:
        return stable_hash(
            {
                "source_id": self.source_id,
                "source_stream_id": self.source_stream_id,
                "connector_code": self.connector_code,
                "connector_revision": self.connector_revision,
                "stream_key": self.stream_key,
                "stream_revision": self.stream_revision,
                "parameters": self.parameters,
                "page_cursor": self.page_cursor,
            }
        )


@dataclass(frozen=True, slots=True)
class PaginationEvidence:
    mode: PaginationMode
    request_cursor: Mapping[str, object]
    next_cursor: Mapping[str, object]
    page_number: int | None
    has_more: bool

    def __post_init__(self) -> None:
        if not isinstance(self.mode, PaginationMode):
            raise TypeError("pagination.mode 类型无效。")
        for name in ("request_cursor", "next_cursor"):
            object.__setattr__(
                self,
                name,
                freeze_non_secret_json(
                    getattr(self, name),
                    field=f"pagination.{name}",
                ),
            )
        if self.page_number is not None:
            _validate_positive_int(self.page_number, field_name="pagination.page_number")
        if not isinstance(self.has_more, bool):
            raise TypeError("pagination.has_more 必须是 bool。")
        if self.has_more != bool(self.next_cursor):
            raise ValueError("has_more 必须与 next_cursor 是否存在保持一致。")
        if self.mode is PaginationMode.NONE and (
            self.request_cursor or self.next_cursor or self.page_number is not None
        ):
            raise ValueError("pagination_mode=none 时不能包含游标或页号。")


@dataclass(frozen=True, slots=True)
class RateLimitEvidence:
    limit: int | None
    remaining: int | None
    reset_at: datetime | None
    retry_after_seconds: int | None
    scope: str | None

    def __post_init__(self) -> None:
        for name in ("limit", "remaining", "retry_after_seconds"):
            value = getattr(self, name)
            if value is not None:
                _validate_non_negative_int(value, field_name=f"rate_limit.{name}")
        if self.limit is not None and self.remaining is not None and self.remaining > self.limit:
            raise ValueError("rate_limit.remaining 不能大于 limit。")
        if self.reset_at is not None:
            _validate_aware(self.reset_at, field_name="rate_limit.reset_at")
        if self.scope is not None and (
            not self.scope
            or len(self.scope) > 64
            or _SAFE_CODE_PATTERN.fullmatch(self.scope) is None
        ):
            raise ValueError("rate_limit.scope 必须是稳定小写代码。")

    def to_safe_mapping(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "limit": self.limit,
                "remaining": self.remaining,
                "reset_at": self.reset_at.isoformat() if self.reset_at else None,
                "retry_after_seconds": self.retry_after_seconds,
                "scope": self.scope,
            }
        )


@dataclass(frozen=True, slots=True)
class QuotaEvidence:
    request_units: int
    row_units: int
    byte_units: int
    remaining: int | None
    reset_at: datetime | None

    def __post_init__(self) -> None:
        for name in ("request_units", "row_units", "byte_units"):
            _validate_non_negative_int(getattr(self, name), field_name=f"quota.{name}")
        if self.remaining is not None:
            _validate_non_negative_int(self.remaining, field_name="quota.remaining")
        if self.reset_at is not None:
            _validate_aware(self.reset_at, field_name="quota.reset_at")

    def to_safe_mapping(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "request_units": self.request_units,
                "row_units": self.row_units,
                "byte_units": self.byte_units,
                "remaining": self.remaining,
                "reset_at": self.reset_at.isoformat() if self.reset_at else None,
            }
        )


@dataclass(frozen=True, slots=True)
class SourceChecksum:
    algorithm: str
    value: str

    def __post_init__(self) -> None:
        if _SAFE_CODE_PATTERN.fullmatch(self.algorithm) is None:
            raise ValueError("checksum.algorithm 必须是稳定小写代码。")
        if (
            not isinstance(self.value, str)
            or not self.value
            or len(self.value) > 256
            or any(character.isspace() for character in self.value)
        ):
            raise ValueError("checksum.value 必须是不含空白的短校验值。")


@dataclass(frozen=True, slots=True)
class ConnectorFailure:
    error_code: RunErrorCode
    safe_code: str
    retryable: bool
    retry_after_seconds: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.error_code, RunErrorCode):
            raise TypeError("connector_failure.error_code 类型无效。")
        if _SAFE_CODE_PATTERN.fullmatch(self.safe_code) is None:
            raise ValueError("connector_failure.safe_code 必须是稳定小写代码。")
        if not isinstance(self.retryable, bool):
            raise TypeError("connector_failure.retryable 必须是 bool。")
        if self.retry_after_seconds is not None:
            _validate_non_negative_int(
                self.retry_after_seconds,
                field_name="connector_failure.retry_after_seconds",
            )


@dataclass(frozen=True, slots=True)
class RawEnvelope:
    """一次 Source 请求产生的单页或单文件原始交付。"""

    source_id: str
    source_stream_id: str
    request_fingerprint: ContentHash
    request_summary: Mapping[str, object]
    source_request_id: str | None
    pagination: PaginationEvidence
    requested_at: datetime
    responded_at: datetime
    acquired_at: datetime
    source_event_at: datetime | None
    protocol_status: str | None
    status: RawEnvelopeStatus
    media_type: str
    content_encoding: str
    compression: str | None
    row_count: int | None
    quota: QuotaEvidence
    rate_limit: RateLimitEvidence
    source_checksum: SourceChecksum | None
    schema_fingerprint: ContentHash | None
    connector_code: ConnectorCode
    connector_revision: int
    connector_version: str
    failure: ConnectorFailure | None
    body: Iterable[bytes] = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        for name in ("source_id", "source_stream_id"):
            _validate_uuid(getattr(self, name), field_name=f"raw_envelope.{name}")
        if not isinstance(self.request_fingerprint, ContentHash):
            raise TypeError("raw_envelope.request_fingerprint 类型无效。")
        object.__setattr__(
            self,
            "request_summary",
            freeze_non_secret_json(
                self.request_summary,
                field="raw_envelope.request_summary",
            ),
        )
        if self.source_request_id is not None and (
            not self.source_request_id
            or len(self.source_request_id) > 256
            or any(character.isspace() for character in self.source_request_id)
        ):
            raise ValueError("source_request_id 必须是不含空白的稳定引用。")
        if not isinstance(self.pagination, PaginationEvidence):
            raise TypeError("raw_envelope.pagination 类型无效。")
        for name in ("requested_at", "responded_at", "acquired_at"):
            _validate_aware(getattr(self, name), field_name=f"raw_envelope.{name}")
        if self.source_event_at is not None:
            _validate_aware(self.source_event_at, field_name="raw_envelope.source_event_at")
        if self.responded_at < self.requested_at or self.acquired_at < self.responded_at:
            raise ValueError("RawEnvelope 时间必须按 requested/responded/acquired 单调。")
        if self.protocol_status is not None and (
            not self.protocol_status
            or len(self.protocol_status) > 64
            or self.protocol_status != self.protocol_status.strip()
        ):
            raise ValueError("protocol_status 格式无效。")
        if not isinstance(self.status, RawEnvelopeStatus):
            raise TypeError("raw_envelope.status 类型无效。")
        if _MEDIA_TYPE_PATTERN.fullmatch(self.media_type) is None:
            raise ValueError("raw_envelope.media_type 必须是规范 media type。")
        if _ENCODING_PATTERN.fullmatch(self.content_encoding) is None:
            raise ValueError("raw_envelope.content_encoding 格式无效。")
        if self.compression is not None and _ENCODING_PATTERN.fullmatch(self.compression) is None:
            raise ValueError("raw_envelope.compression 格式无效。")
        if self.row_count is not None:
            _validate_non_negative_int(self.row_count, field_name="raw_envelope.row_count")
        if not isinstance(self.quota, QuotaEvidence):
            raise TypeError("raw_envelope.quota 类型无效。")
        if not isinstance(self.rate_limit, RateLimitEvidence):
            raise TypeError("raw_envelope.rate_limit 类型无效。")
        if self.source_checksum is not None and not isinstance(
            self.source_checksum,
            SourceChecksum,
        ):
            raise TypeError("raw_envelope.source_checksum 类型无效。")
        if self.schema_fingerprint is not None and not isinstance(
            self.schema_fingerprint,
            ContentHash,
        ):
            raise TypeError("raw_envelope.schema_fingerprint 类型无效。")
        if not isinstance(self.connector_code, ConnectorCode):
            raise TypeError("raw_envelope.connector_code 类型无效。")
        _validate_positive_int(self.connector_revision, field_name="connector_revision")
        if not isinstance(self.connector_version, str) or not self.connector_version:
            raise ValueError("connector_version 不能为空。")
        if self.failure is not None and not isinstance(self.failure, ConnectorFailure):
            raise TypeError("raw_envelope.failure 类型无效。")
        self._validate_outcome()

    def _validate_outcome(self) -> None:
        if self.status is RawEnvelopeStatus.COMPLETE:
            if self.failure is not None or self.row_count is None:
                raise ValueError("complete RawEnvelope 必须有 row_count 且不能有 failure。")
        elif self.status is RawEnvelopeStatus.EMPTY:
            if self.failure is not None or self.row_count != 0:
                raise ValueError("empty RawEnvelope 必须 row_count=0 且不能有 failure。")
        elif self.status is RawEnvelopeStatus.PARTIAL:
            if (
                self.failure is None
                or self.failure.error_code is not RunErrorCode.PARTIAL_RESPONSE
                or self.row_count is None
            ):
                raise ValueError("partial RawEnvelope 必须有行数和 PARTIAL_RESPONSE。")
        elif self.failure is None or self.row_count is not None:
            raise ValueError("failed RawEnvelope 必须有 failure 且 row_count 为空。")


@runtime_checkable
class SourceConnectorProtocol(Protocol):
    @property
    def connector_code(self) -> ConnectorCode: ...

    @property
    def connector_revision(self) -> int: ...

    @property
    def connector_version(self) -> str: ...

    def fetch(self, request: ConnectorRequest) -> RawEnvelope: ...


type ConnectorFactory = Callable[[], SourceConnectorProtocol]


class ConnectorRegistry:
    """显式注册实现工厂；禁止 import path、entry point 或运行时代码加载。"""

    def __init__(self) -> None:
        self._factories: dict[ConnectorImplementationRef, ConnectorFactory] = {}
        self._sealed = False

    def register(
        self,
        implementation_ref: ConnectorImplementationRef,
        factory: ConnectorFactory,
    ) -> None:
        if self._sealed:
            raise ConnectorRegistryError("ConnectorRegistry 已封存，不能继续注册。")
        if not isinstance(implementation_ref, ConnectorImplementationRef):
            raise TypeError("implementation_ref 类型无效。")
        if implementation_ref in self._factories:
            raise ConnectorRegistryError(f"Connector 实现已注册：{implementation_ref}。")
        self._factories[implementation_ref] = factory

    def seal(self) -> None:
        self._sealed = True

    def resolve(self, definition: SourceConnector) -> SourceConnectorProtocol:
        if definition.status is not PublishedDefinitionStatus.ACTIVE:
            raise ConnectorRegistryError("只有 active SourceConnector 定义可以执行。")
        try:
            factory = self._factories[definition.implementation_ref]
        except KeyError:
            raise ConnectorNotRegisteredError(
                f"Connector 实现未注册：{definition.implementation_ref}。"
            ) from None
        connector = factory()
        if not isinstance(connector, SourceConnectorProtocol):
            raise ConnectorDefinitionMismatchError("注册工厂未返回 SourceConnectorProtocol。")
        if (
            connector.connector_code != definition.code
            or connector.connector_revision != definition.revision
            or connector.connector_version != definition.connector_version
        ):
            raise ConnectorDefinitionMismatchError(
                "Connector 实现身份与已发布 SourceConnector 定义不一致。"
            )
        return connector

    @property
    def registered_refs(self) -> tuple[ConnectorImplementationRef, ...]:
        return tuple(sorted(self._factories, key=str))


def classify_connector_failure(
    *,
    protocol_status: int | None = None,
    timed_out: bool = False,
    partial: bool = False,
    schema_changed: bool = False,
    safe_code: str | None = None,
    retry_after_seconds: int | None = None,
) -> ConnectorFailure:
    """把传输/协议事实收敛到平台统一错误分类，不携带上游异常正文。"""

    if sum((timed_out, partial, schema_changed)) > 1:
        raise ValueError("错误分类信号不能互相冲突。")
    if partial:
        error_code = RunErrorCode.PARTIAL_RESPONSE
        retryable = True
        default_code = "partial_response"
    elif schema_changed:
        error_code = RunErrorCode.SOURCE_SCHEMA_CHANGED
        retryable = False
        default_code = "schema_changed"
    elif timed_out:
        error_code = RunErrorCode.SOURCE_UNAVAILABLE
        retryable = True
        default_code = "transport_timeout"
    elif protocol_status == 401:
        error_code = RunErrorCode.AUTHENTICATION_FAILED
        retryable = False
        default_code = "http_401"
    elif protocol_status == 403:
        error_code = RunErrorCode.PERMISSION_DENIED
        retryable = False
        default_code = "http_403"
    elif protocol_status == 429:
        error_code = RunErrorCode.RATE_LIMITED
        retryable = True
        default_code = "http_429"
    elif protocol_status is not None and 400 <= protocol_status < 500:
        error_code = RunErrorCode.INVALID_REQUEST
        retryable = False
        default_code = f"http_{protocol_status}"
    elif protocol_status is not None and 500 <= protocol_status < 600:
        error_code = RunErrorCode.SOURCE_UNAVAILABLE
        retryable = True
        default_code = f"http_{protocol_status}"
    else:
        error_code = RunErrorCode.SOURCE_UNAVAILABLE
        retryable = True
        default_code = "transport_failure"
    return ConnectorFailure(
        error_code=error_code,
        safe_code=safe_code or default_code,
        retryable=retryable,
        retry_after_seconds=retry_after_seconds,
    )


def raw_retention_class(value: Mapping[str, object]) -> RawRetentionClass:
    """从已发布 retention constraints 解析通用保留等级。"""

    candidate = value.get("retention_class", RawRetentionClass.STANDARD.value)
    if not isinstance(candidate, str):
        raise ConnectorContractError("retention_class 必须是字符串。")
    try:
        return RawRetentionClass(candidate)
    except ValueError:
        raise ConnectorContractError("retention_class 不受支持。") from None


def _validate_uuid(value: str, *, field_name: str) -> None:
    try:
        parsed = UUID(value)
    except (TypeError, ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field_name} 必须是规范 UUID。")


def _validate_positive_int(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field_name} 必须是正整数。")


def _validate_non_negative_int(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} 必须是非负整数。")


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
