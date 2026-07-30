"""显式注册的受控 JSON 数据集交付 Connector 基础设施。"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable

from app.application.data import (
    ConnectorFailure,
    ConnectorRequest,
    PaginationEvidence,
    QuotaEvidence,
    RateLimitEvidence,
    RawEnvelope,
    RawEnvelopeStatus,
    SourceChecksum,
)
from app.domain.data import (
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    ContentHash,
    PaginationMode,
    PublishedDefinitionStatus,
    RunErrorCode,
    SourceConnector,
    StreamDefinition,
    StreamKey,
    stable_hash,
)

_DELIVERY_REF_PATTERN = re.compile(r"[a-z0-9][a-z0-9._:/-]{0,255}")
_SHA256_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class ControlledJsonStreamSpec:
    connector_code: ConnectorCode
    connector_revision: int
    connector_version: str
    implementation_ref: ConnectorImplementationRef
    stream_id: str
    stream_key: StreamKey
    stream_revision: int
    capability_code: CapabilityCode
    fields: tuple[str, ...]
    max_delivery_bytes: int
    license_purposes: tuple[str, ...]
    retention_class: str = "audit"
    allow_empty: bool = False

    @property
    def schema_hash(self) -> ContentHash:
        return stable_hash(
            {
                "format": "controlled_json_rows_v1",
                "stream_key": self.stream_key,
                "fields": self.fields,
            }
        )


class ControlledJsonConnectorError(RuntimeError):
    pass


@runtime_checkable
class ControlledJsonDeliveryReader(Protocol):
    def read(self, delivery_ref: str, *, max_bytes: int) -> bytes: ...


class ControlledJsonDeliveryConnector:
    def __init__(
        self,
        *,
        spec: ControlledJsonStreamSpec,
        reader: ControlledJsonDeliveryReader,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(reader, ControlledJsonDeliveryReader):
            raise TypeError("reader 必须实现 ControlledJsonDeliveryReader。")
        self._spec = spec
        self._reader = reader
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def connector_code(self) -> ConnectorCode:
        return self._spec.connector_code

    @property
    def connector_revision(self) -> int:
        return self._spec.connector_revision

    @property
    def connector_version(self) -> str:
        return self._spec.connector_version

    def fetch(self, request: ConnectorRequest) -> RawEnvelope:
        self._validate_request(request)
        requested_at = self._now()
        parameters = dict(request.parameters)
        delivery_ref = parameters["delivery_ref"]
        expected_hash = parameters["content_sha256"]
        source_event_at = _parse_timestamp(parameters["published_at"])
        assert isinstance(delivery_ref, str)
        assert isinstance(expected_hash, str)
        if requested_at >= request.deadline:
            return self._failed(
                request,
                requested_at,
                requested_at,
                "delivery_deadline_expired",
                source_event_at,
                retryable=True,
            )
        try:
            body = self._reader.read(
                delivery_ref,
                max_bytes=self._spec.max_delivery_bytes,
            )
        except Exception:
            responded_at = self._now()
            return self._failed(
                request,
                requested_at,
                responded_at,
                "delivery_read_failed",
                source_event_at,
                retryable=True,
            )
        responded_at = self._now()
        if not isinstance(body, bytes) or len(body) > self._spec.max_delivery_bytes:
            return self._failed(
                request,
                requested_at,
                responded_at,
                "delivery_contract_failed",
                source_event_at,
                retryable=False,
            )
        actual_hash = f"sha256:{hashlib.sha256(body).hexdigest()}"
        if actual_hash != expected_hash:
            return self._failed(
                request,
                requested_at,
                responded_at,
                "delivery_checksum_mismatch",
                source_event_at,
                retryable=False,
            )
        try:
            row_count = validate_controlled_json_body(body, spec=self._spec)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
            return self._failed(
                request,
                requested_at,
                responded_at,
                "delivery_schema_changed",
                source_event_at,
                retryable=False,
            )
        if row_count == 0 and not self._spec.allow_empty:
            return self._failed(
                request,
                requested_at,
                responded_at,
                "delivery_empty",
                source_event_at,
                retryable=False,
            )
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary={
                "delivery_ref": delivery_ref,
                "published_at": source_event_at.isoformat(),
                "content_sha256": expected_hash,
            },
            source_request_id=delivery_ref,
            pagination=_no_pagination(),
            requested_at=requested_at,
            responded_at=responded_at,
            acquired_at=responded_at,
            source_event_at=source_event_at,
            protocol_status="delivery:verified",
            status=RawEnvelopeStatus.EMPTY if row_count == 0 else RawEnvelopeStatus.COMPLETE,
            media_type="application/json",
            content_encoding="utf-8",
            compression=None,
            row_count=row_count,
            quota=QuotaEvidence(
                request_units=1,
                row_units=row_count,
                byte_units=len(body),
                remaining=None,
                reset_at=None,
            ),
            rate_limit=_no_rate_limit(),
            source_checksum=SourceChecksum(
                algorithm="sha256",
                value=actual_hash.removeprefix("sha256:"),
            ),
            schema_fingerprint=self._spec.schema_hash,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=None,
            body=(body,),
        )

    def _validate_request(self, request: ConnectorRequest) -> None:
        if (
            request.connector_code != self._spec.connector_code
            or request.connector_revision != self._spec.connector_revision
            or request.stream_key != self._spec.stream_key
            or request.stream_revision != self._spec.stream_revision
            or request.expected_schema_hash != self._spec.schema_hash
        ):
            raise ControlledJsonConnectorError(
                "ConnectorRequest 与受控 JSON StreamDefinition 不一致。"
            )
        if request.page_cursor or request.credentials.keys:
            raise ControlledJsonConnectorError("受控 JSON 交付不接受游标或凭证。")
        parameters = dict(request.parameters)
        if set(parameters) != {"delivery_ref", "content_sha256", "published_at"}:
            raise ControlledJsonConnectorError("交付请求字段不完整或包含未知字段。")
        delivery_ref = parameters["delivery_ref"]
        if (
            not isinstance(delivery_ref, str)
            or _DELIVERY_REF_PATTERN.fullmatch(delivery_ref) is None
            or delivery_ref.startswith(("/", ".", "file:"))
        ):
            raise ControlledJsonConnectorError("delivery_ref 必须是 opaque 引用。")
        content_hash = parameters["content_sha256"]
        if (
            not isinstance(content_hash, str)
            or _SHA256_PATTERN.fullmatch(content_hash) is None
        ):
            raise ControlledJsonConnectorError("content_sha256 必须是规范 SHA-256。")
        _parse_timestamp(parameters["published_at"])

    def _failed(
        self,
        request: ConnectorRequest,
        requested_at: datetime,
        responded_at: datetime,
        safe_code: str,
        source_event_at: datetime,
        *,
        retryable: bool,
    ) -> RawEnvelope:
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary={"operation": self._spec.stream_key.value},
            source_request_id=None,
            pagination=_no_pagination(),
            requested_at=requested_at,
            responded_at=responded_at,
            acquired_at=responded_at,
            source_event_at=source_event_at,
            protocol_status="delivery:failed",
            status=RawEnvelopeStatus.FAILED,
            media_type="application/json",
            content_encoding="utf-8",
            compression=None,
            row_count=None,
            quota=QuotaEvidence(
                request_units=1,
                row_units=0,
                byte_units=0,
                remaining=None,
                reset_at=None,
            ),
            rate_limit=_no_rate_limit(),
            source_checksum=None,
            schema_fingerprint=None,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=ConnectorFailure(
                error_code=(
                    RunErrorCode.SOURCE_UNAVAILABLE
                    if retryable
                    else RunErrorCode.SOURCE_SCHEMA_CHANGED
                ),
                safe_code=safe_code,
                retryable=retryable,
            ),
            body=(),
        )

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ControlledJsonConnectorError("clock 必须返回带明确时区的时间。")
        return value.astimezone(UTC)


def controlled_json_connector_definition(
    spec: ControlledJsonStreamSpec,
) -> SourceConnector:
    return SourceConnector(
        code=spec.connector_code,
        revision=spec.connector_revision,
        implementation_ref=spec.implementation_ref,
        connector_version=spec.connector_version,
        capability_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                spec.capability_code.value: {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                }
            },
            "additionalProperties": False,
        },
        config_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        credential_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        status=PublishedDefinitionStatus.ACTIVE,
    )


def controlled_json_stream_definition(
    spec: ControlledJsonStreamSpec,
) -> StreamDefinition:
    return StreamDefinition(
        id=spec.stream_id,
        connector_code=spec.connector_code,
        connector_revision=spec.connector_revision,
        stream_key=spec.stream_key,
        revision=spec.stream_revision,
        capability_code=spec.capability_code,
        request_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "delivery_ref": {"type": "string", "minLength": 1, "maxLength": 256},
                "content_sha256": {
                    "type": "string",
                    "pattern": "^sha256:[0-9a-f]{64}$",
                },
                "published_at": {"type": "string", "format": "date-time"},
            },
            "required": ["delivery_ref", "content_sha256", "published_at"],
            "additionalProperties": False,
        },
        response_schema_hash=spec.schema_hash,
        pagination_mode=PaginationMode.NONE,
        page_limit=None,
        default_rate_limit_policy={
            "requests": 10,
            "window_seconds": 60,
            "evidence_source": "delivery_control",
        },
        timeout_policy={"seconds": 30, "maximum_seconds": 120},
        retry_policy={
            "max_attempts": 3,
            "backoff": "exponential_jitter",
            "retryable": ["source_unavailable"],
        },
        supports_incremental=True,
        supports_backfill=True,
        license_scope={"purposes": list(spec.license_purposes)},
        retention_constraints={
            "retention_class": spec.retention_class,
            "raw": "indefinite",
        },
        status=PublishedDefinitionStatus.ACTIVE,
    )


def validate_controlled_json_body(
    body: bytes,
    *,
    spec: ControlledJsonStreamSpec,
) -> int:
    document = json.loads(body.decode("utf-8"))
    if not isinstance(document, Mapping) or set(document) != {"schema_version", "rows"}:
        raise ValueError("受控 JSON 交付必须只包含 schema_version 和 rows。")
    rows = document["rows"]
    if document["schema_version"] != 1 or not isinstance(rows, list):
        raise ValueError("受控 JSON 交付 schema_version 或 rows 无效。")
    for row in rows:
        if not isinstance(row, Mapping) or tuple(row) != spec.fields:
            raise ValueError("受控 JSON 行字段序列与冻结 schema 不一致。")
        if not all(isinstance(row[field], str) for field in spec.fields):
            raise TypeError("受控 JSON 行必须使用字符串编码。")
    return len(rows)


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ControlledJsonConnectorError("published_at 必须是 RFC 3339 字符串。")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ControlledJsonConnectorError("published_at 必须是 RFC 3339 时间。") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ControlledJsonConnectorError("published_at 必须带明确时区。")
    return parsed.astimezone(UTC)


def _no_pagination() -> PaginationEvidence:
    return PaginationEvidence(
        mode=PaginationMode.NONE,
        request_cursor={},
        next_cursor={},
        page_number=None,
        has_more=False,
    )


def _no_rate_limit() -> RateLimitEvidence:
    return RateLimitEvidence(
        limit=None,
        remaining=None,
        reset_at=None,
        retry_after_seconds=None,
        scope=None,
    )
