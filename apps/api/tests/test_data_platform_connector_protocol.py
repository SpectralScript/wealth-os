from __future__ import annotations

import ast
import hashlib
from collections.abc import Iterable
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.application.data import (
    ConnectorContractError,
    ConnectorContractRunner,
    ConnectorContractViolation,
    ConnectorCredentials,
    ConnectorDefinitionMismatchError,
    ConnectorFailure,
    ConnectorFixtureCase,
    ConnectorFixtureExpectation,
    ConnectorRegistry,
    ConnectorRegistryError,
    ConnectorRequest,
    PaginationEvidence,
    QuotaEvidence,
    RateLimitEvidence,
    RawEnvelope,
    RawEnvelopeStatus,
    SourceChecksum,
    classify_connector_failure,
    raw_retention_class,
)
from app.domain.data import (
    CapabilityCode,
    ConnectorCode,
    ConnectorImplementationRef,
    ContentHash,
    PaginationMode,
    RawRetentionClass,
    RunErrorCode,
    SourceConnector,
    StreamDefinition,
    StreamKey,
)

API_ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 7, 29, 17, tzinfo=UTC)
SOURCE_ID = "c1000000-0000-0000-0000-000000000001"
SOURCE_STREAM_ID = "c2000000-0000-0000-0000-000000000001"
EXPECTED_SCHEMA = ContentHash("sha256:" + "a" * 64)
DRIFTED_SCHEMA = ContentHash("sha256:" + "b" * 64)
CASES = (
    "complete",
    "empty",
    "partial",
    "http_401",
    "http_429",
    "http_500",
    "timeout",
    "schema_drift",
)


def sha256(body: bytes) -> ContentHash:
    return ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")


def connector_definition(**overrides: object) -> SourceConnector:
    values: dict[str, object] = {
        "code": ConnectorCode("fixture_http"),
        "revision": 1,
        "implementation_ref": ConnectorImplementationRef("fixture_http_connector"),
        "connector_version": "1.0.0",
        "capability_schema": {
            "type": "object",
            "properties": {"fixture_rows": {"type": "object"}},
            "additionalProperties": False,
        },
        "config_schema": {
            "type": "object",
            "properties": {"base_url": {"type": "string"}},
            "additionalProperties": False,
        },
        "credential_schema": {
            "type": "object",
            "properties": {"access_token": {"type": "string"}},
            "additionalProperties": False,
        },
    }
    values.update(overrides)
    return SourceConnector(**values)  # type: ignore[arg-type]


def stream_definition() -> StreamDefinition:
    return StreamDefinition(
        id="c3000000-0000-0000-0000-000000000001",
        connector_code=ConnectorCode("fixture_http"),
        connector_revision=1,
        stream_key=StreamKey("rows"),
        revision=1,
        capability_code=CapabilityCode("fixture_rows"),
        request_schema={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "properties": {"case": {"type": "string", "enum": list(CASES)}},
            "required": ["case"],
            "additionalProperties": False,
        },
        response_schema_hash=EXPECTED_SCHEMA,
        pagination_mode=PaginationMode.PAGE,
        page_limit=100,
        default_rate_limit_policy={"requests": 60, "window_seconds": 60},
        timeout_policy={"seconds": 10},
        retry_policy={"max_attempts": 3},
        supports_incremental=True,
        supports_backfill=True,
        license_scope={"purposes": ["research"]},
        retention_constraints={"retention_class": "standard"},
    )


def request(case: str, *, token: str = "super-secret-token") -> ConnectorRequest:
    return ConnectorRequest(
        request_id=f"c4000000-0000-0000-0000-{CASES.index(case) + 1:012d}",
        source_id=SOURCE_ID,
        source_stream_id=SOURCE_STREAM_ID,
        connector_code=ConnectorCode("fixture_http"),
        connector_revision=1,
        stream_key=StreamKey("rows"),
        stream_revision=1,
        parameters={"case": case},
        page_cursor={"page": 1},
        expected_schema_hash=EXPECTED_SCHEMA,
        config={"base_url": "https://fixtures.invalid"},
        credentials=ConnectorCredentials({"access_token": token}),
        deadline=NOW + timedelta(seconds=30),
    )


