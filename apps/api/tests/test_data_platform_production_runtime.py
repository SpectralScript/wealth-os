from __future__ import annotations

import hashlib
from pathlib import Path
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
from app.application.data.credential_resolution import resolve_connector_credentials
from app.core.config import Settings
from app.domain.data import ContentHash, CredentialRef, SourceHealthStatus
from app.infrastructure.data import (
    ConnectorSourceProbeGateway,
    HashiCorpVaultCredentialResolver,
    LocalImmutableObjectBackend,
    ProductionDataPlaneTaskExecutor,
    S3ImmutableObjectBackend,
    VaultReadRequest,
    VaultReadResponse,
    build_data_object_backend,
    build_local_source_probe_gateway,
    build_production_check_registry,
    build_production_connector_registry,
    build_production_data_plane_executor,
    build_production_transform_registry,
    build_source_probe_connector_registry,
)
from app.infrastructure.data.connectors.akshare import akshare_connector_definition
from app.infrastructure.data.local_source_credentials import EncryptedSourceCredentialStore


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


class _UnexpectedCredentials:
    def __init__(self) -> None:
        self.called = False

    def resolve(self, _credential_ref: CredentialRef) -> ConnectorCredentials:
        self.called = True
        raise AssertionError("无凭证连接器不应访问 Vault。")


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


def test_public_connector_uses_empty_credentials_without_accessing_vault() -> None:
    resolver = _UnexpectedCredentials()

    credentials = resolve_connector_credentials(
        akshare_connector_definition(),
        resolver,
        CredentialRef("vault://public/akshare"),
    )

    assert credentials.keys == ()
    assert resolver.called is False


def test_direct_source_token_is_encrypted_and_can_be_resolved() -> None:
    store = EncryptedSourceCredentialStore("source-token-secret-that-is-long-enough")

    reference = store.protect({"access_token": "never-store-this-token"})
    credentials = store.resolve(reference)

    assert reference.value.startswith("vault://platform-token/")
    assert "never-store-this-token" not in reference.value
    assert "never-store-this-token" not in repr(reference)
    assert credentials.require("access_token") == "never-store-this-token"
    assert "never-store-this-token" not in repr(credentials)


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


def test_local_source_probe_runtime_is_available_without_s3_or_vault() -> None:
    gateway = build_local_source_probe_gateway(
        settings=Settings(environment="development", tushare_token="fixture-token"),
        unit_of_work_factory=cast(
            DataPlatformUnitOfWorkFactory,
            lambda: _UnitOfWork(),
        ),
    )
    registry = build_source_probe_connector_registry()

    assert isinstance(gateway, ConnectorSourceProbeGateway)
    assert len(registry.registered_refs) == 2


def test_local_data_object_backend_is_immutable_and_readable(tmp_path: Path) -> None:
    backend = build_data_object_backend(
        Settings(
            environment="development",
            artifact_storage_backend="local",
            artifact_local_root=str(tmp_path),
        )
    )
    assert isinstance(backend, LocalImmutableObjectBackend)
    body = b"standard-data"
    digest = ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")

    staging_key = backend.stage(body, suffix=".json", media_type="application/json")
    reused = backend.promote(
        staging_key=staging_key,
        object_key="canonical/standard-data.json",
        expected_hash=digest,
        expected_size=len(body),
        media_type="application/json",
    )

    assert reused is False
    assert backend.read(
        "canonical/standard-data.json",
        max_bytes=1024,
        expected_hash=digest,
        expected_size=len(body),
    ) == body


def test_production_transform_and_check_registries_cover_supporting_assets() -> None:
    transforms = build_production_transform_registry()
    checks = build_production_check_registry()
    connectors = build_production_connector_registry(
        cast(S3ImmutableObjectBackend, object())
    )

    assert len(transforms.registrations) == 6
    assert len(checks.registrations) == 3
    assert len(connectors.registered_refs) == 7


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
