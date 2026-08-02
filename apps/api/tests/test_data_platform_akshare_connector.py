from __future__ import annotations

import ast
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from app.application.data import (
    ConnectorContractRunner,
    ConnectorCredentials,
    ConnectorFixtureExpectation,
    ConnectorRegistry,
    ConnectorRequest,
    RawEnvelopeStatus,
)
from app.domain.data import (
    CapabilityCode,
    ConnectorCode,
    ContentHash,
    PaginationMode,
    RunErrorCode,
    StreamKey,
)
from app.infrastructure.data import (
    AKSHARE_CONNECTOR_CODE,
    AKSHARE_HIST_COLUMNS,
    AKSHARE_HIST_SCHEMA_HASH,
    AKSHARE_HIST_STREAM_KEY,
    AKSHARE_SUPPORTED_SDK_VERSION,
    AkshareConnectorError,
    AkshareHistConnector,
    AkshareSdkRequest,
    AkshareSdkResponse,
    AkshareSdkTransport,
    AkshareTransportError,
    akshare_connector_definition,
    akshare_hist_stream_definition,
    tushare_daily_stream_definition,
)
from app.infrastructure.data.akshare_api_catalog import (
    akshare_supported_api_names,
    resolve_akshare_api,
)

API_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = API_ROOT / "tests/fixtures/data_platform/akshare/stock_zh_a_hist"
NOW = datetime(2026, 7, 29, 19, tzinfo=UTC)
SOURCE_ID = "e2000000-0000-0000-0000-000000000001"
SOURCE_STREAM_ID = "e3000000-0000-0000-0000-000000000001"


def test_complete_catalog_is_available_in_local_sdk() -> None:
    import akshare

    api_names = akshare_supported_api_names()
    assert len(api_names) == 1094
    assert {
        "stock_zh_a_hist",
        "futures_zh_spot",
        "bond_zh_hs_spot",
        "fund_etf_spot_em",
        "stock_zh_index_spot_em",
        "macro_cnbs",
        "tool_trade_date_hist_sina",
    } <= api_names
    assert [name for name in api_names if not callable(resolve_akshare_api(akshare, name))] == []
    assert resolve_akshare_api(akshare, "stock_zh_a_tick_tx").__name__ == (
        "stock_zh_a_tick_tx_js"
    )
    assert akshare.__version__ == AKSHARE_SUPPORTED_SDK_VERSION


def test_transport_does_not_expose_generic_package_api_proxy() -> None:
    assert not hasattr(AkshareSdkTransport, "execute_supported_api")


def fixture_bytes(name: str) -> bytes:
    return (FIXTURE_ROOT / name).read_bytes()


def sha256(value: bytes) -> ContentHash:
    return ContentHash(f"sha256:{hashlib.sha256(value).hexdigest()}")


class TickClock:
    def __init__(self, current: datetime = NOW) -> None:
        self.current = current

    def __call__(self) -> datetime:
        value = self.current
        self.current += timedelta(milliseconds=10)
        return value


