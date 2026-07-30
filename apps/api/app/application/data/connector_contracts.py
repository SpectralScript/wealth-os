"""可复用的 SourceConnector fixture 契约测试工具。"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import SchemaError, ValidationError  # type: ignore[import-untyped]

from app.application.data.connectors import (
    ConnectorContractError,
    ConnectorRequest,
    RawEnvelope,
    RawEnvelopeStatus,
    SourceConnectorProtocol,
)
from app.domain.data import ContentHash, RunErrorCode, StreamDefinition, canonical_json

_FIXTURE_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_.-]{0,127}")


class ConnectorContractViolation(ConnectorContractError):
    """Connector 或 fixture 没有满足统一数据面协议。"""


@dataclass(frozen=True, slots=True)
class ConnectorFixtureExpectation:
    name: str
    status: RawEnvelopeStatus
    error_code: RunErrorCode | None
    protocol_status: str | None
    row_count: int | None
    has_more: bool
    body_sha256: ContentHash
    body_size: int

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or _FIXTURE_NAME_PATTERN.fullmatch(self.name) is None:
            raise ValueError("fixture.name 必须是稳定小写标识。")
        if not isinstance(self.status, RawEnvelopeStatus):
            raise TypeError("fixture.status 类型无效。")
        if self.error_code is not None and not isinstance(self.error_code, RunErrorCode):
            raise TypeError("fixture.error_code 类型无效。")
        if self.status in {RawEnvelopeStatus.COMPLETE, RawEnvelopeStatus.EMPTY}:
            if self.error_code is not None:
                raise ValueError("成功 fixture 不能声明 error_code。")
        elif self.error_code is None:
            raise ValueError("partial/failed fixture 必须声明 error_code。")
        if self.row_count is not None and (isinstance(self.row_count, bool) or self.row_count < 0):
            raise ValueError("fixture.row_count 必须为空或非负整数。")
        if not isinstance(self.has_more, bool):
            raise TypeError("fixture.has_more 必须是 bool。")
        if not isinstance(self.body_sha256, ContentHash):
            raise TypeError("fixture.body_sha256 必须是 ContentHash。")
        if isinstance(self.body_size, bool) or self.body_size < 0:
            raise ValueError("fixture.body_size 必须是非负整数。")


@dataclass(frozen=True, slots=True)
class ConnectorContractReport:
    fixture_name: str
    envelope: RawEnvelope
    observed_body_sha256: ContentHash
    observed_body_size: int
    chunk_count: int


@dataclass(frozen=True, slots=True)
class ConnectorFixtureCase:
    request: ConnectorRequest
    expectation: ConnectorFixtureExpectation


class ConnectorContractRunner:
    """运行无网络 fixture，并验证 Connector 的全部跨实现不变量。"""

    def __init__(self, *, max_fixture_bytes: int = 8 * 1024 * 1024) -> None:
        if isinstance(max_fixture_bytes, bool) or max_fixture_bytes < 1:
            raise ValueError("max_fixture_bytes 必须是正整数。")
        self._max_fixture_bytes = max_fixture_bytes

    def run(
        self,
        *,
        connector: SourceConnectorProtocol,
        stream: StreamDefinition,
        request: ConnectorRequest,
        expectation: ConnectorFixtureExpectation,
    ) -> ConnectorContractReport:
        self._validate_definition(connector, stream, request)
        self._validate_request_schema(stream, request)
        result: object | None
        fetch_failed = False
        try:
            result = connector.fetch(request)
        except Exception:
            result = None
            fetch_failed = True
        if fetch_failed:
            raise ConnectorContractViolation(
                "Connector.fetch 不得向执行引擎泄漏异常；必须返回 failed RawEnvelope。"
            )
        if not isinstance(result, RawEnvelope):
            raise ConnectorContractViolation("Connector.fetch 必须返回 RawEnvelope。")
        envelope = result
        self._validate_envelope(connector, stream, request, envelope)
        digest, byte_size, chunk_count = self._consume_body(envelope)
        self._validate_checksum(envelope, digest)
        self._validate_expectation(
            expectation,
            envelope,
            digest=digest,
            byte_size=byte_size,
        )
        if envelope.quota.byte_units != byte_size:
            raise ConnectorContractViolation("quota.byte_units 必须等于实际正文大小。")
        return ConnectorContractReport(
            fixture_name=expectation.name,
            envelope=envelope,
            observed_body_sha256=digest,
            observed_body_size=byte_size,
            chunk_count=chunk_count,
        )

    def run_suite(
        self,
        *,
        connector: SourceConnectorProtocol,
        stream: StreamDefinition,
        cases: Iterable[ConnectorFixtureCase],
    ) -> tuple[ConnectorContractReport, ...]:
        reports: list[ConnectorContractReport] = []
        names: set[str] = set()
        for case in cases:
            if case.expectation.name in names:
                raise ConnectorContractViolation(f"fixture name 重复：{case.expectation.name}。")
            names.add(case.expectation.name)
            reports.append(
                self.run(
                    connector=connector,
                    stream=stream,
                    request=case.request,
                    expectation=case.expectation,
                )
            )
        if not reports:
            raise ConnectorContractViolation("Connector fixture suite 不能为空。")
        return tuple(reports)

    @staticmethod
    def _validate_definition(
        connector: SourceConnectorProtocol,
        stream: StreamDefinition,
        request: ConnectorRequest,
    ) -> None:
        if (
            connector.connector_code != stream.connector_code
            or connector.connector_revision != stream.connector_revision
            or connector.connector_code != request.connector_code
            or connector.connector_revision != request.connector_revision
        ):
            raise ConnectorContractViolation("Connector、Stream 与请求的修订身份不一致。")
        if stream.stream_key != request.stream_key or stream.revision != request.stream_revision:
            raise ConnectorContractViolation("请求没有引用目标 StreamDefinition 修订。")
        if request.expected_schema_hash != stream.response_schema_hash:
            raise ConnectorContractViolation("请求冻结的 response schema hash 与定义不一致。")

    @staticmethod
    def _validate_request_schema(
        stream: StreamDefinition,
        request: ConnectorRequest,
    ) -> None:
        schema = json.loads(canonical_json(stream.request_schema))
        parameters = json.loads(canonical_json(request.parameters))
        try:
            Draft202012Validator.check_schema(schema)
            Draft202012Validator(schema).validate(parameters)
        except (SchemaError, ValidationError) as exc:
            raise ConnectorContractViolation("fixture 请求不符合 Stream request_schema。") from exc

    @staticmethod
    def _validate_envelope(
        connector: SourceConnectorProtocol,
        stream: StreamDefinition,
        request: ConnectorRequest,
        envelope: RawEnvelope,
    ) -> None:
        if (
            envelope.source_id != request.source_id
            or envelope.source_stream_id != request.source_stream_id
            or envelope.request_fingerprint != request.fingerprint
        ):
            raise ConnectorContractViolation("RawEnvelope 没有保持请求身份。")
        if (
            envelope.connector_code != request.connector_code
            or envelope.connector_revision != request.connector_revision
            or envelope.connector_version != connector.connector_version
        ):
            raise ConnectorContractViolation("RawEnvelope Connector 身份与执行实现不一致。")
        if envelope.pagination.mode is not stream.pagination_mode:
            raise ConnectorContractViolation("RawEnvelope pagination mode 与定义不一致。")
        if dict(envelope.pagination.request_cursor) != dict(request.page_cursor):
            raise ConnectorContractViolation("RawEnvelope 没有保留请求分页游标。")
        if stream.page_limit is not None and envelope.row_count is not None:
            if envelope.row_count > stream.page_limit:
                raise ConnectorContractViolation("RawEnvelope row_count 超过 Stream page_limit。")
        observed_schema = envelope.schema_fingerprint
        if (
            envelope.status
            in {
                RawEnvelopeStatus.COMPLETE,
                RawEnvelopeStatus.EMPTY,
                RawEnvelopeStatus.PARTIAL,
            }
            and observed_schema is None
        ):
            raise ConnectorContractViolation("成功或 partial RawEnvelope 必须提供 schema hash。")
        schema_changed = (
            observed_schema is not None and observed_schema != request.expected_schema_hash
        )
        classified_schema_change = (
            envelope.status is RawEnvelopeStatus.FAILED
            and envelope.failure is not None
            and envelope.failure.error_code is RunErrorCode.SOURCE_SCHEMA_CHANGED
        )
        if schema_changed != classified_schema_change:
            raise ConnectorContractViolation(
                "schema fingerprint 漂移必须且只能分类为 SOURCE_SCHEMA_CHANGED。"
            )
        if envelope.responded_at > request.deadline:
            raise ConnectorContractViolation("Connector 响应超过请求 deadline。")
        if envelope.quota.request_units < 1:
            raise ConnectorContractViolation("一次 Connector 请求至少消耗一个 request unit。")
        expected_row_units = envelope.row_count or 0
        if envelope.quota.row_units != expected_row_units:
            raise ConnectorContractViolation("quota.row_units 必须等于 RawEnvelope row_count。")
        if envelope.failure is not None and (
            envelope.failure.retry_after_seconds != envelope.rate_limit.retry_after_seconds
        ):
            raise ConnectorContractViolation("failure 与 rate-limit 的 retry-after 证据不一致。")

    def _consume_body(self, envelope: RawEnvelope) -> tuple[ContentHash, int, int]:
        digest = hashlib.sha256()
        byte_size = 0
        chunk_count = 0
        for chunk in envelope.body:
            if not isinstance(chunk, bytes):
                raise ConnectorContractViolation("RawEnvelope body 只能产生 bytes。")
            chunk_count += 1
            byte_size += len(chunk)
            if byte_size > self._max_fixture_bytes:
                raise ConnectorContractViolation("fixture 正文超过契约 runner 上限。")
            digest.update(chunk)
        return ContentHash(f"sha256:{digest.hexdigest()}"), byte_size, chunk_count

    @staticmethod
    def _validate_checksum(envelope: RawEnvelope, digest: ContentHash) -> None:
        checksum = envelope.source_checksum
        if checksum is None or checksum.algorithm != "sha256":
            return
        expected = checksum.value.removeprefix("sha256:")
        if expected != str(digest).removeprefix("sha256:"):
            raise ConnectorContractViolation("Source 提供的 SHA-256 checksum 与正文不一致。")

    @staticmethod
    def _validate_expectation(
        expectation: ConnectorFixtureExpectation,
        envelope: RawEnvelope,
        *,
        digest: ContentHash,
        byte_size: int,
    ) -> None:
        observed_error = envelope.failure.error_code if envelope.failure else None
        actual = (
            envelope.status,
            observed_error,
            envelope.protocol_status,
            envelope.row_count,
            envelope.pagination.has_more,
            digest,
            byte_size,
        )
        expected = (
            expectation.status,
            expectation.error_code,
            expectation.protocol_status,
            expectation.row_count,
            expectation.has_more,
            expectation.body_sha256,
            expectation.body_size,
        )
        if actual != expected:
            raise ConnectorContractViolation(
                f"fixture {expectation.name} 的观测结果与冻结期望不一致。"
            )