class FixtureConnector:
    connector_code = ConnectorCode("fixture_http")
    connector_revision = 1
    connector_version = "1.0.0"

    def fetch(self, connector_request: ConnectorRequest) -> RawEnvelope:
        connector_request.credentials.require("access_token")
        case = connector_request.parameters["case"]
        assert isinstance(case, str)
        body, status, rows, protocol_status, failure, schema, has_more = self._result(case)
        chunks: Iterable[bytes]
        if case == "complete":
            chunks = (body[:8], body[8:])
        else:
            chunks = (body,)
        return RawEnvelope(
            source_id=connector_request.source_id,
            source_stream_id=connector_request.source_stream_id,
            request_fingerprint=connector_request.fingerprint,
            request_summary={"case": case},
            source_request_id=f"fixture-{case}",
            pagination=PaginationEvidence(
                mode=PaginationMode.PAGE,
                request_cursor=connector_request.page_cursor,
                next_cursor={"page": 2} if has_more else {},
                page_number=1,
                has_more=has_more,
            ),
            requested_at=NOW,
            responded_at=NOW + timedelta(seconds=1),
            acquired_at=NOW + timedelta(seconds=2),
            source_event_at=None,
            protocol_status=protocol_status,
            status=status,
            media_type="application/json",
            content_encoding="identity",
            compression=None,
            row_count=rows,
            quota=QuotaEvidence(
                request_units=1,
                row_units=rows or 0,
                byte_units=len(body),
                remaining=999,
                reset_at=NOW + timedelta(minutes=1),
            ),
            rate_limit=RateLimitEvidence(
                limit=60,
                remaining=0 if case == "http_429" else 59,
                reset_at=NOW + timedelta(minutes=1),
                retry_after_seconds=30 if case == "http_429" else None,
                scope="minute",
            ),
            source_checksum=SourceChecksum(
                algorithm="sha256",
                value=str(sha256(body)),
            ),
            schema_fingerprint=schema,
            connector_code=self.connector_code,
            connector_revision=self.connector_revision,
            connector_version=self.connector_version,
            failure=failure,
            body=chunks,
        )

    @staticmethod
    def _result(
        case: str,
    ) -> tuple[
        bytes,
        RawEnvelopeStatus,
        int | None,
        str,
        ConnectorFailure | None,
        ContentHash | None,
        bool,
    ]:
        if case == "complete":
            return (
                b'{"data":[{"x":1}]}',
                RawEnvelopeStatus.COMPLETE,
                1,
                "http:200",
                None,
                EXPECTED_SCHEMA,
                True,
            )
        if case == "empty":
            return (
                b"",
                RawEnvelopeStatus.EMPTY,
                0,
                "http:200",
                None,
                EXPECTED_SCHEMA,
                False,
            )
        if case == "partial":
            return (
                b'{"data":[1]}',
                RawEnvelopeStatus.PARTIAL,
                1,
                "http:206",
                classify_connector_failure(partial=True),
                EXPECTED_SCHEMA,
                False,
            )
        if case == "schema_drift":
            return (
                b'{"changed":[1]}',
                RawEnvelopeStatus.FAILED,
                None,
                "http:200",
                classify_connector_failure(schema_changed=True),
                DRIFTED_SCHEMA,
                False,
            )
        if case == "timeout":
            return (
                b"",
                RawEnvelopeStatus.FAILED,
                None,
                "timeout",
                classify_connector_failure(timed_out=True),
                None,
                False,
            )
        status = int(case.removeprefix("http_"))
        return (
            f'{{"status":{status}}}'.encode(),
            RawEnvelopeStatus.FAILED,
            None,
            f"http:{status}",
            classify_connector_failure(
                protocol_status=status,
                retry_after_seconds=30 if status == 429 else None,
            ),
            None,
            False,
        )


