from __future__ import annotations

from typing import cast

from test_data_platform_connector_protocol import (
    FixtureConnector,
    connector_definition,
    stream_definition,
)

from app.application.data import (
    ConnectorCredentials,
    ConnectorRegistry,
    DataPlatformUnitOfWorkFactory,
    SourceProbeTarget,
)
from app.core.config import Settings
from app.domain.data import CredentialRef, SourceHealthStatus
from app.infrastructure.data import (
    ConnectorSourceProbeGateway,
    HashiCorpVaultCredentialResolver,
    ProductionDataPlaneTaskExecutor,
    S3ImmutableObjectBackend,
    VaultReadRequest,
    VaultReadResponse,
    build_production_check_registry,
    build_production_connector_registry,
    build_production_data_plane_executor,
    build_production_transform_registry,
)


class _VaultTransport:
    def __init__(self) -> None:
        self.request: VaultReadRequest | None = None

    def read(self, request: VaultReadRequest) -> VaultReadResponse:
        self.request = request
        return VaultReadResponse(
            200,
            {"data": {"data": {"access_token": "never-log-this-token"}}},
        )


class _ConnectorRepository:
    def get_revision(self, _code: object, _revision: int) -> object:
        return connector_definition()


class _UnitOfWork:
    def __init__(self) -> None:
        self.source_connectors = _ConnectorRepository()

    def __enter__(self) -> _UnitOfWork:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _Credentials:
    def resolve(self, _credential_ref: CredentialRef) -> ConnectorCredentials:
        return ConnectorCredentials({"access_token": "fixture-token"})


def test_vault_resolver_reads_kv_v2_without_rendering_secret() -> None:
    transport = _VaultTransport()
    resolver = HashiCorpVaultCredentialResolver(
        base_url="https://vault.test",
        token="vault-runtime-token",
        transport=transport,
    )

    credentials = resolver.resolve(CredentialRef("vault://market/tushare/prod"))

    assert credentials.require("access_token") == "never-log-this-token"
    assert "never-log-this-token" not in repr(credentials)
    assert transport.request is not None
    assert transport.request.url == (
        "https://vault.test/v1/market/data/tushare/prod"
    )
    assert "vault-runtime-token" not in repr(transport.request)


def test_source_probe_uses_same_connector_registry_and_reports_health() -> None:
    registry = ConnectorRegistry()
    definition = connector_definition()
    registry.register(definition.implementation_ref, FixtureConnector)
    registry.seal()
    gateway = ConnectorSourceProbeGateway(
        unit_of_work_factory=cast(
            DataPlatformUnitOfWorkFactory,
            lambda: _UnitOfWork(),
        ),
        connector_registry=registry,
        credential_resolver=_Credentials(),
    )
    target = SourceProbeTarget(
        source_id="c1000000-0000-0000-0000-000000000001",
        source_stream_id="c2000000-0000-0000-0000-000000000001",
        connector_code=definition.code,
        connector_revision=definition.revision,
        stream_definition=stream_definition(),
        credential_ref=CredentialRef("vault://market/fixture/prod"),
        source_config={"health_probe_parameters": {"case": "complete"}},
        quota_policy={},
        rate_limit_override={},
        timeout_override={"timeout_seconds": 10},
    )

    observation = gateway.probe(target)

    assert observation.status is SourceHealthStatus.HEALTHY
    assert observation.observed_schema_hash == stream_definition().response_schema_hash


def test_production_transform_and_check_registries_cover_all_assets() -> None:
    transforms = build_production_transform_registry()
    checks = build_production_check_registry()
    connectors = build_production_connector_registry(
        cast(S3ImmutableObjectBackend, object())
    )

    assert len(transforms.registrations) >= 10
    assert len(checks.registrations) >= 4
    assert len(connectors.registered_refs) >= 10


def test_production_worker_composition_builds_all_task_kind_data_plane() -> None:
    executor = build_production_data_plane_executor(
        settings=Settings(
            data_vault_url="https://vault.test",
            data_vault_token="vault-runtime-token-that-is-long-enough",
        ),
        unit_of_work_factory=cast(
            DataPlatformUnitOfWorkFactory,
            lambda: _UnitOfWork(),
        ),
        backend=cast(S3ImmutableObjectBackend, object()),
    )

    assert isinstance(executor, ProductionDataPlaneTaskExecutor)
