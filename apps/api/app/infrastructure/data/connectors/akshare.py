"""AKShare SourceConnector；标准数据流按需注册，原始 API 能力由官方目录约束。"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Any, Protocol, cast, runtime_checkable
from zoneinfo import ZoneInfo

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

AKSHARE_CONNECTOR_CODE = ConnectorCode("akshare")
AKSHARE_CONNECTOR_REVISION = 1
AKSHARE_CONNECTOR_VERSION = "1.0.0"
AKSHARE_IMPLEMENTATION_REF = ConnectorImplementationRef("akshare_sdk_connector")
AKSHARE_HIST_STREAM_KEY = StreamKey("stock_zh_a_hist")
AKSHARE_HIST_STREAM_REVISION = 1
AKSHARE_SUPPORTED_SDK_VERSION = "1.18.81"
AKSHARE_HIST_FALLBACK_API_NAME = "stock_zh_a_hist_tx"
AKSHARE_HIST_COLUMNS = (
    "日期",
    "股票代码",
    "开盘",
    "收盘",
    "最高",
    "最低",
    "成交量",
    "成交额",
    "振幅",
    "涨跌幅",
    "涨跌额",
    "换手率",
)
_AKSHARE_TENCENT_HIST_LEGACY_COLUMNS = (
    "date",
    "open",
    "close",
    "high",
    "low",
    "amount",
)
_AKSHARE_TENCENT_HIST_COLUMNS = (
    "date",
    "open",
    "close",
    "high",
    "low",
    "volume",
    "turnover",
    "amount",
)
AKSHARE_HIST_SCHEMA_HASH = stable_hash(
    {
        "format": "akshare_pandas_split_v1",
        "columns": AKSHARE_HIST_COLUMNS,
    }
)

_SYMBOL_PATTERN = re.compile(r"[0-9]{6}")
_DATE_PATTERN = re.compile(r"[0-9]{8}")
_VERSION_PATTERN = re.compile(r"[0-9]+(?:\.[0-9]+){2}")
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_MAX_RANGE_DAYS = 366
_MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class AkshareConnectorError(RuntimeError):
    """AKShare Connector 的稳定安全错误。"""


class AkshareTransportError(AkshareConnectorError):
    def __init__(
        self,
        safe_code: str,
        *,
        error_code: RunErrorCode = RunErrorCode.SOURCE_UNAVAILABLE,
        retryable: bool = True,
        retry_after_seconds: int | None = None,
        protocol_status: str = "sdk:failed",
        schema_fingerprint: ContentHash | None = None,
    ) -> None:
        if re.fullmatch(r"[a-z][a-z0-9_]{0,63}", safe_code) is None:
            raise ValueError("transport safe_code 必须是稳定小写代码。")
        if not isinstance(error_code, RunErrorCode):
            raise TypeError("transport error_code 类型无效。")
        if not isinstance(retryable, bool):
            raise TypeError("transport retryable 必须是 bool。")
        if retry_after_seconds is not None and (
            isinstance(retry_after_seconds, bool)
            or not isinstance(retry_after_seconds, int)
            or retry_after_seconds < 0
        ):
            raise ValueError("retry_after_seconds 必须为空或非负整数。")
        if not protocol_status or len(protocol_status) > 64:
            raise ValueError("protocol_status 格式无效。")
        if error_code is RunErrorCode.SOURCE_SCHEMA_CHANGED:
            if schema_fingerprint is None or schema_fingerprint == AKSHARE_HIST_SCHEMA_HASH:
                raise ValueError("schema drift transport error 必须携带不同的 schema hash。")
        elif schema_fingerprint is not None:
            raise ValueError("只有 schema drift transport error 可以携带 schema hash。")
        super().__init__(safe_code)
        self.safe_code = safe_code
        self.error_code = error_code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.protocol_status = protocol_status
        self.schema_fingerprint = schema_fingerprint


@dataclass(frozen=True, slots=True)
class AkshareSdkRequest:
    api_name: str
    symbol: str
    start_date: str
    end_date: str
    period: str
    adjust: str
    timeout_seconds: float

    def __post_init__(self) -> None:
        if self.api_name != "stock_zh_a_hist":
            raise ValueError("DM-23 仅允许 AKShare stock_zh_a_hist API。")
        if _SYMBOL_PATTERN.fullmatch(self.symbol) is None:
            raise ValueError("AKShare symbol 必须是 6 位数字。")
        start = _parse_compact_date(self.start_date, field_name="start_date")
        end = _parse_compact_date(self.end_date, field_name="end_date")
        if end < start:
            raise ValueError("end_date 不能早于 start_date。")
        if self.period != "daily":
            raise ValueError("AKShare period 必须冻结为 daily。")
        if self.adjust != "":
            raise ValueError("AKShare 原始日 K 必须冻结为不复权。")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not 0 < self.timeout_seconds <= 120
        ):
            raise ValueError("timeout_seconds 必须在 (0, 120]。")

    def keyword_arguments(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "symbol": self.symbol,
                "period": self.period,
                "start_date": self.start_date,
                "end_date": self.end_date,
                "adjust": self.adjust,
                "timeout": self.timeout_seconds,
            }
        )


@dataclass(frozen=True, slots=True)
class AkshareSdkResponse:
    body: bytes = field(repr=False)
    sdk_version: str
    resolved_api_name: str = "stock_zh_a_hist"

    def __post_init__(self) -> None:
        if not isinstance(self.body, bytes):
            raise TypeError("AKShare response body 必须是 bytes。")
        if _VERSION_PATTERN.fullmatch(self.sdk_version) is None:
            raise ValueError("sdk_version 必须是规范三段版本。")
        if self.resolved_api_name not in {
            "stock_zh_a_hist",
            AKSHARE_HIST_FALLBACK_API_NAME,
        }:
            raise ValueError("resolved_api_name 不是受支持的 AKShare 历史行情 API。")


@runtime_checkable
class AkshareTransport(Protocol):
    """可注入 AKShare SDK 边界；生产客户端与离线 fixture 使用同一协议。"""

    def execute(self, request: AkshareSdkRequest) -> AkshareSdkResponse: ...


class AkshareSdkTransport:
    """官方 AKShare Python SDK 传输，并将 DataFrame 冻结为 split JSON。"""

    def __init__(
        self,
        client: object | None = None,
        *,
        sdk_version: str | None = None,
    ) -> None:
        if sdk_version is not None and _VERSION_PATTERN.fullmatch(sdk_version) is None:
            raise ValueError("sdk_version 必须是规范三段版本。")
        self._client = client
        self._sdk_version = sdk_version

    def execute(self, request: AkshareSdkRequest) -> AkshareSdkResponse:
        try:
            client, sdk_version = self._resolve_client()
        except AkshareTransportError:
            raise
        except Exception:
            raise AkshareTransportError("sdk_unavailable") from None
        if sdk_version != AKSHARE_SUPPORTED_SDK_VERSION:
            raise AkshareTransportError(
                "sdk_version_changed",
                error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
                retryable=False,
                protocol_status="sdk:version_changed",
                schema_fingerprint=stable_hash(
                    {
                        "format": "akshare_sdk_version_v1",
                        "sdk_version": sdk_version,
                    }
                ),
            )
        function = getattr(client, request.api_name, None)
        if not callable(function):
            raise AkshareTransportError(
                "sdk_api_missing",
                error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
                retryable=False,
                protocol_status="sdk:api_missing",
                schema_fingerprint=stable_hash(
                    {
                        "format": "akshare_sdk_api_v1",
                        "api_name": request.api_name,
                        "available": False,
                    }
                ),
            )
        resolved_api_name = request.api_name
        try:
            payload = cast(Callable[..., object], function)(**dict(request.keyword_arguments()))
        except Exception as primary_error:
            if not _should_try_hist_fallback(primary_error):
                _raise_translated_sdk_exception(primary_error)
            payload = self._execute_hist_fallback(client, request)
            resolved_api_name = AKSHARE_HIST_FALLBACK_API_NAME
        try:
            body = _serialize_sdk_payload(payload)
        except AkshareTransportError:
            raise
        except Exception as exc:
            _raise_translated_sdk_exception(exc)
        if len(body) > _MAX_RESPONSE_BYTES:
            raise AkshareTransportError(
                "response_too_large",
                retryable=False,
            )
        return AkshareSdkResponse(
            body=body,
            sdk_version=sdk_version,
            resolved_api_name=resolved_api_name,
        )

    @staticmethod
    def _execute_hist_fallback(
        client: object,
        request: AkshareSdkRequest,
    ) -> object:
        fallback = getattr(client, AKSHARE_HIST_FALLBACK_API_NAME, None)
        if not callable(fallback):
            raise AkshareTransportError(
                "sdk_fallback_api_missing",
                error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
                retryable=False,
                protocol_status="sdk:fallback_api_missing",
                schema_fingerprint=stable_hash(
                    {
                        "format": "akshare_sdk_api_v1",
                        "api_name": AKSHARE_HIST_FALLBACK_API_NAME,
                        "available": False,
                    }
                ),
            )
        try:
            payload = cast(Callable[..., object], fallback)(
                symbol=_tencent_symbol(request.symbol),
                start_date=request.start_date,
                end_date=request.end_date,
                adjust=request.adjust,
                timeout=request.timeout_seconds,
            )
            return _normalize_tencent_hist_payload(payload, symbol=request.symbol)
        except AkshareTransportError:
            raise
        except Exception as exc:
            translated = _translate_sdk_exception(exc)
            if translated is None:
                raise TimeoutError from None
            if translated.safe_code == "sdk_request_failed":
                raise AkshareTransportError(
                    "sdk_primary_and_fallback_failed",
                    protocol_status="sdk:fallback_failed",
                ) from None
            raise translated from None

    def _resolve_client(self) -> tuple[object, str]:
        if self._client is None:
            import akshare  # type: ignore[import-untyped]

            client: object = akshare
        else:
            client = self._client
        version = self._sdk_version or getattr(client, "__version__", None)
        if not isinstance(version, str) or _VERSION_PATTERN.fullmatch(version) is None:
            raise AkshareTransportError(
                "sdk_version_missing",
                error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
                retryable=False,
                protocol_status="sdk:version_missing",
                schema_fingerprint=stable_hash(
                    {
                        "format": "akshare_sdk_version_v1",
                        "sdk_version": "missing",
                    }
                ),
            )
        return client, version


@dataclass(frozen=True, slots=True)
class _HistRequest:
    symbol: str
    start_date: str
    end_date: str
    timeout_seconds: float


class AkshareHistConnector:
    connector_code = AKSHARE_CONNECTOR_CODE
    connector_revision = AKSHARE_CONNECTOR_REVISION
    connector_version = AKSHARE_CONNECTOR_VERSION

    def __init__(
        self,
        *,
        transport: AkshareTransport,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(transport, AkshareTransport):
            raise TypeError("transport 必须实现 AkshareTransport。")
        self._transport = transport
        self._clock = clock or (lambda: datetime.now(UTC))

    def fetch(self, request: ConnectorRequest) -> RawEnvelope:
        self._validate_request_identity(request)
        hist_request = self._normalize_request(request)
        requested_at = self._now()
        remaining_seconds = (request.deadline - requested_at).total_seconds()
        if remaining_seconds <= 0:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=self._now(),
                body=b"",
                failure=classify_connector_failure(timed_out=True),
                protocol_status="sdk:deadline_expired",
                schema_fingerprint=None,
            )
        sdk_request = AkshareSdkRequest(
            api_name="stock_zh_a_hist",
            symbol=hist_request.symbol,
            start_date=hist_request.start_date,
            end_date=hist_request.end_date,
            period="daily",
            adjust="",
            timeout_seconds=min(hist_request.timeout_seconds, remaining_seconds),
        )
        try:
            response = self._transport.execute(sdk_request)
        except TimeoutError:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=self._now(),
                body=b"",
                failure=classify_connector_failure(timed_out=True),
                protocol_status="sdk:timeout",
                schema_fingerprint=None,
            )
        except AkshareTransportError as exc:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=self._now(),
                body=b"",
                failure=ConnectorFailure(
                    error_code=exc.error_code,
                    safe_code=exc.safe_code,
                    retryable=exc.retryable,
                    retry_after_seconds=exc.retry_after_seconds,
                ),
                protocol_status=exc.protocol_status,
                schema_fingerprint=exc.schema_fingerprint,
                retry_after_seconds=exc.retry_after_seconds,
            )
        except Exception:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=self._now(),
                body=b"",
                failure=classify_connector_failure(safe_code="transport_contract_failed"),
                protocol_status="sdk:transport_failed",
                schema_fingerprint=None,
            )
        responded_at = self._now()
        if len(response.body) > _MAX_RESPONSE_BYTES:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=b"",
                failure=ConnectorFailure(
                    error_code=RunErrorCode.SOURCE_UNAVAILABLE,
                    safe_code="response_too_large",
                    retryable=False,
                ),
                protocol_status="sdk:response_too_large",
                schema_fingerprint=None,
            )
        if response.sdk_version != AKSHARE_SUPPORTED_SDK_VERSION:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=response.body,
                failure=classify_connector_failure(
                    schema_changed=True,
                    safe_code="sdk_version_changed",
                ),
                protocol_status="sdk:version_changed",
                schema_fingerprint=stable_hash(
                    {
                        "format": "akshare_sdk_version_v1",
                        "sdk_version": response.sdk_version,
                    }
                ),
            )
        return self._parse_response(
            request,
            hist_request,
            requested_at=requested_at,
            responded_at=responded_at,
            body=response.body,
            resolved_api_name=response.resolved_api_name,
        )

    def _parse_response(
        self,
        request: ConnectorRequest,
        hist_request: _HistRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        body: bytes,
        resolved_api_name: str,
    ) -> RawEnvelope:
        try:
            payload = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=body,
                failure=classify_connector_failure(safe_code="invalid_json"),
                protocol_status="sdk:invalid_json",
                schema_fingerprint=None,
            )
        if not isinstance(payload, Mapping):
            return self._invalid_payload(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=body,
                safe_code="invalid_envelope",
            )
        if set(payload) != {"columns", "data"}:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=body,
                failure=classify_connector_failure(
                    schema_changed=True,
                    safe_code="split_envelope_changed",
                ),
                protocol_status="sdk:schema_changed",
                schema_fingerprint=stable_hash(
                    {
                        "format": "akshare_pandas_split_v1",
                        "keys": tuple(sorted(str(key) for key in payload)),
                    }
                ),
            )
        columns = payload.get("columns")
        rows = payload.get("data")
        if columns == [] and rows == []:
            return self._success_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=body,
                rows=[],
                source_event_at=None,
                resolved_api_name=resolved_api_name,
            )
        observed_schema_hash = _observed_schema_hash(
            columns,
            rows,
            expected_symbol=hist_request.symbol,
            start_date=hist_request.start_date,
            end_date=hist_request.end_date,
        )
        valid_rows = _valid_rows(
            columns,
            rows,
            expected_symbol=hist_request.symbol,
            start_date=hist_request.start_date,
            end_date=hist_request.end_date,
        )
        if valid_rows is None:
            return self._failed_envelope(
                request,
                hist_request,
                requested_at=requested_at,
                responded_at=responded_at,
                body=body,
                failure=classify_connector_failure(
                    schema_changed=True,
                    safe_code="hist_schema_changed",
                ),
                protocol_status="sdk:schema_changed",
                schema_fingerprint=observed_schema_hash,
            )
        return self._success_envelope(
            request,
            hist_request,
            requested_at=requested_at,
            responded_at=responded_at,
            body=body,
            rows=valid_rows,
            source_event_at=_source_event_at(valid_rows),
            resolved_api_name=resolved_api_name,
        )

    def _success_envelope(
        self,
        request: ConnectorRequest,
        hist_request: _HistRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        body: bytes,
        rows: list[list[object]],
        source_event_at: datetime | None,
        resolved_api_name: str = "stock_zh_a_hist",
    ) -> RawEnvelope:
        row_count = len(rows)
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary=_request_summary(
                hist_request,
                resolved_api_name=resolved_api_name,
            ),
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
            acquired_at=self._now(),
            source_event_at=source_event_at,
            protocol_status=(
                "sdk:ok" if resolved_api_name == "stock_zh_a_hist" else "sdk:ok:fallback"
            ),
            status=(RawEnvelopeStatus.EMPTY if row_count == 0 else RawEnvelopeStatus.COMPLETE),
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
            rate_limit=_rate_limit_evidence(),
            source_checksum=None,
            schema_fingerprint=AKSHARE_HIST_SCHEMA_HASH,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=None,
            body=(body,),
        )

    def _invalid_payload(
        self,
        request: ConnectorRequest,
        hist_request: _HistRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        body: bytes,
        safe_code: str,
    ) -> RawEnvelope:
        return self._failed_envelope(
            request,
            hist_request,
            requested_at=requested_at,
            responded_at=responded_at,
            body=body,
            failure=classify_connector_failure(safe_code=safe_code),
            protocol_status="sdk:invalid_payload",
            schema_fingerprint=None,
        )

    def _failed_envelope(
        self,
        request: ConnectorRequest,
        hist_request: _HistRequest,
        *,
        requested_at: datetime,
        responded_at: datetime,
        body: bytes,
        failure: ConnectorFailure,
        protocol_status: str,
        schema_fingerprint: ContentHash | None,
        retry_after_seconds: int | None = None,
    ) -> RawEnvelope:
        return RawEnvelope(
            source_id=request.source_id,
            source_stream_id=request.source_stream_id,
            request_fingerprint=request.fingerprint,
            request_summary=_request_summary(hist_request),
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
            rate_limit=_rate_limit_evidence(retry_after_seconds=retry_after_seconds),
            source_checksum=None,
            schema_fingerprint=schema_fingerprint,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=failure,
            body=(body,),
        )

    def _normalize_request(self, request: ConnectorRequest) -> _HistRequest:
        if request.page_cursor:
            raise AkshareConnectorError(
                "stock_zh_a_hist 不支持分页游标；每次请求一个有界日期范围。"
            )
        if request.credentials.keys:
            raise AkshareConnectorError("AKShare public Connector 不接受运行期凭证。")
        parameters = dict(request.parameters)
        if set(parameters) != {"symbol", "start_date", "end_date"}:
            raise AkshareConnectorError(
                "stock_zh_a_hist 必须且只能提供 symbol/start_date/end_date。"
            )
        symbol = parameters["symbol"]
        start_date = parameters["start_date"]
        end_date = parameters["end_date"]
        if not isinstance(symbol, str) or _SYMBOL_PATTERN.fullmatch(symbol) is None:
            raise AkshareConnectorError("symbol 必须是 6 位 AKShare 股票代码。")
        start = _parse_compact_date(start_date, field_name="start_date")
        end = _parse_compact_date(end_date, field_name="end_date")
        if end < start:
            raise AkshareConnectorError("end_date 不能早于 start_date。")
        if (end - start).days + 1 > _MAX_RANGE_DAYS:
            raise AkshareConnectorError("stock_zh_a_hist 单次日期范围不能超过 366 天。")
        config = request.config
        if set(config) - {"timeout_seconds"}:
            raise AkshareConnectorError("AKShare Connector 包含未声明配置。")
        timeout_seconds = config.get("timeout_seconds", 30)
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 0 < timeout_seconds <= 120
        ):
            raise AkshareConnectorError("timeout_seconds 必须在 (0, 120]。")
        return _HistRequest(
            symbol=symbol,
            start_date=cast(str, start_date),
            end_date=cast(str, end_date),
            timeout_seconds=float(timeout_seconds),
        )

    @staticmethod
    def _validate_request_identity(request: ConnectorRequest) -> None:
        if (
            request.connector_code != AKSHARE_CONNECTOR_CODE
            or request.connector_revision != AKSHARE_CONNECTOR_REVISION
            or request.stream_key != AKSHARE_HIST_STREAM_KEY
            or request.stream_revision != AKSHARE_HIST_STREAM_REVISION
            or request.expected_schema_hash != AKSHARE_HIST_SCHEMA_HASH
        ):
            raise AkshareConnectorError("ConnectorRequest 与 AKShare stock_zh_a_hist 定义不一致。")

    def _now(self) -> datetime:
        value = self._clock()
        _validate_aware(value, field_name="clock")
        return value


def akshare_connector_definition() -> SourceConnector:
    return SourceConnector(
        code=AKSHARE_CONNECTOR_CODE,
        revision=AKSHARE_CONNECTOR_REVISION,
        implementation_ref=AKSHARE_IMPLEMENTATION_REF,
        connector_version=AKSHARE_CONNECTOR_VERSION,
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
                "timeout_seconds": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": 120,
                }
            },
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


def akshare_hist_stream_definition() -> StreamDefinition:
    date_property = {"type": "string", "pattern": "^[0-9]{8}$"}
    return StreamDefinition(
        id="d1000000-0000-0000-0000-000000000002",
        connector_code=AKSHARE_CONNECTOR_CODE,
        connector_revision=AKSHARE_CONNECTOR_REVISION,
        stream_key=AKSHARE_HIST_STREAM_KEY,
        revision=AKSHARE_HIST_STREAM_REVISION,
        capability_code=CapabilityCode("equity_daily_bar"),
        request_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "pattern": "^[0-9]{6}$",
                },
                "start_date": date_property,
                "end_date": date_property,
            },
            "required": ["symbol", "start_date", "end_date"],
            "additionalProperties": False,
        },
        response_schema_hash=AKSHARE_HIST_SCHEMA_HASH,
        pagination_mode=PaginationMode.NONE,
        page_limit=None,
        default_rate_limit_policy={
            "requests": 1,
            "window_seconds": 1,
            "scope": "per_source",
            "evidence_source": "platform_safety_policy",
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


def _should_try_hist_fallback(exc: Exception) -> bool:
    """仅在网络连接被拒绝或中断时切换上游，避免绕过限流与权限控制。"""

    class_names = {cls.__name__.lower() for cls in type(exc).__mro__}
    return bool(
        class_names
        & {
            "chunkedencodingerror",
            "connectionerror",
            "contentdecodingerror",
            "proxyerror",
            "remotedisconnected",
            "sslerror",
        }
    )


def _raise_translated_sdk_exception(exc: Exception) -> None:
    translated = _translate_sdk_exception(exc)
    if translated is None:
        raise TimeoutError from None
    raise translated from None


def _tencent_symbol(symbol: str) -> str:
    if symbol.startswith("6"):
        return f"sh{symbol}"
    if symbol.startswith(("0", "3")):
        return f"sz{symbol}"
    raise AkshareTransportError(
        "sdk_fallback_symbol_unsupported",
        retryable=False,
        protocol_status="sdk:fallback_symbol_unsupported",
    )


def _normalize_tencent_hist_payload(payload: object, *, symbol: str) -> object:
    """把 AKShare 腾讯历史行情列对齐到当前原始行情契约，并保留缺失字段。"""

    columns = getattr(payload, "columns", None)
    if not isinstance(columns, Iterable) or isinstance(
        columns,
        (str, bytes, Mapping),
    ):
        raise AkshareTransportError(
            "sdk_fallback_payload_changed",
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            retryable=False,
            protocol_status="sdk:fallback_payload_changed",
            schema_fingerprint=stable_hash(
                {
                    "format": "akshare_tencent_payload_v1",
                    "payload_type": type(payload).__name__,
                }
            ),
        )
    source_columns = tuple(str(column) for column in columns)
    if source_columns not in {
        _AKSHARE_TENCENT_HIST_LEGACY_COLUMNS,
        _AKSHARE_TENCENT_HIST_COLUMNS,
    }:
        raise AkshareTransportError(
            "sdk_fallback_schema_changed",
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            retryable=False,
            protocol_status="sdk:fallback_schema_changed",
            schema_fingerprint=stable_hash(
                {
                    "format": "akshare_tencent_payload_v1",
                    "columns": source_columns,
                }
            ),
        )
    copier = getattr(payload, "copy", None)
    renamer = getattr(payload, "rename", None)
    if not callable(copier) or not callable(renamer):
        raise AkshareTransportError(
            "sdk_fallback_payload_changed",
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            retryable=False,
            protocol_status="sdk:fallback_payload_changed",
            schema_fingerprint=stable_hash(
                {
                    "format": "akshare_tencent_payload_v1",
                    "payload_type": type(payload).__name__,
                }
            ),
        )
    frame = cast(Any, copier())
    column_mapping = {
        "date": "日期",
        "open": "开盘",
        "close": "收盘",
        "high": "最高",
        "low": "最低",
    }
    if source_columns == _AKSHARE_TENCENT_HIST_COLUMNS:
        column_mapping.update(
            {
                "volume": "成交量",
                "amount": "成交额",
                "turnover": "换手率",
            }
        )
    else:
        # 旧版接口只有 amount，且该列表示成交量，而不是当前版本中的成交额。
        column_mapping["amount"] = "成交量"
    frame = frame.rename(columns=column_mapping)
    frame["股票代码"] = symbol
    if source_columns == _AKSHARE_TENCENT_HIST_COLUMNS:
        # 腾讯接口返回小数形式（0.0034），主接口的换手率契约使用百分数（0.34）。
        frame["换手率"] = frame["换手率"] * 100
    for column in ("成交额", "振幅", "涨跌幅", "涨跌额", "换手率"):
        if column not in frame.columns:
            frame[column] = None
    return frame[list(AKSHARE_HIST_COLUMNS)]


def _serialize_sdk_payload(payload: object) -> bytes:
    columns = getattr(payload, "columns", None)
    serializer = getattr(payload, "to_json", None)
    if (
        not isinstance(columns, Iterable)
        or isinstance(columns, (str, bytes, Mapping))
        or not callable(serializer)
    ):
        raise AkshareTransportError(
            "sdk_payload_changed",
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            retryable=False,
            protocol_status="sdk:payload_changed",
            schema_fingerprint=stable_hash(
                {
                    "format": "akshare_sdk_payload_v1",
                    "payload_type": type(payload).__name__,
                }
            ),
        )
    result = cast(Callable[..., object], serializer)(
        orient="split",
        index=False,
        date_format="iso",
        date_unit="us",
        force_ascii=False,
    )
    if not isinstance(result, str):
        raise AkshareTransportError(
            "sdk_serialization_changed",
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            retryable=False,
            protocol_status="sdk:serialization_changed",
            schema_fingerprint=stable_hash(
                {
                    "format": "akshare_sdk_serialization_v1",
                    "result_type": type(result).__name__,
                }
            ),
        )
    return f"{result.rstrip()}\n".encode()


def _translate_sdk_exception(exc: Exception) -> AkshareTransportError | None:
    class_name = type(exc).__name__.lower()
    if "timeout" in class_name:
        return None
    status_code = _exception_status_code(exc)
    retry_after_seconds = _exception_retry_after(exc)
    if status_code is not None:
        failure = classify_connector_failure(
            protocol_status=status_code,
            retry_after_seconds=retry_after_seconds,
        )
        return AkshareTransportError(
            failure.safe_code,
            error_code=failure.error_code,
            retryable=failure.retryable,
            retry_after_seconds=retry_after_seconds,
            protocol_status=f"sdk:http:{status_code}",
        )
    if isinstance(exc, (KeyError, IndexError, TypeError)):
        return AkshareTransportError(
            "sdk_response_changed",
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            retryable=False,
            protocol_status="sdk:response_changed",
            schema_fingerprint=stable_hash(
                {
                    "format": "akshare_sdk_exception_v1",
                    "exception_type": type(exc).__name__,
                }
            ),
        )
    return AkshareTransportError("sdk_request_failed")


def _exception_status_code(exc: Exception) -> int | None:
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    if isinstance(value, bool) or not isinstance(value, int) or not 400 <= value <= 599:
        return None
    return value


def _exception_retry_after(exc: Exception) -> int | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if not isinstance(headers, Mapping):
        return None
    value = headers.get("retry-after")
    if not isinstance(value, str) or not value.isdecimal():
        return None
    parsed = int(value)
    return parsed if parsed <= 2_147_483_647 else None


def _valid_rows(
    columns: object,
    rows: object,
    *,
    expected_symbol: str,
    start_date: str,
    end_date: str,
) -> list[list[object]] | None:
    if (
        not isinstance(columns, list)
        or any(not isinstance(column, str) for column in columns)
        or tuple(columns) != AKSHARE_HIST_COLUMNS
        or not isinstance(rows, list)
    ):
        return None
    start = _parse_compact_date(start_date, field_name="start_date")
    end = _parse_compact_date(end_date, field_name="end_date")
    valid_rows: list[list[object]] = []
    for row in rows:
        row_date = _date_value(row[0]) if isinstance(row, list) and row else None
        if (
            not isinstance(row, list)
            or len(row) != len(AKSHARE_HIST_COLUMNS)
            or row_date is None
            or not start <= row_date <= end
            or row[1] != expected_symbol
            or any(not _is_optional_number(value) for value in row[2:])
        ):
            return None
        valid_rows.append(row)
    return valid_rows


def _observed_schema_hash(
    columns: object,
    rows: object,
    *,
    expected_symbol: str,
    start_date: str,
    end_date: str,
) -> ContentHash:
    if isinstance(columns, list) and all(isinstance(column, str) for column in columns):
        column_values: object = tuple(columns)
    else:
        column_values = {"invalid_type": type(columns).__name__}
    evidence: dict[str, object] = {
        "format": "akshare_pandas_split_v1",
        "columns": column_values,
    }
    if (
        _valid_rows(
            columns,
            rows,
            expected_symbol=expected_symbol,
            start_date=start_date,
            end_date=end_date,
        )
        is None
    ):
        evidence["row_contract"] = {
            "valid": False,
            "rows_type": type(rows).__name__,
        }
    return stable_hash(evidence)


def _date_value(value: object) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _is_optional_number(value: object) -> bool:
    return value is None or (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and (not isinstance(value, float) or math.isfinite(value))
    )


def _source_event_at(rows: list[list[object]]) -> datetime | None:
    dates: list[date] = []
    for row in rows:
        value = row[0]
        assert isinstance(value, str)
        dates.append(date.fromisoformat(value[:10]))
    if not dates:
        return None
    latest = max(dates)
    return datetime(latest.year, latest.month, latest.day, tzinfo=_SHANGHAI)


def _request_summary(
    request: _HistRequest,
    *,
    resolved_api_name: str = "stock_zh_a_hist",
) -> Mapping[str, object]:
    return MappingProxyType(
        {
            "api_name": "stock_zh_a_hist",
            "resolved_api_name": resolved_api_name,
            "symbol": request.symbol,
            "start_date": request.start_date,
            "end_date": request.end_date,
            "period": "daily",
            "adjust": "",
        }
    )


def _rate_limit_evidence(
    *,
    retry_after_seconds: int | None = None,
) -> RateLimitEvidence:
    return RateLimitEvidence(
        limit=None,
        remaining=None,
        reset_at=None,
        retry_after_seconds=retry_after_seconds,
        scope=None,
    )


def _parse_compact_date(value: object, *, field_name: str) -> date:
    if not isinstance(value, str) or _DATE_PATTERN.fullmatch(value) is None:
        raise AkshareConnectorError(f"{field_name} 必须是 YYYYMMDD。")
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise AkshareConnectorError(f"{field_name} 不是有效日期。") from None


def _validate_aware(value: datetime, *, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带明确时区。")
