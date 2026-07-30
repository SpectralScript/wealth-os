from __future__ import annotations

import ast
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.application.data import (
    ConnectorContractRunner,
    ConnectorCredentials,
    ConnectorFixtureCase,
    ConnectorFixtureExpectation,
    ConnectorRegistry,
    ConnectorRequest,
    RawEnvelopeStatus,
)
from app.domain.data import (
    ConnectorCode,
    ContentHash,
    RunErrorCode,
    StreamKey,
)
from app.infrastructure.data import (
    TUSHARE_CONNECTOR_CODE,
    TUSHARE_DAILY_FIELDS,
    TUSHARE_DAILY_SCHEMA_HASH,
    TUSHARE_DAILY_STREAM_KEY,
    HttpxTushareTransport,
    TushareConnectorError,
    TushareDailyConnector,
    TushareHttpRequest,
    TushareHttpResponse,
    TushareTransportError,
    tushare_connector_definition,
    tushare_daily_stream_definition,
)

API_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = API_ROOT / "tests/fixtures/data_platform/tushare/daily"
NOW = datetime(2026, 7, 29, 18, tzinfo=UTC)
SOURCE_ID = "d2000000-0000-0000-0000-000000000001"
SOURCE_STREAM_ID = "d3000000-0000-0000-0000-000000000001"
TOKEN = "fixture-token-must-never-render"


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
        response: TushareHttpResponse | None = None,
        error: BaseException | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.requests: list[TushareHttpRequest] = []

    def execute(self, request: TushareHttpRequest) -> TushareHttpResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def connector_request(
    *,
    offset: int = 0,
    parameters: dict[str, object] | None = None,
    config: dict[str, object] | None = None,
    token: str = TOKEN,
) -> ConnectorRequest:
    return ConnectorRequest(
        request_id=f"d4000000-0000-0000-0000-{offset + 1:012d}",
        source_id=SOURCE_ID,
        source_stream_id=SOURCE_STREAM_ID,
        connector_code=TUSHARE_CONNECTOR_CODE,
        connector_revision=1,
        stream_key=TUSHARE_DAILY_STREAM_KEY,
        stream_revision=1,
        parameters=parameters or {"trade_date": "20260728"},
        page_cursor={"offset": offset},
        expected_schema_hash=TUSHARE_DAILY_SCHEMA_HASH,
        config=config
        or {
            "base_url": "https://api.tushare.pro",
            "page_size": 2,
            "timeout_seconds": 10,
        },
        credentials=ConnectorCredentials({"access_token": token}),
        deadline=NOW + timedelta(seconds=30),
    )


def expectation(
    *,
    name: str,
    body: bytes,
    status: RawEnvelopeStatus,
    protocol_status: str,
    row_count: int | None,
    has_more: bool = False,
    error_code: RunErrorCode | None = None,
) -> ConnectorFixtureExpectation:
    return ConnectorFixtureExpectation(
        name=name,
        status=status,
        error_code=error_code,
        protocol_status=protocol_status,
        row_count=row_count,
        has_more=has_more,
        body_sha256=sha256(body),
        body_size=len(body),
    )