EXPECTED_ERRORS = {
    "partial": RunErrorCode.PARTIAL_RESPONSE,
    "http_401": RunErrorCode.AUTHENTICATION_FAILED,
    "http_429": RunErrorCode.RATE_LIMITED,
    "http_500": RunErrorCode.SOURCE_UNAVAILABLE,
    "timeout": RunErrorCode.SOURCE_UNAVAILABLE,
    "schema_drift": RunErrorCode.SOURCE_SCHEMA_CHANGED,
}


def expected_body(case: str) -> bytes:
    if case == "complete":
        return b'{"data":[{"x":1}]}'
    if case == "empty":
        return b""
    if case == "partial":
        return b'{"data":[1]}'
    if case == "schema_drift":
        return b'{"changed":[1]}'
    if case == "timeout":
        return b""
    status = int(case.removeprefix("http_"))
    return f'{{"status":{status}}}'.encode()


def expectation(case: str) -> ConnectorFixtureExpectation:
    status = {
        "complete": RawEnvelopeStatus.COMPLETE,
        "empty": RawEnvelopeStatus.EMPTY,
        "partial": RawEnvelopeStatus.PARTIAL,
    }.get(case, RawEnvelopeStatus.FAILED)
    rows = {"complete": 1, "empty": 0, "partial": 1}.get(case)
    protocol_status = (
        "timeout"
        if case == "timeout"
        else "http:206"
        if case == "partial"
        else "http:200"
        if case in {"complete", "empty", "schema_drift"}
        else f"http:{case.removeprefix('http_')}"
    )
    body = expected_body(case)
    return ConnectorFixtureExpectation(
        name=case,
        status=status,
        error_code=EXPECTED_ERRORS.get(case),
        protocol_status=protocol_status,
        row_count=rows,
        has_more=case == "complete",
        body_sha256=sha256(body),
        body_size=len(body),
    )


def test_fixture_suite_unifies_success_pagination_and_all_failure_classes() -> None:
    cases = tuple(
        ConnectorFixtureCase(request=request(case), expectation=expectation(case)) for case in CASES
    )
    reports = ConnectorContractRunner().run_suite(
        connector=FixtureConnector(),
        stream=stream_definition(),
        cases=cases,
    )

    assert tuple(report.fixture_name for report in reports) == CASES
    assert reports[0].chunk_count == 2
    assert reports[0].envelope.pagination.next_cursor == {"page": 2}
    assert reports[1].envelope.status is RawEnvelopeStatus.EMPTY
    assert reports[3].envelope.failure is not None
    assert reports[3].envelope.failure.retryable is False
    assert reports[4].envelope.rate_limit.retry_after_seconds == 30
    assert reports[5].envelope.failure is not None
    assert reports[5].envelope.failure.retryable is True


@pytest.mark.parametrize(
    ("protocol_status", "expected"),
    (
        (401, RunErrorCode.AUTHENTICATION_FAILED),
        (403, RunErrorCode.PERMISSION_DENIED),
        (400, RunErrorCode.INVALID_REQUEST),
        (429, RunErrorCode.RATE_LIMITED),
        (500, RunErrorCode.SOURCE_UNAVAILABLE),
    ),
)
def test_failure_classifier_maps_protocol_status_to_stable_error(
    protocol_status: int,
    expected: RunErrorCode,
) -> None:
    failure = classify_connector_failure(protocol_status=protocol_status)
    assert failure.error_code is expected
    assert "secret" not in repr(failure)


def test_registry_is_explicit_sealed_and_definition_checked() -> None:
    registry = ConnectorRegistry()
    implementation_ref = ConnectorImplementationRef("fixture_http_connector")
    registry.register(implementation_ref, FixtureConnector)
    assert registry.registered_refs == (implementation_ref,)
    assert registry.resolve(connector_definition()).connector_version == "1.0.0"

    with pytest.raises(ConnectorRegistryError, match="已注册"):
        registry.register(implementation_ref, FixtureConnector)
    registry.seal()
    with pytest.raises(ConnectorRegistryError, match="封存"):
        registry.register(ConnectorImplementationRef("another_connector"), FixtureConnector)

    class WrongRevisionConnector(FixtureConnector):
        connector_revision = 2

    mismatch = ConnectorRegistry()
    mismatch.register(implementation_ref, WrongRevisionConnector)
    with pytest.raises(ConnectorDefinitionMismatchError, match="身份"):
        mismatch.resolve(connector_definition())


