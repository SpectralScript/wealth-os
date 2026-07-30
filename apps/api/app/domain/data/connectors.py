"""SourceConnector 与 StreamDefinition 的不可变领域定义。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from uuid import UUID

from app.domain.data.canonical import ContentHash
from app.domain.data.configuration import freeze_json_object
from app.domain.data.identifiers import (
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    StreamKey,
)

_CONNECTOR_VERSION_PATTERN = re.compile(
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?"
)
_SECRET_NAME_FRAGMENTS = frozenset(
    {
        "api_key",
        "authorization",
        "credential",
        "password",
        "private_key",
        "secret",
        "token",
    }
)
_CREDENTIAL_VALUE_KEYWORDS = frozenset({"const", "default", "examples"})


class PublishedDefinitionStatus(StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


class PaginationMode(StrEnum):
    NONE = "none"
    OFFSET = "offset"
    PAGE = "page"
    CURSOR = "cursor"
    TOKEN = "token"
    TIME_WINDOW = "time_window"


def _validate_revision(value: int, *, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field} 必须在 1 到 2147483647 之间。")


def _validate_id(value: str, *, field: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field} 必须是规范 UUID。") from None


def _validate_connector_version(value: str) -> None:
    if not isinstance(value, str):
        raise TypeError("connector_version 必须是字符串。")
    if len(value) > 64 or _CONNECTOR_VERSION_PATTERN.fullmatch(value) is None:
        raise ValueError("connector_version 必须是长度不超过 64 的 SemVer。")


def _json_object(value: Mapping[str, object], *, field: str) -> Mapping[str, object]:
    return freeze_json_object(value, field=field)


def _property_names(schema: Mapping[str, object]) -> frozenset[str]:
    names: set[str] = set()

    def visit(value: object) -> None:
        if isinstance(value, Mapping):
            properties = value.get("properties")
            if properties is not None:
                if not isinstance(properties, Mapping):
                    raise ValueError("JSON Schema 的 properties 必须是 object。")
                for name, property_schema in properties.items():
                    if not isinstance(name, str):
                        raise TypeError("JSON Schema property name 必须是字符串。")
                    names.add(name.lower())
                    visit(property_schema)
            for key, item in value.items():
                if key != "properties":
                    visit(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                visit(item)

    visit(schema)
    return frozenset(names)


def _contains_keyword(value: object, keywords: frozenset[str]) -> bool:
    if isinstance(value, Mapping):
        return any(
            (isinstance(key, str) and key.lower() in keywords) or _contains_keyword(item, keywords)
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return any(_contains_keyword(item, keywords) for item in value)
    return False


def _validate_config_schema(schema: Mapping[str, object]) -> None:
    _validate_closed_object_schema(schema, field="config_schema")
    for name in _property_names(schema):
        if any(fragment in name for fragment in _SECRET_NAME_FRAGMENTS):
            raise ValueError("config_schema 只能声明非敏感配置，凭证必须放入 credential_schema。")


def _validate_credential_schema(schema: Mapping[str, object]) -> None:
    _validate_closed_object_schema(schema, field="credential_schema")
    _property_names(schema)
    if _contains_keyword(schema, _CREDENTIAL_VALUE_KEYWORDS):
        raise ValueError("credential_schema 只能声明凭证名称和类型，不能包含凭证值。")


def _validate_closed_object_schema(schema: Mapping[str, object], *, field: str) -> None:
    if schema.get("type") != "object" or not isinstance(schema.get("properties"), Mapping):
        raise ValueError(f"{field} 必须声明 object 类型及 properties。")
    if schema.get("additionalProperties") is not False:
        raise ValueError(f"{field} 必须设置 additionalProperties=false。")


def _validate_published_status(value: PublishedDefinitionStatus, *, field: str) -> None:
    if not isinstance(value, PublishedDefinitionStatus):
        raise TypeError(f"{field} 必须是 PublishedDefinitionStatus。")


@dataclass(frozen=True, slots=True)
class SourceConnector:
    """代码发布的一次 SourceConnector 修订。"""

    code: ConnectorCode
    revision: int
    implementation_ref: ConnectorImplementationRef
    connector_version: str
    capability_schema: Mapping[str, object]
    config_schema: Mapping[str, object]
    credential_schema: Mapping[str, object]
    status: PublishedDefinitionStatus = PublishedDefinitionStatus.ACTIVE

    def __post_init__(self) -> None:
        if not isinstance(self.code, ConnectorCode):
            raise TypeError("connector.code 必须是 ConnectorCode。")
        _validate_revision(self.revision, field="connector_revision")
        if not isinstance(self.implementation_ref, ConnectorImplementationRef):
            raise TypeError("connector.implementation_ref 必须是 ConnectorImplementationRef。")
        _validate_connector_version(self.connector_version)
        capability_schema = _json_object(
            self.capability_schema,
            field="capability_schema",
        )
        config_schema = _json_object(self.config_schema, field="config_schema")
        credential_schema = _json_object(
            self.credential_schema,
            field="credential_schema",
        )
        _validate_config_schema(config_schema)
        _validate_credential_schema(credential_schema)
        _validate_published_status(self.status, field="connector.status")
        object.__setattr__(self, "capability_schema", capability_schema)
        object.__setattr__(self, "config_schema", config_schema)
        object.__setattr__(self, "credential_schema", credential_schema)

    def deprecate(self) -> SourceConnector:
        if self.status is not PublishedDefinitionStatus.ACTIVE:
            raise ValueError("只有 active SourceConnector 修订可以进入 deprecated。")
        return replace(self, status=PublishedDefinitionStatus.DEPRECATED)

    def retire(self) -> SourceConnector:
        if self.status is not PublishedDefinitionStatus.DEPRECATED:
            raise ValueError("只有 deprecated SourceConnector 修订可以进入 retired。")
        return replace(self, status=PublishedDefinitionStatus.RETIRED)


@dataclass(frozen=True, slots=True)
class StreamDefinition:
    """随 Connector 发布的一次原始记录流契约修订。"""

    id: str
    connector_code: ConnectorCode
    connector_revision: int
    stream_key: StreamKey
    revision: int
    capability_code: CapabilityCode
    request_schema: Mapping[str, object]
    response_schema_hash: ContentHash
    pagination_mode: PaginationMode
    page_limit: int | None
    default_rate_limit_policy: Mapping[str, object]
    timeout_policy: Mapping[str, object]
    retry_policy: Mapping[str, object]
    supports_incremental: bool
    supports_backfill: bool
    license_scope: Mapping[str, object]
    retention_constraints: Mapping[str, object]
    status: PublishedDefinitionStatus = PublishedDefinitionStatus.ACTIVE

    def __post_init__(self) -> None:
        _validate_id(self.id, field="stream.id")
        if not isinstance(self.connector_code, ConnectorCode):
            raise TypeError("stream.connector_code 必须是 ConnectorCode。")
        _validate_revision(self.connector_revision, field="connector_revision")
        if not isinstance(self.stream_key, StreamKey):
            raise TypeError("stream.stream_key 必须是 StreamKey。")
        _validate_revision(self.revision, field="stream_revision")
        if not isinstance(self.capability_code, CapabilityCode):
            raise TypeError("stream.capability_code 必须是 CapabilityCode。")
        if not isinstance(self.response_schema_hash, ContentHash):
            raise TypeError("stream.response_schema_hash 必须是 ContentHash。")
        if not isinstance(self.pagination_mode, PaginationMode):
            raise TypeError("stream.pagination_mode 必须是 PaginationMode。")
        if self.page_limit is not None and (
            isinstance(self.page_limit, bool)
            or not isinstance(self.page_limit, int)
            or self.page_limit < 1
        ):
            raise ValueError("page_limit 必须为空或正整数。")
        if self.pagination_mode is PaginationMode.NONE and self.page_limit is not None:
            raise ValueError("pagination_mode=none 时不能设置 page_limit。")
        for field in ("supports_incremental", "supports_backfill"):
            if not isinstance(getattr(self, field), bool):
                raise TypeError(f"{field} 必须是 bool。")
        for field in (
            "request_schema",
            "default_rate_limit_policy",
            "timeout_policy",
            "retry_policy",
            "license_scope",
            "retention_constraints",
        ):
            object.__setattr__(
                self,
                field,
                _json_object(getattr(self, field), field=field),
            )
        _validate_published_status(self.status, field="stream.status")

    def deprecate(self) -> StreamDefinition:
        if self.status is not PublishedDefinitionStatus.ACTIVE:
            raise ValueError("只有 active StreamDefinition 修订可以进入 deprecated。")
        return replace(self, status=PublishedDefinitionStatus.DEPRECATED)

    def retire(self) -> StreamDefinition:
        if self.status is not PublishedDefinitionStatus.DEPRECATED:
            raise ValueError("只有 deprecated StreamDefinition 修订可以进入 retired。")
        return replace(self, status=PublishedDefinitionStatus.RETIRED)