def test_published_definitions_freeze_official_daily_contract() -> None:
    connector = tushare_connector_definition()
    stream = tushare_daily_stream_definition()

    assert connector.code == ConnectorCode("tushare")
    assert connector.implementation_ref.value == "tushare_http_connector"
    assert connector.connector_version == "1.0.0"
    assert stream.connector_code == connector.code
    assert stream.stream_key == StreamKey("daily")
    assert stream.response_schema_hash == TUSHARE_DAILY_SCHEMA_HASH
    assert stream.page_limit == 6000
    assert stream.default_rate_limit_policy["requests"] == 500
    assert TUSHARE_DAILY_FIELDS == (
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


def test_daily_pages_preserve_raw_body_and_emit_offset_checkpoint() -> None:
    page_1 = fixture_bytes("page_1.json")
    transport = StaticTransport(
        TushareHttpResponse(
            status_code=200,
            body=page_1,
            rate_limit_limit=500,
            rate_limit_remaining=499,
            rate_limit_reset_at=NOW + timedelta(minutes=1),
        )
    )
    connector = TushareDailyConnector(transport=transport, clock=TickClock())
    first_request = connector_request()
    first_report = ConnectorContractRunner().run(
        connector=connector,
        stream=tushare_daily_stream_definition(),
        request=first_request,
        expectation=expectation(
            name="daily_page_1",
            body=page_1,
            status=RawEnvelopeStatus.COMPLETE,
            protocol_status="http:200;provider:0",
            row_count=2,
            has_more=True,
        ),
    )

    assert first_report.envelope.pagination.next_cursor == {"offset": 2}
    assert first_report.envelope.source_request_id == "tushare-page-1"
    assert first_report.envelope.source_event_at is not None
    assert first_report.envelope.source_event_at.isoformat() == "2026-07-28T00:00:00+08:00"
    assert first_report.envelope.rate_limit.remaining == 499
    sent = transport.requests[0]
    assert sent.parameters["offset"] == 0
    assert sent.parameters["limit"] == 2
    assert sent.parameters["trade_date"] == "20260728"
    assert TOKEN not in repr(sent)
    assert TOKEN not in repr(first_report.envelope)
    assert TOKEN not in page_1.decode()

    page_2 = fixture_bytes("page_2.json")
    second_transport = StaticTransport(TushareHttpResponse(status_code=200, body=page_2))
    second_request = connector_request(offset=2)
    second_report = ConnectorContractRunner().run(
        connector=TushareDailyConnector(
            transport=second_transport,
            clock=TickClock(),
        ),
        stream=tushare_daily_stream_definition(),
        request=second_request,
        expectation=expectation(
            name="daily_page_2",
            body=page_2,
            status=RawEnvelopeStatus.COMPLETE,
            protocol_status="http:200;provider:0",
            row_count=1,
        ),
    )
    assert second_report.envelope.pagination.next_cursor == {}
    assert second_transport.requests[0].parameters["offset"] == 2


def test_offline_fixture_suite_covers_empty_permission_rate_limit_timeout_and_drift() -> None:
    empty = fixture_bytes("empty.json")
    denied = fixture_bytes("permission_denied.json")
    rate_limited = fixture_bytes("rate_limited.json")
    drift = fixture_bytes("schema_drift.json")
    fixtures = (
        (
            StaticTransport(TushareHttpResponse(200, empty)),
            expectation(
                name="daily_empty",
                body=empty,
                status=RawEnvelopeStatus.EMPTY,
                protocol_status="http:200;provider:0",
                row_count=0,
            ),
        ),
        (
            StaticTransport(TushareHttpResponse(200, denied)),
            expectation(
                name="daily_permission",
                body=denied,
                status=RawEnvelopeStatus.FAILED,
                protocol_status="http:200;provider:2002",
                row_count=None,
                error_code=RunErrorCode.PERMISSION_DENIED,
            ),
        ),
        (
            StaticTransport(
                TushareHttpResponse(
                    429,
                    rate_limited,
                    rate_limit_limit=500,
                    rate_limit_remaining=0,
                    retry_after_seconds=30,
                )
            ),
            expectation(
                name="daily_rate_limit",
                body=rate_limited,
                status=RawEnvelopeStatus.FAILED,
                protocol_status="http:429",
                row_count=None,
                error_code=RunErrorCode.RATE_LIMITED,
            ),
        ),
        (
            StaticTransport(error=TimeoutError("must-not-leak")),
            expectation(
                name="daily_timeout",
                body=b"",
                status=RawEnvelopeStatus.FAILED,
                protocol_status="transport:timeout",
                row_count=None,
                error_code=RunErrorCode.SOURCE_UNAVAILABLE,
            ),
        ),
        (
            StaticTransport(TushareHttpResponse(200, drift)),
            expectation(
                name="daily_schema_drift",
                body=drift,
                status=RawEnvelopeStatus.FAILED,
                protocol_status="http:200;provider:0",
                row_count=None,
                error_code=RunErrorCode.SOURCE_SCHEMA_CHANGED,
            ),
        ),
    )
    cases: list[ConnectorFixtureCase] = []
    connectors: list[TushareDailyConnector] = []
    for transport, frozen_expectation in fixtures:
        connectors.append(TushareDailyConnector(transport=transport, clock=TickClock()))
        cases.append(
            ConnectorFixtureCase(
                request=connector_request(),
                expectation=frozen_expectation,
            )
        )

    reports = tuple(
        ConnectorContractRunner().run(
            connector=connector,
            stream=tushare_daily_stream_definition(),
            request=case.request,
            expectation=case.expectation,
        )
        for connector, case in zip(connectors, cases, strict=True)
    )
    assert tuple(report.envelope.status for report in reports) == (
        RawEnvelopeStatus.EMPTY,
        RawEnvelopeStatus.FAILED,
        RawEnvelopeStatus.FAILED,
        RawEnvelopeStatus.FAILED,
        RawEnvelopeStatus.FAILED,
    )
    assert reports[1].envelope.failure is not None
    assert reports[1].envelope.failure.safe_code == "tushare_code_2002"
    assert "没有权限" not in repr(reports[1].envelope.failure)
    assert reports[2].envelope.rate_limit.retry_after_seconds == 30
    assert reports[3].envelope.failure is not None
    assert reports[3].envelope.failure.safe_code == "transport_timeout"
    assert reports[4].envelope.schema_fingerprint != TUSHARE_DAILY_SCHEMA_HASH


def test_request_validation_fails_before_transport_and_never_accepts_secret_metadata() -> None:
    transport = StaticTransport(TushareHttpResponse(200, fixture_bytes("empty.json")))
    connector = TushareDailyConnector(transport=transport, clock=TickClock())

    invalid_requests = (
        connector_request(parameters={"trade_date": "20260230"}),
        connector_request(
            parameters={
                "trade_date": "20260728",
                "start_date": "20260701",
            }
        ),
        connector_request(parameters={"start_date": "20260729", "end_date": "20260701"}),
        connector_request(parameters={"ts_codes": ["1.SZ"], "trade_date": "20260728"}),
        connector_request(config={"base_url": "https://evil.invalid"}),
    )
    for invalid in invalid_requests:
        with pytest.raises(TushareConnectorError):
            connector.fetch(invalid)
    assert transport.requests == []

    with pytest.raises(ValueError, match="敏感字段"):
        connector_request(parameters={"trade_date": "20260728", "token": "secret"})


def test_registry_resolves_only_new_tushare_implementation() -> None:
    transport = StaticTransport(TushareHttpResponse(200, fixture_bytes("empty.json")))
    registry = ConnectorRegistry()
    definition = tushare_connector_definition()
    registry.register(
        definition.implementation_ref,
        lambda: TushareDailyConnector(transport=transport, clock=TickClock()),
    )
    registry.seal()

    resolved = registry.resolve(definition)
    assert isinstance(resolved, TushareDailyConnector)
    assert resolved.connector_code == TUSHARE_CONNECTOR_CODE


def test_httpx_transport_uses_mock_https_and_keeps_token_out_of_url_and_headers() -> None:
    body = fixture_bytes("page_1.json")
    captured: dict[str, object] = {}

    def handle(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            content=body,
            headers={
                "x-request-id": "httpx-fixture",
                "x-ratelimit-limit": "500",
                "x-ratelimit-remaining": "498",
                "x-ratelimit-reset": str(int((NOW + timedelta(minutes=1)).timestamp())),
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handle))
    transport = HttpxTushareTransport(client)
    request = TushareHttpRequest(
        url="https://api.tushare.pro",
        api_name="daily",
        token=TOKEN,
        parameters={"trade_date": "20260728", "offset": 0, "limit": 2},
        fields=TUSHARE_DAILY_FIELDS,
        timeout_seconds=10,
    )
    response = transport.execute(request)

    assert response.body == body
    assert response.request_id == "httpx-fixture"
    assert response.rate_limit_remaining == 498
    assert captured["url"] == "https://api.tushare.pro"
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert TOKEN not in json.dumps(headers)
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["token"] == TOKEN
    assert TOKEN not in repr(request)
    client.close()


def test_httpx_transport_maps_network_error_without_exposing_upstream_exception() -> None:
    def timeout(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("contains-sensitive-debug-data")

    client = httpx.Client(transport=httpx.MockTransport(timeout))
    transport = HttpxTushareTransport(client)
    request = TushareHttpRequest(
        url="https://api.tushare.pro",
        api_name="daily",
        token=TOKEN,
        parameters={"trade_date": "20260728", "offset": 0, "limit": 2},
        fields=TUSHARE_DAILY_FIELDS,
        timeout_seconds=10,
    )
    with pytest.raises(TimeoutError) as captured:
        transport.execute(request)
    assert captured.value.__cause__ is None
    assert "sensitive" not in str(captured.value)
    client.close()


def test_transport_error_and_provider_unknown_error_are_stable() -> None:
    transport = StaticTransport(error=TushareTransportError("connection_reset"))
    envelope = TushareDailyConnector(transport=transport, clock=TickClock()).fetch(
        connector_request()
    )
    assert envelope.failure is not None
    assert envelope.failure.safe_code == "connection_reset"
    assert envelope.failure.error_code is RunErrorCode.SOURCE_UNAVAILABLE

    unknown_body = b'{"request_id":"unknown","code":9999,"msg":"private detail","data":null}'
    unknown = TushareDailyConnector(
        transport=StaticTransport(TushareHttpResponse(200, unknown_body)),
        clock=TickClock(),
    ).fetch(connector_request())
    assert unknown.failure is not None
    assert unknown.failure.safe_code == "tushare_provider_error"
    assert "private detail" not in repr(unknown.failure)

    unexpected = TushareDailyConnector(
        transport=StaticTransport(error=RuntimeError("private-transport-detail")),
        clock=TickClock(),
    ).fetch(connector_request())
    assert unexpected.failure is not None
    assert unexpected.failure.safe_code == "transport_contract_failed"
    assert "private-transport-detail" not in repr(unexpected.failure)


def test_new_connector_has_no_legacy_provider_sdk_database_or_object_store_dependency() -> None:
    source_path = API_ROOT / "app/infrastructure/data/connectors/tushare.py"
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
                "tushare",
            )
        )
        for imported in imports
    )
    assert "RawObjectStore" not in source
    assert "DataAsset" not in source
    assert "Session" not in source
