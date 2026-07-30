"""受控证券身份登记交付 Connector；不接受路径、URL 或动态代码。"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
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
    PaginationMode,
    PublishedDefinitionStatus,
    RunErrorCode,
    SourceConnector,
    StreamDefinition,
    StreamKey,
    stable_hash,
)

INSTRUMENT_REGISTRY_CONNECTOR_CODE = ConnectorCode("instrument_registry")
INSTRUMENT_REGISTRY_CONNECTOR_REVISION = 1
INSTRUMENT_REGISTRY_CONNECTOR_VERSION = "1.0.0"
INSTRUMENT_REGISTRY_IMPLEMENTATION_REF = ConnectorImplementationRef(
    "instrument_registry_delivery_connector"
)
INSTRUMENT_REGISTRY_STREAM_KEY = StreamKey("instrument_identities")
INSTRUMENT_REGISTRY_STREAM_REVISION = 1
INSTRUMENT_REGISTRY_FIELDS = (
    "instrument_id",
    "market",
    "exchange",
    "currency",
    "instrument_type",
    "name",
    "identifier_type",
    "identifier_value",
    "provider_code",
    "valid_from",
    "valid_to",
    "status",
    "known_at",
)
INSTRUMENT_REGISTRY_SCHEMA_HASH = stable_hash(
    {
        "format": "instrument_registry_json_v1",
        "fields": INSTRUMENT_REGISTRY_FIELDS,
    }
)

_DELIVERY_REF_PATTERN = re.compile(r"[a-z0-9][a-z0-9._:/-]{0,255}")
_SHA256_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")
_MAX_DELIVERY_BYTES = 16 * 1024 * 1024


class InstrumentRegistryConnectorError(RuntimeError):
    """身份登记 Connector 的稳定安全错误。"""


@runtime_checkable
class InstrumentRegistryDeliveryReader(Protocol):
    """只按 opaque ref 读取已授权交付；实现不得把 ref 当作本地路径。"""

    def read(self, delivery_ref: str, *, max_bytes: int) -> bytes: ...


class InstrumentRegistryConnector:
    connector_code = INSTRUMENT_REGISTRY_CONNECTOR_CODE
    connector_revision = INSTRUMENT_REGISTRY_CONNECTOR_REVISION
    connector_version = INSTRUMENT_REGISTRY_CONNECTOR_VERSION

    def __init__(
        self,
        *,
        reader: InstrumentRegistryDeliveryReader,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(reader, InstrumentRegistryDeliveryReader):
            raise TypeError("reader 必须实现 InstrumentRegistryDeliveryReader。")
        self._reader = reader
        self._clock = clock or (lambda: datetime.now(UTC))

    def fetch(self, request: ConnectorRequest) -> RawEnvelope:
        self._validate_request(request)
        requested_at = self._now()
        if requested_at >= request.deadline:
            return self._failed(
                request,
                requested_at=requested_at,
                responded_at=requested_at,
                safe_code="delivery_deadline_expired",
                retryable=True,
            )
        parameters = dict(request.parameters)
        delivery_ref = parameters["delivery_ref"]
        expected_hash = parameters["content_sha256"]
        published_at = _parse_timestamp(parameters["published_at"])
        assert isinstance(delivery_ref, str)
        assert isinstance(expected_hash, str)
        try:
            body = self._reader.read(delivery_ref, max_bytes=_MAX_DELIVERY_BYTES)
        except Exception:
            responded_at = self._now()
            return self._failed(
                request,
                requested_at=requested_at,
                responded_at=responded_at,
                safe_code="delivery_read_failed",
                retryable=True,
                source_event_at=published_at,
            )
        responded_at = self._now()
        if not isinstance(body, bytes):
            return self._failed(
                request,
                requested_at=requested_at,
                responded_at=responded_at,
                safe_code="delivery_contract_failed",
                retryable=False,
                source_event_at=published_at,
            )
        if len(body) > _MAX_DELIVERY_BYTES:
            return self._failed(
                request,
                requested_at=requested_at,
                responded_at=responded_at,
                safe_code="delivery_too_large",
                retryable=False,
                source_event_at=published_at,
            )
        actual_hash = f"sha256:{hashlib.sha256(body).hexdigest()}"
        if actual_hash != expected_hash:
            return self._failed(
                request,
                requested_at=requested_at,
                responded_at=responded_at,
                safe_code="delivery_checksum_mismatch",
                retryable=False,
                source_event_at=published_at,
            )
        try:
            row_count = _validate_delivery(body)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
            return self._failed(
                request,
                requested_at=requested_at,
                responded_at=responded_at,
                safe_code="delivery_schema_changed",
                retryable=False,
                source_event_at=published_at,
            )
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary={
                "delivery_ref": delivery_ref,
                "published_at": published_at.isoformat(),
                "content_sha256": expected_hash,
            },
            source_request_id=delivery_ref,
            pagination=PaginationEvidence(
                mode=PaginationMode.NONE,
                request_cursor={},
                next_cursor={},
                page_number=None,
                has_more=False,
            ),
            requested_at=requested_at,
            responded_at=responded_at,
            acquired_at=responded_at,
            source_event_at=published_at,
            protocol_status="delivery:verified",
            status=(
                RawEnvelopeStatus.EMPTY
                if row_count == 0
                else RawEnvelopeStatus.COMPLETE
            ),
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
            rate_limit=RateLimitEvidence(
                limit=None,
                remaining=None,
                reset_at=None,
                retry_after_seconds=None,
                scope=None,
            ),
            source_checksum=SourceChecksum(
                algorithm="sha256",
                value=actual_hash.removeprefix("sha256:"),
            ),
            schema_fingerprint=INSTRUMENT_REGISTRY_SCHEMA_HASH,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=None,
            body=(body,),
        )

    def _failed(
        self,
        request: ConnectorRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        safe_code: str,
        retryable: bool,
        source_event_at: datetime | None = None,
    ) -> RawEnvelope:
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary={"operation": "instrument_registry_delivery"},
            source_request_id=None,
            pagination=PaginationEvidence(
                mode=PaginationMode.NONE,
                request_cursor={},
                next_cursor={},
                page_number=None,
                has_more=False,
            ),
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
            rate_limit=RateLimitEvidence(
                limit=None,
                remaining=None,
                reset_at=None,
                retry_after_seconds=None,
                scope=None,
            ),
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

    @staticmethod
    def _validate_request(request: ConnectorRequest) -> None:
        if (
            request.connector_code != INSTRUMENT_REGISTRY_CONNECTOR_CODE
            or request.connector_revision != INSTRUMENT_REGISTRY_CONNECTOR_REVISION
            or request.stream_key != INSTRUMENT_REGISTRY_STREAM_KEY
            or request.stream_revision != INSTRUMENT_REGISTRY_STREAM_REVISION
            or request.expected_schema_hash != INSTRUMENT_REGISTRY_SCHEMA_HASH
        ):
            raise InstrumentRegistryConnectorError(
                "ConnectorRequest 与证券身份登记 StreamDefinition 不一致。"
            )
        if request.page_cursor:
            raise InstrumentRegistryConnectorError("证券身份登记交付不支持分页游标。")
        if request.credentials.keys:
            raise InstrumentRegistryConnectorError("证券身份登记交付不接受凭证字段。")
        parameters = dict(request.parameters)
        if set(parameters) != {"delivery_ref", "content_sha256", "published_at"}:
            raise InstrumentRegistryConnectorError("证券身份登记请求字段不完整或包含未知字段。")
        delivery_ref = parameters["delivery_ref"]
        if (
            not isinstance(delivery_ref, str)
            or _DELIVERY_REF_PATTERN.fullmatch(delivery_ref) is None
            or delivery_ref.startswith(("/", ".", "file:"))
        ):
            raise InstrumentRegistryConnectorError("delivery_ref 必须是 opaque 交付引用。")
        content_hash = parameters["content_sha256"]
        if (
            not isinstance(content_hash, str)
            or _SHA256_PATTERN.fullmatch(content_hash) is None
        ):
            raise InstrumentRegistryConnectorError("content_sha256 必须是规范 SHA-256。")
        _parse_timestamp(parameters["published_at"])

    def _now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise InstrumentRegistryConnectorError("clock 必须返回带明确时区的时间。")
        return value.astimezone(UTC)


def instrument_registry_connector_definition() -> SourceConnector:
    return SourceConnector(
        code=INSTRUMENT_REGISTRY_CONNECTOR_CODE,
        revision=INSTRUMENT_REGISTRY_CONNECTOR_REVISION,
        implementation_ref=INSTRUMENT_REGISTRY_IMPLEMENTATION_REF,
        connector_version=INSTRUMENT_REGISTRY_CONNECTOR_VERSION,
        capability_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "instrument_identity_registry": {
                    "type": "object",
                    "properties": {
                        "markets": {
                            "type": "array",
                            "items": {"type": "string"},
                        }
                    },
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


def instrument_registry_stream_definition() -> StreamDefinition:
    return StreamDefinition(
        id="1a000000-0000-5000-8000-000000000001",
        connector_code=INSTRUMENT_REGISTRY_CONNECTOR_CODE,
        connector_revision=INSTRUMENT_REGISTRY_CONNECTOR_REVISION,
        stream_key=INSTRUMENT_REGISTRY_STREAM_KEY,
        revision=INSTRUMENT_REGISTRY_STREAM_REVISION,
        capability_code=CapabilityCode("instrument_identity_registry"),
        request_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "delivery_ref": {
                    "type": "string",
                    "pattern": "^[a-z0-9][a-z0-9._:/-]{0,255}$",
                },
                "content_sha256": {
                    "type": "string",
                    "pattern": "^sha256:[0-9a-f]{64}$",
                },
                "published_at": {"type": "string", "format": "date-time"},
            },
            "required": ["delivery_ref", "content_sha256", "published_at"],
            "additionalProperties": False,
        },
        response_schema_hash=INSTRUMENT_REGISTRY_SCHEMA_HASH,
        pagination_mode=PaginationMode.NONE,
        page_limit=None,
        default_rate_limit_policy={
            "requests": 10,
            "window_seconds": 60,
            "evidence_source": "internal_delivery_control",
        },
        timeout_policy={"seconds": 30, "maximum_seconds": 120},
        retry_policy={
            "max_attempts": 3,
            "backoff": "exponential_jitter",
            "retryable": ["source_unavailable"],
        },
        supports_incremental=True,
        supports_backfill=True,
        license_scope={
            "purposes": ["research", "backtest", "risk", "performance", "trading"]
        },
        retention_constraints={
            "retention_class": "audit",
            "raw": "indefinite",
        },
        status=PublishedDefinitionStatus.ACTIVE,
    )


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise InstrumentRegistryConnectorError("published_at 必须是 RFC 3339 字符串。")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise InstrumentRegistryConnectorError("published_at 必须是 RFC 3339 时间。") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InstrumentRegistryConnectorError("published_at 必须带明确时区。")
    return parsed.astimezone(UTC)


def _validate_delivery(body: bytes) -> int:
    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, Mapping) or set(payload) != {"schema_version", "rows"}:
        raise ValueError("身份交付必须只包含 schema_version 和 rows。")
    if payload["schema_version"] != 1 or not isinstance(payload["rows"], list):
        raise ValueError("身份交付 schema_version 或 rows 无效。")
    for index, row in enumerate(payload["rows"]):
        if not isinstance(row, Mapping) or tuple(row) != INSTRUMENT_REGISTRY_FIELDS:
            raise ValueError(f"身份交付第 {index} 行字段序列与冻结契约不一致。")
        if not all(isinstance(row[field], str) for field in INSTRUMENT_REGISTRY_FIELDS):
            raise TypeError(f"身份交付第 {index} 行所有字段必须使用字符串编码。")
    return len(payload["rows"])
