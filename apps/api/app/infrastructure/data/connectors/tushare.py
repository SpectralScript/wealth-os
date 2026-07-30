"""TuShare HTTP `daily` SourceConnector；不包含旧 provider 或 SDK 适配。"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Protocol, runtime_checkable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from app.application.data import (
    ConnectorFailure,
    ConnectorRequest,
    PaginationEvidence,
    QuotaEvidence,
    RateLimitEvidence,
    RawEnvelope,
    RawEnvelopeStatus,
    classify_connector_failure,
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
from app.domain.data.configuration import freeze_non_secret_json

TUSHARE_CONNECTOR_CODE = ConnectorCode("tushare")
TUSHARE_CONNECTOR_REVISION = 1
TUSHARE_CONNECTOR_VERSION = "1.0.0"
TUSHARE_IMPLEMENTATION_REF = ConnectorImplementationRef("tushare_http_connector")
TUSHARE_DAILY_STREAM_KEY = StreamKey("daily")
TUSHARE_DAILY_STREAM_REVISION = 1
TUSHARE_DAILY_PAGE_LIMIT = 6000
TUSHARE_DAILY_FIELDS = (
    "ts_code",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "change",
    "pct_chg",
    "vol",
    "amount",
)
TUSHARE_DAILY_SCHEMA_HASH = stable_hash(
    {
        "format": "tushare_fields_items_v1",
        "fields": TUSHARE_DAILY_FIELDS,
    }
)

_TS_CODE_PATTERN = re.compile(r"[0-9]{6}\.(?:SH|SZ|BJ)")
_DATE_PATTERN = re.compile(r"[0-9]{8}")
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class TushareConnectorError(RuntimeError):
    """TuShare Connector 的稳定安全错误。"""


class TushareTransportError(TushareConnectorError):
    def __init__(self, safe_code: str, *, retryable: bool = True) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", safe_code):
            raise ValueError("transport safe_code 必须是稳定小写代码。")
        super().__init__(safe_code)
        self.safe_code = safe_code
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class TushareHttpRequest:
    url: str
    api_name: str
    token: str = field(repr=False, compare=False)
    parameters: Mapping[str, object]
    fields: tuple[str, ...]
    timeout_seconds: float

    def __post_init__(self) -> None:
        _validate_official_url(self.url)
        if self.api_name != "daily":
            raise ValueError("DM-22 仅允许 TuShare daily API。")
        if not isinstance(self.token, str) or not self.token:
            raise ValueError("TuShare token 不能为空。")
        object.__setattr__(
            self,
            "parameters",
            freeze_non_secret_json(
                self.parameters,
                field="tushare_http_request.parameters",
            ),
        )
        if self.fields != TUSHARE_DAILY_FIELDS:
            raise ValueError("TuShare daily fields 必须使用冻结字段序列。")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not 0 < self.timeout_seconds <= 120
        ):
            raise ValueError("timeout_seconds 必须在 (0, 120]。")

    def json_payload(self) -> Mapping[str, object]:
        """仅在传输边界内构造含 token 的请求体，调用方不得记录返回值。"""

        return MappingProxyType(
            {
                "api_name": self.api_name,
                "token": self.token,
                "params": dict(self.parameters),
                "fields": ",".join(self.fields),
            }
        )


@dataclass(frozen=True, slots=True)
class TushareHttpResponse:
    status_code: int
    body: bytes = field(repr=False)
    request_id: str | None = None
    rate_limit_limit: int | None = None
    rate_limit_remaining: int | None = None
    rate_limit_reset_at: datetime | None = None
    retry_after_seconds: int | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.status_code, bool)
            or not isinstance(self.status_code, int)
            or not 100 <= self.status_code <= 599
        ):
            raise ValueError("status_code 必须是有效 HTTP 状态码。")
        if not isinstance(self.body, bytes):
            raise TypeError("TuShare response body 必须是 bytes。")
        if self.request_id is not None and (
            not self.request_id
            or len(self.request_id) > 256
            or any(character.isspace() for character in self.request_id)
        ):
            raise ValueError("request_id 必须是不含空白的稳定引用。")
        for name in (
            "rate_limit_limit",
            "rate_limit_remaining",
            "retry_after_seconds",
        ):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ValueError(f"{name} 必须为空或非负整数。")
        if (
            self.rate_limit_limit is not None
            and self.rate_limit_remaining is not None
            and self.rate_limit_remaining > self.rate_limit_limit
        ):
            raise ValueError("rate_limit_remaining 不能大于 limit。")
        if self.rate_limit_reset_at is not None:
            _validate_aware(self.rate_limit_reset_at, field_name="rate_limit_reset_at")


@runtime_checkable
class TushareTransport(Protocol):
    """可注入传输边界；生产 HTTP 客户端和离线 fixture 使用同一协议。"""

    def execute(self, request: TushareHttpRequest) -> TushareHttpResponse: ...


class HttpxTushareTransport:
    """TuShare HTTPS 传输；token 只进入 JSON body，不进入 URL、header 或异常。"""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            follow_redirects=False,
            trust_env=False,
        )
        self._owns_client = client is None

    def execute(self, request: TushareHttpRequest) -> TushareHttpResponse:
        _validate_official_url(request.url)
        try:
            with self._client.stream(
                "POST",
                request.url,
                json=dict(request.json_payload()),
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "User-Agent": "wealth-quant-data-platform/1",
                },
                timeout=request.timeout_seconds,
            ) as response:
                chunks: list[bytes] = []
                byte_size = 0
                for chunk in response.iter_bytes():
                    byte_size += len(chunk)
                    if byte_size > _MAX_RESPONSE_BYTES:
                        raise TushareTransportError(
                            "response_too_large",
                            retryable=False,
                        )
                    chunks.append(chunk)
                body = b"".join(chunks)
                return TushareHttpResponse(
                    status_code=response.status_code,
                    body=body,
                    request_id=_safe_header_ref(response.headers.get("x-request-id")),
                    rate_limit_limit=_header_non_negative_int(
                        response.headers.get("x-ratelimit-limit")
                    ),
                    rate_limit_remaining=_header_non_negative_int(
                        response.headers.get("x-ratelimit-remaining")
                    ),
                    rate_limit_reset_at=_header_reset_at(
                        response.headers.get("x-ratelimit-reset")
                    ),
                    retry_after_seconds=_header_non_negative_int(
                        response.headers.get("retry-after")
                    ),
                )
        except httpx.TimeoutException:
            raise TimeoutError from None
        except TushareTransportError:
            raise
        except httpx.HTTPError:
            raise TushareTransportError("http_transport_failed") from None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> HttpxTushareTransport:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_value: BaseException | None,
        _traceback: object,
    ) -> None:
        self.close()


@dataclass(frozen=True, slots=True)
class _DailyRequest:
    parameters: Mapping[str, object]
    offset: int
    page_size: int
    timeout_seconds: float
    base_url: str


class TushareDailyConnector:
    connector_code = TUSHARE_CONNECTOR_CODE
    connector_revision = TUSHARE_CONNECTOR_REVISION
    connector_version = TUSHARE_CONNECTOR_VERSION

    def __init__(
        self,
        *,
        transport: TushareTransport,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(transport, TushareTransport):
            raise TypeError("transport 必须实现 TushareTransport。")
        self._transport = transport
        self._clock = clock or (lambda: datetime.now(UTC))

    def fetch(self, request: ConnectorRequest) -> RawEnvelope:
        self._validate_request_identity(request)
        daily_request = self._normalize_request(request)
        requested_at = self._now()
        remaining_seconds = (request.deadline - requested_at).total_seconds()
        if remaining_seconds <= 0:
            return self._transport_failure(
                request,
                daily_request,
                requested_at=requested_at,
                failure=classify_connector_failure(timed_out=True),
                protocol_status="transport:deadline_expired",
            )
        http_request = TushareHttpRequest(
            url=daily_request.base_url,
            api_name="daily",
            token=request.credentials.require("access_token"),
            parameters=daily_request.parameters,
            fields=TUSHARE_DAILY_FIELDS,
            timeout_seconds=min(daily_request.timeout_seconds, remaining_seconds),
        )
        try:
            response = self._transport.execute(http_request)
        except TimeoutError:
            return self._transport_failure(
                request,
                daily_request,
                requested_at=requested_at,
                failure=classify_connector_failure(timed_out=True),
                protocol_status="transport:timeout",
            )
        except TushareTransportError as exc:
            return self._transport_failure(
                request,
                daily_request,
                requested_at=requested_at,
                failure=ConnectorFailure(
                    error_code=RunErrorCode.SOURCE_UNAVAILABLE,
                    safe_code=exc.safe_code,
                    retryable=exc.retryable,
                ),
                protocol_status="transport:failed",
            )
        except Exception:
            return self._transport_failure(
                request,
                daily_request,
                requested_at=requested_at,
                failure=classify_connector_failure(
                    safe_code="transport_contract_failed"
                ),
                protocol_status="transport:failed",
            )

        responded_at = self._now()
        if len(response.body) > _MAX_RESPONSE_BYTES:
            return self._failed_envelope(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                body=b"",
                failure=ConnectorFailure(
                    RunErrorCode.SOURCE_UNAVAILABLE,
                    "response_too_large",
                    False,
                ),
                protocol_status=f"http:{response.status_code}",
                schema_fingerprint=None,
            )
        if response.status_code != 200:
            return self._failed_envelope(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                body=response.body,
                failure=classify_connector_failure(
                    protocol_status=response.status_code,
                    retry_after_seconds=response.retry_after_seconds,
                ),
                protocol_status=f"http:{response.status_code}",
                schema_fingerprint=None,
            )
        return self._parse_success_http(
            request,
            daily_request,
            requested_at=requested_at,
            responded_at=responded_at,
            response=response,
        )

    def _parse_success_http(
        self,
        request: ConnectorRequest,
        daily_request: _DailyRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        response: TushareHttpResponse,
    ) -> RawEnvelope:
        try:
            payload = json.loads(response.body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._failed_envelope(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                body=response.body,
                failure=classify_connector_failure(safe_code="invalid_json"),
                protocol_status="http:200;provider:invalid",
                schema_fingerprint=None,
            )
        if not isinstance(payload, Mapping):
            return self._invalid_payload(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                safe_code="invalid_envelope",
            )
        provider_code = payload.get("code")
        if isinstance(provider_code, bool) or not isinstance(provider_code, int):
            return self._invalid_payload(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                safe_code="missing_provider_code",
            )
        if provider_code != 0:
            return self._provider_failure(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                provider_code=provider_code,
                body=response.body,
                source_request_id=_source_request_id(payload, response),
            )
        data = payload.get("data")
        if not isinstance(data, Mapping):
            return self._invalid_payload(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                safe_code="missing_data",
            )
        fields = data.get("fields")
        items = data.get("items")
        observed_schema_hash = _observed_schema_hash(fields, items)
        if (
            not isinstance(fields, list)
            or any(not isinstance(name, str) for name in fields)
            or tuple(fields) != TUSHARE_DAILY_FIELDS
            or not isinstance(items, list)
            or any(not isinstance(row, list) or len(row) != len(fields) for row in items)
        ):
            return self._failed_envelope(
                request,
                daily_request,
                requested_at=requested_at,
                responded_at=responded_at,
                response=response,
                body=response.body,
                failure=classify_connector_failure(
                    schema_changed=True,
                    safe_code="daily_schema_changed",
                ),
                protocol_status="http:200;provider:0",
                schema_fingerprint=observed_schema_hash,
                source_request_id=_source_request_id(payload, response),
            )
        row_count = len(items)
        has_more = row_count == daily_request.page_size
        next_cursor = (
            {"offset": daily_request.offset + row_count}
            if has_more
            else {}
        )
        acquired_at = self._now()
        status = RawEnvelopeStatus.EMPTY if row_count == 0 else RawEnvelopeStatus.COMPLETE
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary=_request_summary(daily_request),
            source_request_id=_source_request_id(payload, response),
            pagination=PaginationEvidence(
                mode=PaginationMode.OFFSET,
                request_cursor=request.page_cursor,
                next_cursor=next_cursor,
                page_number=daily_request.offset // daily_request.page_size + 1,
                has_more=has_more,
            ),
            requested_at=requested_at,
            responded_at=responded_at,
            acquired_at=acquired_at,
            source_event_at=_source_event_at(fields, items),
            protocol_status="http:200;provider:0",
            status=status,
            media_type="application/json",
            content_encoding="utf-8",
            compression=None,
            row_count=row_count,
            quota=QuotaEvidence(
                request_units=1,
                row_units=row_count,
                byte_units=len(response.body),
                remaining=None,
                reset_at=None,
            ),
            rate_limit=_rate_limit_evidence(response),
            source_checksum=None,
            schema_fingerprint=TUSHARE_DAILY_SCHEMA_HASH,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=None,
            body=(response.body,),
        )

    def _provider_failure(
        self,
        request: ConnectorRequest,
        daily_request: _DailyRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        response: TushareHttpResponse,
        provider_code: int,
        body: bytes,
        source_request_id: str | None,
    ) -> RawEnvelope:
        if provider_code == 2002:
            failure = classify_connector_failure(
                protocol_status=403,
                safe_code="tushare_code_2002",
                retry_after_seconds=response.retry_after_seconds,
            )
        elif provider_code == 40101:
            failure = classify_connector_failure(
                protocol_status=400,
                safe_code="tushare_code_40101",
                retry_after_seconds=response.retry_after_seconds,
            )
        else:
            failure = classify_connector_failure(
                safe_code="tushare_provider_error",
                retry_after_seconds=response.retry_after_seconds,
            )
        return self._failed_envelope(
            request,
            daily_request,
            requested_at=requested_at,
            responded_at=responded_at,
            response=response,
            body=body,
            failure=failure,
            protocol_status=f"http:200;provider:{provider_code}",
            schema_fingerprint=None,
            source_request_id=source_request_id,
        )

    def _invalid_payload(
        self,
        request: ConnectorRequest,
        daily_request: _DailyRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        response: TushareHttpResponse,
        safe_code: str,
    ) -> RawEnvelope:
        return self._failed_envelope(
            request,
            daily_request,
            requested_at=requested_at,
            responded_at=responded_at,
            response=response,
            body=response.body,
            failure=classify_connector_failure(safe_code=safe_code),
            protocol_status="http:200;provider:invalid",
            schema_fingerprint=None,
        )

    def _transport_failure(
        self,
        request: ConnectorRequest,
        daily_request: _DailyRequest,
        *,
        requested_at: datetime,
        failure: ConnectorFailure,
        protocol_status: str,
    ) -> RawEnvelope:
        responded_at = self._now()
        response = TushareHttpResponse(status_code=599, body=b"")
        return self._failed_envelope(
            request,
            daily_request,
            requested_at=requested_at,
            responded_at=responded_at,
            response=response,
            body=b"",
            failure=failure,
            protocol_status=protocol_status,
            schema_fingerprint=None,
        )

    def _failed_envelope(
        self,
        request: ConnectorRequest,
        daily_request: _DailyRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        response: TushareHttpResponse,
        body: bytes,
        failure: ConnectorFailure,
        protocol_status: str,
        schema_fingerprint: ContentHash | None,
        source_request_id: str | None = None,
    ) -> RawEnvelope:
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary=_request_summary(daily_request),
            source_request_id=source_request_id or response.request_id,
            pagination=PaginationEvidence(
                mode=PaginationMode.OFFSET,
                request_cursor=request.page_cursor,
                next_cursor={},
                page_number=daily_request.offset // daily_request.page_size + 1,
                has_more=False,
            ),
            requested_at=requested_at,
            responded_at=responded_at,
            acquired_at=self._now(),
            source_event_at=None,
            protocol_status=protocol_status,
            status=RawEnvelopeStatus.FAILED,
            media_type="application/json",
            content_encoding="utf-8",
            compression=None,
            row_count=None,
            quota=QuotaEvidence(
                request_units=1,
                row_units=0,
                byte_units=len(body),
                remaining=None,
                reset_at=None,
            ),
            rate_limit=_rate_limit_evidence(response),
            source_checksum=None,
            schema_fingerprint=schema_fingerprint,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=failure,
            body=(body,),
        )

    def _normalize_request(self, request: ConnectorRequest) -> _DailyRequest:
        parameters = dict(request.parameters)
        _validate_daily_parameters(parameters)
        offset = _parse_offset(request.page_cursor)
        config = request.config
        base_url = config.get("base_url", "https://api.tushare.pro")
        page_size = config.get("page_size", TUSHARE_DAILY_PAGE_LIMIT)
        timeout_seconds = config.get("timeout_seconds", 30)
        if not isinstance(base_url, str):
            raise TushareConnectorError("base_url 必须是字符串。")
        _validate_official_url(base_url)
        if (
            isinstance(page_size, bool)
            or not isinstance(page_size, int)
            or not 1 <= page_size <= TUSHARE_DAILY_PAGE_LIMIT
        ):
            raise TushareConnectorError("page_size 必须在 1 到 6000 之间。")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 0 < timeout_seconds <= 120
        ):
            raise TushareConnectorError("timeout_seconds 必须在 (0, 120]。")
        ts_codes = parameters.pop("ts_codes", None)
        if ts_codes:
            assert isinstance(ts_codes, Sequence)
            parameters["ts_code"] = ",".join(sorted(set(ts_codes)))
        parameters["offset"] = offset
        parameters["limit"] = page_size
        return _DailyRequest(
            parameters=MappingProxyType(parameters),
            offset=offset,
            page_size=page_size,
            timeout_seconds=float(timeout_seconds),
            base_url=base_url.rstrip("/"),
        )

    @staticmethod
    def _validate_request_identity(request: ConnectorRequest) -> None:
        if (
            request.connector_code != TUSHARE_CONNECTOR_CODE
            or request.connector_revision != TUSHARE_CONNECTOR_REVISION
            or request.stream_key != TUSHARE_DAILY_STREAM_KEY
            or request.stream_revision != TUSHARE_DAILY_STREAM_REVISION
            or request.expected_schema_hash != TUSHARE_DAILY_SCHEMA_HASH
        ):
            raise TushareConnectorError("ConnectorRequest 与 TuShare daily 定义不一致。")

    def _now(self) -> datetime:
        value = self._clock()
        _validate_aware(value, field_name="clock")
        return value


def tushare_connector_definition() -> SourceConnector:
    return SourceConnector(
        code=TUSHARE_CONNECTOR_CODE,
        revision=TUSHARE_CONNECTOR_REVISION,
        implementation_ref=TUSHARE_IMPLEMENTATION_REF,
        connector_version=TUSHARE_CONNECTOR_VERSION,
        capability_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "equity_daily_bar": {
                    "type": "object",
                    "properties": {"market": {"const": "CN_A"}},
                    "additionalProperties": False,
                }
            },
            "additionalProperties": False,
        },
        config_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "base_url": {
                    "type": "string",
                    "const": "https://api.tushare.pro",
                },
                "page_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": TUSHARE_DAILY_PAGE_LIMIT,
                },
                "timeout_seconds": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": 120,
                },
            },
            "additionalProperties": False,
        },
        credential_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {"access_token": {"type": "string", "minLength": 1}},
            "required": ["access_token"],
            "additionalProperties": False,
        },
        status=PublishedDefinitionStatus.ACTIVE,
    )


def tushare_daily_stream_definition() -> StreamDefinition:
    date_property = {"type": "string", "pattern": "^[0-9]{8}$"}
    return StreamDefinition(
        id="d1000000-0000-0000-0000-000000000001",
        connector_code=TUSHARE_CONNECTOR_CODE,
        connector_revision=TUSHARE_CONNECTOR_REVISION,
        stream_key=TUSHARE_DAILY_STREAM_KEY,
        revision=TUSHARE_DAILY_STREAM_REVISION,
        capability_code=CapabilityCode("equity_daily_bar"),
        request_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "ts_codes": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "pattern": "^[0-9]{6}\\.(SH|SZ|BJ)$",
                    },
                    "minItems": 1,
                    "maxItems": 100,
                    "uniqueItems": True,
                },
                "trade_date": date_property,
                "start_date": date_property,
                "end_date": date_property,
            },
            "oneOf": [
                {
                    "required": ["trade_date"],
                    "not": {
                        "anyOf": [
                            {"required": ["start_date"]},
                            {"required": ["end_date"]},
                        ]
                    },
                },
                {
                    "required": ["start_date", "end_date"],
                    "not": {"required": ["trade_date"]},
                },
            ],
            "additionalProperties": False,
        },
        response_schema_hash=TUSHARE_DAILY_SCHEMA_HASH,
        pagination_mode=PaginationMode.OFFSET,
        page_limit=TUSHARE_DAILY_PAGE_LIMIT,
        default_rate_limit_policy={
            "requests": 500,
            "window_seconds": 60,
            "evidence_source": "provider_documentation",
        },
        timeout_policy={"seconds": 30, "maximum_seconds": 120},
        retry_policy={
            "max_attempts": 3,
            "backoff": "exponential_jitter",
            "retryable": ["rate_limited", "source_unavailable"],
        },
        supports_incremental=True,
        supports_backfill=True,
        license_scope={"purposes": ["research"]},
        retention_constraints={
            "retention_class": "standard",
            "raw_days": 365,
        },
        status=PublishedDefinitionStatus.ACTIVE,
    )


def _validate_daily_parameters(parameters: Mapping[str, object]) -> None:
    allowed = {"ts_codes", "trade_date", "start_date", "end_date"}
    if set(parameters) - allowed:
        raise TushareConnectorError("TuShare daily 包含未声明参数。")
    ts_codes = parameters.get("ts_codes")
    if ts_codes is not None:
        if (
            not isinstance(ts_codes, Sequence)
            or isinstance(ts_codes, (str, bytes))
            or not 1 <= len(ts_codes) <= 100
            or any(
                not isinstance(code, str) or _TS_CODE_PATTERN.fullmatch(code) is None
                for code in ts_codes
            )
            or len(set(ts_codes)) != len(ts_codes)
        ):
            raise TushareConnectorError("ts_codes 必须是 1..100 个唯一规范 TuShare 股票代码。")
    trade_date = parameters.get("trade_date")
    start_date = parameters.get("start_date")
    end_date = parameters.get("end_date")
    if trade_date is not None:
        if start_date is not None or end_date is not None:
            raise TushareConnectorError("trade_date 不能与 start_date/end_date 同时使用。")
        _parse_compact_date(trade_date, field_name="trade_date")
    else:
        if start_date is None or end_date is None:
            raise TushareConnectorError("必须提供 trade_date 或完整 start_date/end_date。")
        start = _parse_compact_date(start_date, field_name="start_date")
        end = _parse_compact_date(end_date, field_name="end_date")
        if end < start:
            raise TushareConnectorError("end_date 不能早于 start_date。")


def _parse_compact_date(value: object, *, field_name: str) -> datetime:
    if not isinstance(value, str) or _DATE_PATTERN.fullmatch(value) is None:
        raise TushareConnectorError(f"{field_name} 必须是 YYYYMMDD。")
    try:
        return datetime.strptime(value, "%Y%m%d").replace(tzinfo=_SHANGHAI)
    except ValueError:
        raise TushareConnectorError(f"{field_name} 不是有效日期。") from None


def _parse_offset(cursor: Mapping[str, object]) -> int:
    if set(cursor) - {"offset"}:
        raise TushareConnectorError("TuShare daily cursor 只能包含 offset。")
    offset = cursor.get("offset", 0)
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise TushareConnectorError("cursor.offset 必须是非负整数。")
    return offset


def _validate_official_url(value: str) -> None:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "api.tushare.pro"
        or parsed.port not in {None, 443}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise TushareConnectorError("TuShare base_url 必须是官方 HTTPS API 地址。")


def _observed_schema_hash(fields: object, items: object) -> ContentHash:
    if isinstance(fields, list) and all(isinstance(item, str) for item in fields):
        field_values: object = tuple(fields)
    else:
        field_values = {"invalid_type": type(fields).__name__}
    schema_evidence: dict[str, object] = {
        "format": "tushare_fields_items_v1",
        "fields": field_values,
    }
    if not isinstance(items, list):
        schema_evidence["items"] = {"invalid_type": type(items).__name__}
    elif isinstance(fields, list):
        invalid_rows = tuple(
            {
                "index": index,
                "type": type(row).__name__,
                "width": len(row) if isinstance(row, list) else None,
            }
            for index, row in enumerate(items)
            if not isinstance(row, list) or len(row) != len(fields)
        )
        if invalid_rows:
            schema_evidence["invalid_rows"] = invalid_rows
    return stable_hash(schema_evidence)


def _source_request_id(
    payload: Mapping[str, object],
    response: TushareHttpResponse,
) -> str | None:
    candidate = payload.get("request_id")
    if (
        isinstance(candidate, str)
        and candidate
        and len(candidate) <= 256
        and not any(character.isspace() for character in candidate)
    ):
        return candidate
    return response.request_id


def _source_event_at(fields: list[object], items: list[object]) -> datetime | None:
    try:
        index = fields.index("trade_date")
    except ValueError:
        return None
    dates: list[datetime] = []
    for row in items:
        if not isinstance(row, list) or index >= len(row):
            continue
        try:
            dates.append(_parse_compact_date(row[index], field_name="trade_date"))
        except TushareConnectorError:
            continue
    return max(dates) if dates else None


def _request_summary(request: _DailyRequest) -> Mapping[str, object]:
    return {
        "api_name": "daily",
        "parameters": request.parameters,
        "fields": TUSHARE_DAILY_FIELDS,
    }


def _rate_limit_evidence(response: TushareHttpResponse) -> RateLimitEvidence:
    return RateLimitEvidence(
        limit=response.rate_limit_limit,
        remaining=response.rate_limit_remaining,
        reset_at=response.rate_limit_reset_at,
        retry_after_seconds=response.retry_after_seconds,
        scope="minute" if response.rate_limit_limit is not None else None,
    )


def _safe_header_ref(value: str | None) -> str | None:
    if (
        value is None
        or not value
        or len(value) > 256
        or any(character.isspace() for character in value)
    ):
        return None
    return value


def _header_non_negative_int(value: str | None) -> int | None:
    if value is None or not value.isdecimal():
        return None
    parsed = int(value)
    return parsed if parsed <= 2_147_483_647 else None


def _header_reset_at(value: str | None) -> datetime | None:
    seconds = _header_non_negative_int(value)
    if seconds is None:
        return None
    try:
        return datetime.fromtimestamp(seconds, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