def test_credentials_and_requests_never_render_secret_values() -> None:
    connector_request = request("complete", token="never-render-this")
    credentials = connector_request.credentials

    assert credentials.require("access_token") == "never-render-this"
    assert "never-render-this" not in repr(credentials)
    assert "never-render-this" not in str(credentials)
    assert "never-render-this" not in repr(connector_request)
    assert credentials.keys == ("access_token",)
    with pytest.raises(FrozenInstanceError):
        credentials._values = {}  # type: ignore[misc]


def test_sensitive_request_metadata_is_rejected_before_connector_execution() -> None:
    with pytest.raises(ValueError, match="敏感字段"):
        replace(request("complete"), parameters={"authorization": "Bearer secret"})


def test_contract_runner_rejects_exception_and_checksum_mismatch_without_body_leak() -> None:
    class RaisingConnector(FixtureConnector):
        def fetch(self, connector_request: ConnectorRequest) -> RawEnvelope:
            raise TimeoutError(connector_request.credentials.require("access_token"))

    with pytest.raises(ConnectorContractViolation, match="不得.*泄漏异常") as captured:
        ConnectorContractRunner().run(
            connector=RaisingConnector(),
            stream=stream_definition(),
            request=request("timeout", token="timeout-secret"),
            expectation=expectation("timeout"),
        )
    assert "timeout-secret" not in str(captured.value)

    class BadChecksumConnector(FixtureConnector):
        def fetch(self, connector_request: ConnectorRequest) -> RawEnvelope:
            envelope = super().fetch(connector_request)
            return replace(
                envelope,
                source_checksum=SourceChecksum("sha256", "0" * 64),
            )

    with pytest.raises(ConnectorContractViolation, match="checksum"):
        ConnectorContractRunner().run(
            connector=BadChecksumConnector(),
            stream=stream_definition(),
            request=request("complete"),
            expectation=expectation("complete"),
        )


def test_pagination_and_schema_drift_invariants_fail_closed() -> None:
    with pytest.raises(ValueError, match="has_more"):
        PaginationEvidence(
            mode=PaginationMode.PAGE,
            request_cursor={"page": 1},
            next_cursor={},
            page_number=1,
            has_more=True,
        )

    class UnclassifiedDriftConnector(FixtureConnector):
        def fetch(self, connector_request: ConnectorRequest) -> RawEnvelope:
            envelope = super().fetch(replace(connector_request, parameters={"case": "complete"}))
            return replace(envelope, schema_fingerprint=DRIFTED_SCHEMA)

    with pytest.raises(ConnectorContractViolation, match="schema fingerprint"):
        ConnectorContractRunner().run(
            connector=UnclassifiedDriftConnector(),
            stream=stream_definition(),
            request=request("complete"),
            expectation=expectation("complete"),
        )


def test_connector_protocol_has_no_database_storage_asset_or_dynamic_import_dependency() -> None:
    prohibited_imports = (
        "sqlalchemy",
        "app.infrastructure",
        "app.models",
        "app.datahub",
    )
    for relative_path in (
        "app/application/data/connectors.py",
        "app/application/data/connector_contracts.py",
    ):
        source = (API_ROOT / relative_path).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imports.add(node.module)
        assert not any(
            imported.startswith(prefix) for imported in imports for prefix in prohibited_imports
        )
        assert "RawObjectStore" not in source
        assert "DataAsset" not in source
        assert "importlib" not in source


def test_retention_class_fixture_contract_is_source_neutral() -> None:
    assert (
        raw_retention_class(stream_definition().retention_constraints) is RawRetentionClass.STANDARD
    )
    with pytest.raises(ConnectorContractError, match="retention_class"):
        raw_retention_class({"retention_class": "forever"})
