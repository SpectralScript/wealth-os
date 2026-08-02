"""通过正式 Connector registry 执行 Source 健康探测。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

from app.application.data import (
    ConnectorRegistry,
    ConnectorRequest,
    DataPlatformUnitOfWorkFactory,
    RawEnvelopeStatus,
    SourceCredentialResolver,
    SourceProbeObservation,
    SourceProbeTarget,
)
from app.application.data.credential_resolution import (
    CredentialResolutionError,
    resolve_connector_credentials,
)
from app.core.api_errors import exception_diagnostics
from app.domain.data import (
    HealthCheckKind,
    HealthErrorCategory,
    RunErrorCode,
    SourceHealthStatus,
)

_ERROR_CATEGORIES = {
    RunErrorCode.AUTHENTICATION_FAILED: HealthErrorCategory.AUTHENTICATION,
    RunErrorCode.PERMISSION_DENIED: HealthErrorCategory.AUTHORIZATION,
    RunErrorCode.QUOTA_EXHAUSTED: HealthErrorCategory.QUOTA_EXHAUSTED,
    RunErrorCode.RATE_LIMITED: HealthErrorCategory.RATE_LIMITED,
    RunErrorCode.SOURCE_SCHEMA_CHANGED: HealthErrorCategory.SCHEMA_DRIFT,
    RunErrorCode.INVALID_REQUEST: HealthErrorCategory.CONFIGURATION,
    RunErrorCode.EXECUTION_TIMED_OUT: HealthErrorCategory.TIMEOUT,
    RunErrorCode.SOURCE_UNAVAILABLE: HealthErrorCategory.UPSTREAM,
}


class ConnectorSourceProbeGateway:
    def __init__(
        self,
        *,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        connector_registry: ConnectorRegistry,
        credential_resolver: SourceCredentialResolver,
        clock: Callable[[], datetime] | None = None,
        monotonic_clock: Callable[[], float] = monotonic,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._registry = connector_registry
        self._credentials = credential_resolver
        self._clock = clock or (lambda: datetime.now(UTC))
        self._monotonic = monotonic_clock

    def probe(self, target: SourceProbeTarget) -> SourceProbeObservation:
        with self._unit_of_work_factory() as unit_of_work:
            definition = unit_of_work.source_connectors.get_revision(
                target.connector_code,
                target.connector_revision,
            )
        if definition is None:
            return self._failed(
                HealthErrorCategory.CONFIGURATION,
                "connector_definition_missing",
                latency_ms=0,
            )
        parameters = target.source_config.get(
            "health_probe_parameters",
            _default_probe_parameters(
                connector_code=target.connector_code.value,
                stream_key=target.stream_definition.stream_key.value,
            ),
        )
        if not isinstance(parameters, Mapping):
            return self._failed(
                HealthErrorCategory.CONFIGURATION,
                "health_probe_parameters_invalid",
                latency_ms=0,
            )
        timeout_seconds = target.timeout_override.get("timeout_seconds", 10)
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 0 < timeout_seconds <= 120
        ):
            timeout_seconds = 10
        started = self._monotonic()
        try:
            connector = self._registry.resolve(definition)
            credentials = resolve_connector_credentials(
                definition,
                self._credentials,
                target.credential_ref,
            )
            envelope = connector.fetch(
                ConnectorRequest(
                    request_id=str(uuid4()),
                    source_id=target.source_id,
                    source_stream_id=target.source_stream_id,
                    connector_code=target.connector_code,
                    connector_revision=target.connector_revision,
                    stream_key=target.stream_definition.stream_key,
                    stream_revision=target.stream_definition.revision,
                    parameters=dict(parameters),
                    page_cursor={},
                    expected_schema_hash=(target.stream_definition.response_schema_hash),
                    config=target.source_config,
                    credentials=credentials,
                    deadline=self._clock() + timedelta(seconds=float(timeout_seconds)),
                )
            )
        except CredentialResolutionError as error:
            return self._failed(
                HealthErrorCategory.AUTHENTICATION,
                "credential_unavailable",
                latency_ms=self._latency(started),
                diagnostics=exception_diagnostics(error),
            )
        except Exception as error:
            return self._failed(
                HealthErrorCategory.UNKNOWN,
                "probe_execution_failed",
                latency_ms=self._latency(started),
                diagnostics=exception_diagnostics(error),
            )
        if envelope.status in {RawEnvelopeStatus.COMPLETE, RawEnvelopeStatus.EMPTY}:
            return SourceProbeObservation(
                kind=HealthCheckKind.SCHEMA,
                status=SourceHealthStatus.HEALTHY,
                latency_ms=self._latency(started),
                quota_summary={
                    "request_units": envelope.quota.request_units,
                    "remaining": envelope.rate_limit.remaining,
                },
                observed_schema_hash=envelope.schema_fingerprint,
            )
        failure = envelope.failure
        return self._failed(
            (
                _ERROR_CATEGORIES.get(
                    failure.error_code,
                    HealthErrorCategory.UNKNOWN,
                )
                if failure is not None
                else HealthErrorCategory.UNKNOWN
            ),
            failure.safe_code if failure is not None else "probe_incomplete",
            latency_ms=self._latency(started),
            diagnostics={
                "connector_code": target.connector_code.value,
                "connector_revision": target.connector_revision,
                "stream_key": target.stream_definition.stream_key.value,
                "protocol_status": envelope.protocol_status,
                "source_request_id": envelope.source_request_id,
                "retryable": None if failure is None else failure.retryable,
                "retry_after_seconds": (None if failure is None else failure.retry_after_seconds),
            },
        )

    def _latency(self, started: float) -> int:
        return max(0, round((self._monotonic() - started) * 1000))

    @staticmethod
    def _failed(
        category: HealthErrorCategory,
        error_code: str,
        *,
        latency_ms: int,
        diagnostics: Mapping[str, object] | None = None,
    ) -> SourceProbeObservation:
        return SourceProbeObservation(
            kind=(
                HealthCheckKind.AUTHENTICATION
                if category is HealthErrorCategory.AUTHENTICATION
                else (
                    HealthCheckKind.SCHEMA
                    if category is HealthErrorCategory.SCHEMA_DRIFT
                    else HealthCheckKind.CONNECTIVITY
                )
            ),
            status=SourceHealthStatus.UNHEALTHY,
            latency_ms=latency_ms,
            error_category=category,
            error_code=error_code,
            diagnostics=dict(diagnostics or {}),
        )


def _default_probe_parameters(
    *,
    connector_code: str,
    stream_key: str,
) -> Mapping[str, object]:
    if connector_code == "akshare" and stream_key == "stock_zh_a_hist":
        return {
            "symbol": "600000",
            "start_date": "20240102",
            "end_date": "20240102",
        }
    if connector_code == "tushare" and stream_key == "daily":
        return {
            "ts_codes": ["600000.SH"],
            "trade_date": "20240102",
        }
    return {}


__all__ = ("ConnectorSourceProbeGateway",)