class StaticTransport:
    def __init__(
        self,
        response: AkshareSdkResponse | None = None,
        error: BaseException | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.requests: list[AkshareSdkRequest] = []

    def execute(self, request: AkshareSdkRequest) -> AkshareSdkResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def connector_request(
    *,
    parameters: dict[str, object] | None = None,
    page_cursor: dict[str, object] | None = None,
    config: dict[str, object] | None = None,
    credentials: ConnectorCredentials | None = None,
) -> ConnectorRequest:
    return ConnectorRequest(
        request_id="e4000000-0000-0000-0000-000000000001",
        source_id=SOURCE_ID,
        source_stream_id=SOURCE_STREAM_ID,
        connector_code=AKSHARE_CONNECTOR_CODE,
        connector_revision=1,
        stream_key=AKSHARE_HIST_STREAM_KEY,
        stream_revision=1,
        parameters=(
            {
                "symbol": "600000",
                "start_date": "20260727",
                "end_date": "20260728",
            }
            if parameters is None
            else parameters
        ),
        page_cursor={} if page_cursor is None else page_cursor,
        expected_schema_hash=AKSHARE_HIST_SCHEMA_HASH,
        config={"timeout_seconds": 10} if config is None else config,
        credentials=credentials or ConnectorCredentials({}),
        deadline=NOW + timedelta(seconds=30),
    )


def expectation(
    *,
    name: str,
    body: bytes,
    status: RawEnvelopeStatus,
    protocol_status: str,
    row_count: int | None,
    error_code: RunErrorCode | None = None,
) -> ConnectorFixtureExpectation:
    return ConnectorFixtureExpectation(
        name=name,
        status=status,
        error_code=error_code,
        protocol_status=protocol_status,
        row_count=row_count,
        has_more=False,
        body_sha256=sha256(body),
        body_size=len(body),
    )


def test_published_definitions_share_capability_but_keep_source_contracts_distinct() -> None:
    connector = akshare_connector_definition()
    stream = akshare_hist_stream_definition()
    tushare_stream = tushare_daily_stream_definition()

    assert connector.code == ConnectorCode("akshare")
    assert connector.implementation_ref.value == "akshare_sdk_connector"
    assert connector.connector_version == "1.0.0"
    assert stream.connector_code == connector.code
    assert stream.stream_key == StreamKey("stock_zh_a_hist")
    assert stream.capability_code == CapabilityCode("equity_daily_bar")
    assert stream.capability_code == tushare_stream.capability_code
    assert stream.response_schema_hash != tushare_stream.response_schema_hash
    assert stream.pagination_mode is PaginationMode.NONE
    assert stream.page_limit is None
    assert stream.default_rate_limit_policy["requests"] == 1
    assert connector.credential_schema["properties"] == {}
    assert AKSHARE_SUPPORTED_SDK_VERSION == "1.18.81"
    assert AKSHARE_HIST_COLUMNS == (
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


def test_complete_fixture_preserves_source_specific_raw_and_no_pagination() -> None:
    body = fixture_bytes("complete.json")
    transport = StaticTransport(AkshareSdkResponse(body, AKSHARE_SUPPORTED_SDK_VERSION))
    report = ConnectorContractRunner().run(
        connector=AkshareHistConnector(transport=transport, clock=TickClock()),
        stream=akshare_hist_stream_definition(),
        request=connector_request(),
        expectation=expectation(
            name="hist_complete",
            body=body,
            status=RawEnvelopeStatus.COMPLETE,
            protocol_status="sdk:ok",
            row_count=2,
        ),
    )

    assert report.envelope.pagination.request_cursor == {}
    assert report.envelope.pagination.next_cursor == {}
    assert report.envelope.source_request_id is None
    assert report.envelope.source_event_at is not None
    assert report.envelope.source_event_at.isoformat() == "2026-07-28T00:00:00+08:00"
    assert report.envelope.quota.request_units == 1
    assert report.envelope.quota.row_units == 2
    assert "股票代码" in body.decode()
    assert "ts_code" not in body.decode()
    sent = transport.requests[0]
    assert sent.api_name == "stock_zh_a_hist"
    assert sent.symbol == "600000"
    assert sent.period == "daily"
    assert sent.adjust == ""
    assert sent.start_date == "20260727"
    assert sent.end_date == "20260728"


def test_empty_dataframe_fixture_is_a_valid_empty_delivery() -> None:
    body = fixture_bytes("empty.json")
    report = ConnectorContractRunner().run(
        connector=AkshareHistConnector(
            transport=StaticTransport(AkshareSdkResponse(body, AKSHARE_SUPPORTED_SDK_VERSION)),
            clock=TickClock(),
        ),
        stream=akshare_hist_stream_definition(),
        request=connector_request(),
        expectation=expectation(
            name="hist_empty",
            body=body,
            status=RawEnvelopeStatus.EMPTY,
            protocol_status="sdk:ok",
            row_count=0,
        ),
    )
    assert report.envelope.schema_fingerprint == AKSHARE_HIST_SCHEMA_HASH


def test_error_suite_uses_same_platform_semantics_as_tushare() -> None:
    drift = fixture_bytes("schema_drift.json")
    fixtures = (
        (
            StaticTransport(
                error=AkshareTransportError(
                    "http_403",
                    error_code=RunErrorCode.PERMISSION_DENIED,
                    retryable=False,
                    protocol_status="sdk:http:403",
                )
            ),
            expectation(
                name="hist_permission",
                body=b"",
                status=RawEnvelopeStatus.FAILED,
                protocol_status="sdk:http:403",
                row_count=None,
                error_code=RunErrorCode.PERMISSION_DENIED,
            ),
        ),
        (
            StaticTransport(
                error=AkshareTransportError(
                    "http_429",
                    error_code=RunErrorCode.RATE_LIMITED,
                    retryable=True,
                    retry_after_seconds=30,
                    protocol_status="sdk:http:429",
                )
            ),
            expectation(
                name="hist_rate_limit",
                body=b"",
                status=RawEnvelopeStatus.FAILED,
                protocol_status="sdk:http:429",
                row_count=None,
                error_code=RunErrorCode.RATE_LIMITED,
            ),
        ),
        (
            StaticTransport(error=TimeoutError("must-not-leak")),
            expectation(
                name="hist_timeout",
                body=b"",
                status=RawEnvelopeStatus.FAILED,
                protocol_status="sdk:timeout",
                row_count=None,
                error_code=RunErrorCode.SOURCE_UNAVAILABLE,
            ),
        ),
        (
            StaticTransport(AkshareSdkResponse(drift, AKSHARE_SUPPORTED_SDK_VERSION)),
            expectation(
                name="hist_schema_drift",
                body=drift,
                status=RawEnvelopeStatus.FAILED,
                protocol_status="sdk:schema_changed",
                row_count=None,
                error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            ),
        ),
    )

    reports = tuple(
        ConnectorContractRunner().run(
            connector=AkshareHistConnector(
                transport=transport,
                clock=TickClock(),
            ),
            stream=akshare_hist_stream_definition(),
            request=connector_request(),
            expectation=frozen_expectation,
        )
        for transport, frozen_expectation in fixtures
    )
    assert reports[1].envelope.failure is not None
    assert reports[1].envelope.failure.retry_after_seconds == 30
    assert reports[1].envelope.rate_limit.retry_after_seconds == 30
    assert reports[2].envelope.failure is not None
    assert reports[2].envelope.failure.safe_code == "transport_timeout"
    assert "must-not-leak" not in repr(reports[2].envelope.failure)
    assert reports[3].envelope.schema_fingerprint != AKSHARE_HIST_SCHEMA_HASH


def test_request_is_bounded_and_rejects_cursor_credentials_and_unknown_config() -> None:
    transport = StaticTransport(
        AkshareSdkResponse(
            fixture_bytes("empty.json"),
            AKSHARE_SUPPORTED_SDK_VERSION,
        )
    )
    connector = AkshareHistConnector(transport=transport, clock=TickClock())
    invalid_requests = (
        connector_request(
            parameters={
                "symbol": "600000.SH",
                "start_date": "20260727",
                "end_date": "20260728",
            }
        ),
        connector_request(
            parameters={
                "symbol": "600000",
                "start_date": "20260230",
                "end_date": "20260728",
            }
        ),
        connector_request(
            parameters={
                "symbol": "600000",
                "start_date": "20250101",
                "end_date": "20260728",
            }
        ),
        connector_request(page_cursor={"offset": 1}),
        connector_request(credentials=ConnectorCredentials({"access_token": "not-allowed"})),
        connector_request(config={"timeout_seconds": 10, "base_url": "https://evil.invalid"}),
    )
    for invalid in invalid_requests:
        with pytest.raises(AkshareConnectorError):
            connector.fetch(invalid)
    assert transport.requests == []


def test_registry_resolves_new_akshare_implementation_only() -> None:
    transport = StaticTransport(
        AkshareSdkResponse(
            fixture_bytes("empty.json"),
            AKSHARE_SUPPORTED_SDK_VERSION,
        )
    )
    registry = ConnectorRegistry()
    definition = akshare_connector_definition()
    registry.register(
        definition.implementation_ref,
        lambda: AkshareHistConnector(transport=transport, clock=TickClock()),
    )
    registry.seal()

    resolved = registry.resolve(definition)
    assert isinstance(resolved, AkshareHistConnector)
    assert resolved.connector_code == AKSHARE_CONNECTOR_CODE


class FixtureFrame:
    columns = list(AKSHARE_HIST_COLUMNS)

    def __init__(self, body: bytes) -> None:
        self.body = body
        self.calls: list[dict[str, object]] = []

    def to_json(self, **kwargs: object) -> str:
        self.calls.append(kwargs)
        return self.body.decode()


class FixtureClient:
    __version__ = AKSHARE_SUPPORTED_SDK_VERSION

    def __init__(self, frame: object) -> None:
        self.frame = frame
        self.calls: list[dict[str, object]] = []

    def stock_zh_a_hist(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        return self.frame


def test_sdk_transport_serializes_dataframe_with_frozen_parameters_without_network() -> None:
    body = fixture_bytes("complete.json")
    frame = FixtureFrame(body)
    client = FixtureClient(frame)
    transport = AkshareSdkTransport(client)
    request = AkshareSdkRequest(
        api_name="stock_zh_a_hist",
        symbol="600000",
        start_date="20260727",
        end_date="20260728",
        period="daily",
        adjust="",
        timeout_seconds=10,
    )
    response = transport.execute(request)

    assert response.body == body
    assert response.sdk_version == AKSHARE_SUPPORTED_SDK_VERSION
    assert client.calls == [
        {
            "symbol": "600000",
            "period": "daily",
            "start_date": "20260727",
            "end_date": "20260728",
            "adjust": "",
            "timeout": 10,
        }
    ]
    assert frame.calls == [
        {
            "orient": "split",
            "index": False,
            "date_format": "iso",
            "date_unit": "us",
            "force_ascii": False,
        }
    ]


def test_sdk_transport_accepts_real_pandas_dataframe_without_network() -> None:
    body = fixture_bytes("complete.json")
    payload = json.loads(body)
    frame = pd.DataFrame(payload["data"], columns=payload["columns"])
    frame["日期"] = pd.to_datetime(frame["日期"])
    client = FixtureClient(frame)
    response = AkshareSdkTransport(client).execute(
        AkshareSdkRequest(
            api_name="stock_zh_a_hist",
            symbol="600000",
            start_date="20260727",
            end_date="20260728",
            period="daily",
            adjust="",
            timeout_seconds=10,
        )
    )
    assert response.body == body


def test_sdk_transport_falls_back_to_tencent_when_eastmoney_disconnects() -> None:
    class FallbackClient:
        __version__ = AKSHARE_SUPPORTED_SDK_VERSION

        def __init__(self) -> None:
            self.primary_calls: list[dict[str, object]] = []
            self.fallback_calls: list[dict[str, object]] = []

        def stock_zh_a_hist(self, **kwargs: object) -> object:
            self.primary_calls.append(kwargs)
            raise ConnectionError("不应泄露的东财断连详情")

        def stock_zh_a_hist_tx(self, **kwargs: object) -> object:
            self.fallback_calls.append(kwargs)
            return pd.DataFrame(
                [
                    {
                        "date": "2026-07-27",
                        "open": 10.1,
                        "close": 10.2,
                        "high": 10.3,
                        "low": 10.0,
                        "volume": 123400.0,
                        "turnover": 0.0042,
                        "amount": 1258700.0,
                    }
                ]
            )

    client = FallbackClient()
    request = AkshareSdkRequest(
        api_name="stock_zh_a_hist",
        symbol="600000",
        start_date="20260727",
        end_date="20260727",
        period="daily",
        adjust="",
        timeout_seconds=10,
    )

    response = AkshareSdkTransport(client).execute(request)
    payload = json.loads(response.body)

    assert response.resolved_api_name == "stock_zh_a_hist_tx"
    assert client.fallback_calls == [
        {
            "symbol": "sh600000",
            "start_date": "20260727",
            "end_date": "20260727",
            "adjust": "",
            "timeout": 10,
        }
    ]
    assert payload["columns"] == list(AKSHARE_HIST_COLUMNS)
    assert payload["data"] == [
        [
            "2026-07-27",
            "600000",
            10.1,
            10.2,
            10.3,
            10.0,
            123400.0,
            1258700.0,
            None,
            None,
            None,
            0.42,
        ]
    ]

    envelope = AkshareHistConnector(
        transport=StaticTransport(response=response),
        clock=TickClock(),
    ).fetch(
        connector_request(
            parameters={
                "symbol": "600000",
                "start_date": "20260727",
                "end_date": "20260727",
            }
        )
    )
    assert envelope.status is RawEnvelopeStatus.COMPLETE
    assert envelope.protocol_status == "sdk:ok:fallback"
    assert envelope.request_summary["resolved_api_name"] == "stock_zh_a_hist_tx"


def test_sdk_transport_keeps_legacy_tencent_hist_payload_compatible() -> None:
    class LegacyFallbackClient:
        __version__ = AKSHARE_SUPPORTED_SDK_VERSION

        def stock_zh_a_hist(self, **_kwargs: object) -> object:
            raise ConnectionError("不应泄露的东财断连详情")

        def stock_zh_a_hist_tx(self, **_kwargs: object) -> object:
            return pd.DataFrame(
                [
                    {
                        "date": "2026-07-27",
                        "open": 10.1,
                        "close": 10.2,
                        "high": 10.3,
                        "low": 10.0,
                        "amount": 1234.0,
                    }
                ]
            )

    response = AkshareSdkTransport(LegacyFallbackClient()).execute(
        AkshareSdkRequest(
            api_name="stock_zh_a_hist",
            symbol="600000",
            start_date="20260727",
            end_date="20260727",
            period="daily",
            adjust="",
            timeout_seconds=10,
        )
    )

    payload = json.loads(response.body)
    assert payload["data"][0][6:] == [1234.0, None, None, None, None, None]


def test_sdk_transport_rejects_unknown_tencent_hist_schema() -> None:
    class ChangedFallbackClient:
        __version__ = AKSHARE_SUPPORTED_SDK_VERSION

        def stock_zh_a_hist(self, **_kwargs: object) -> object:
            raise ConnectionError("不应泄露的东财断连详情")

        def stock_zh_a_hist_tx(self, **_kwargs: object) -> object:
            return pd.DataFrame([{"unexpected": "value"}])

    with pytest.raises(AkshareTransportError) as captured:
        AkshareSdkTransport(ChangedFallbackClient()).execute(
            AkshareSdkRequest(
                api_name="stock_zh_a_hist",
                symbol="600000",
                start_date="20260727",
                end_date="20260727",
                period="daily",
                adjust="",
                timeout_seconds=10,
            )
        )

    assert captured.value.safe_code == "sdk_fallback_schema_changed"
    assert captured.value.error_code is RunErrorCode.SOURCE_SCHEMA_CHANGED


def test_sdk_transport_maps_http_and_timeout_without_leaking_exception_text() -> None:
    class Response:
        status_code = 429
        headers = {"retry-after": "20"}

    class UpstreamHttpError(Exception):
        response = Response()

    class RateLimitedClient:
        __version__ = AKSHARE_SUPPORTED_SDK_VERSION

        def stock_zh_a_hist(self, **_kwargs: object) -> object:
            raise UpstreamHttpError("private-upstream-body")

    request = AkshareSdkRequest(
        api_name="stock_zh_a_hist",
        symbol="600000",
        start_date="20260727",
        end_date="20260728",
        period="daily",
        adjust="",
        timeout_seconds=10,
    )
    with pytest.raises(AkshareTransportError) as captured:
        AkshareSdkTransport(RateLimitedClient()).execute(request)
    assert captured.value.error_code is RunErrorCode.RATE_LIMITED
    assert captured.value.retry_after_seconds == 20
    assert captured.value.protocol_status == "sdk:http:429"
    assert captured.value.__cause__ is None
    assert "private-upstream-body" not in str(captured.value)

    class ReadTimeout(Exception):
        pass

    class TimeoutClient:
        __version__ = AKSHARE_SUPPORTED_SDK_VERSION

        def stock_zh_a_hist(self, **_kwargs: object) -> object:
            raise ReadTimeout("private-timeout")

    with pytest.raises(TimeoutError) as timeout:
        AkshareSdkTransport(TimeoutClient()).execute(request)
    assert timeout.value.__cause__ is None
    assert "private-timeout" not in str(timeout.value)


def test_unexpected_transport_exception_becomes_safe_failed_envelope() -> None:
    envelope = AkshareHistConnector(
        transport=StaticTransport(error=RuntimeError("private-transport-detail")),
        clock=TickClock(),
    ).fetch(connector_request())
    assert envelope.status is RawEnvelopeStatus.FAILED
    assert envelope.failure is not None
    assert envelope.failure.safe_code == "transport_contract_failed"
    assert "private-transport-detail" not in repr(envelope.failure)


def test_sdk_version_change_is_explicit_schema_drift() -> None:
    class NewVersionClient(FixtureClient):
        __version__ = "1.18.64"

    body = fixture_bytes("complete.json")
    report = ConnectorContractRunner().run(
        connector=AkshareHistConnector(
            transport=AkshareSdkTransport(NewVersionClient(FixtureFrame(body))),
            clock=TickClock(),
        ),
        stream=akshare_hist_stream_definition(),
        request=connector_request(),
        expectation=expectation(
            name="hist_sdk_version_drift",
            body=b"",
            status=RawEnvelopeStatus.FAILED,
            protocol_status="sdk:version_changed",
            row_count=None,
            error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
        ),
    )
    assert report.envelope.failure is not None
    assert report.envelope.failure.safe_code == "sdk_version_changed"


def test_new_connector_has_no_legacy_provider_database_or_object_store_dependency() -> None:
    source_path = API_ROOT / "app/infrastructure/data/connectors/akshare.py"
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imports.add(node.module)

    assert not any(
        imported.startswith(
            (
                "app.datahub",
                "app.providers",
                "app.models",
                "sqlalchemy",
            )
        )
        for imported in imports
    )
    assert "importlib" not in imports
    assert "AKShareProvider" not in source
    assert "RawObjectStore" not in source
    assert "DataAsset" not in source
    assert "Session" not in source
