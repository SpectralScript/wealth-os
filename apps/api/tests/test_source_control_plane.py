from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_source_control_service,
)
from app.application.quant_gateway import (
    QuantCompatibilityReport,
    QuantSourceCapability,
    QuantSourceProbeRequest,
    QuantSourceProbeResult,
)
from app.application.source_control import SourceControlService
from app.application.source_control_contracts import (
    CatalogPageRequest,
    CatalogPrincipal,
    ConfigureSourceRequest,
    SetSourceEnabledRequest,
    SourceCatalogFilter,
)
from app.db.base import Base
from app.infrastructure.source_credentials import EncryptedSourceCredentialStore
from app.main import create_app
from app.models.source_control import (
    SourceControlAuditEvent,
    SourceControlConnection,
    SourceControlHealthObservation,
)


class SourceProbeGatewayStub:
    def compatibility(self) -> QuantCompatibilityReport:
        return QuantCompatibilityReport(
            package_version="0.1.0a5",
            public_api_version="wealth-quant.public/v1",
            capabilities=("data.source.akshare", "data.source.tushare"),
            schema_versions={},
            optional_dependencies={},
            compatible=True,
            missing_capabilities=(),
            broker_write_capability=False,
            automatic_model_adoption=False,
        )

    def describe_sources(self) -> tuple[QuantSourceCapability, ...]:
        return tuple(
            QuantSourceCapability(
                connector_code=code,
                dependency_installed=True,
                dependency_version="test",
                data_types=(),
                native_methods=("daily",),
                source_identity="sha256:fixture",
                probe_supported=True,
            )
            for code in ("akshare", "tushare")
        )

    def probe_source(self, request: QuantSourceProbeRequest) -> QuantSourceProbeResult:
        assert "access_token" not in repr(request)
        return QuantSourceProbeResult(
            capability_code=f"data.source.{request.connector_code}",
            kind="connectivity",
            status="healthy",
            latency_ms=7,
        )


class CredentialResolverStub:
    def __init__(self, store: EncryptedSourceCredentialStore) -> None:
        self._store = store

    def resolve(self, credential_ref):  # type: ignore[no-untyped-def]
        return self._store.resolve(credential_ref)


def _service(tmp_path: Path) -> tuple[SourceControlService, sessionmaker[Session]]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'source-control.db'}")
    tables = [
        SourceControlConnection.__table__,
        SourceControlHealthObservation.__table__,
        SourceControlAuditEvent.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    store = EncryptedSourceCredentialStore("source-control-test-key-that-is-long-enough")
    return (
        SourceControlService(
            sessions,
            quant_gateway=SourceProbeGatewayStub(),  # type: ignore[arg-type]
            credential_protector=store,
            credential_resolver=CredentialResolverStub(store),
            clock=lambda: datetime(2026, 8, 19, 9, tzinfo=UTC),
        ),
        sessions,
    )


def test_source_control_is_platform_owned_and_probe_is_wealth_quant_delegated(
    tmp_path: Path,
) -> None:
    service, sessions = _service(tmp_path)
    admin = CatalogPrincipal(subject="user:admin", roles=frozenset({"admin"}))
    operator = CatalogPrincipal(subject="user:operator", roles=frozenset({"operator"}))

    connectors = service.list_source_connectors(admin)
    assert {item["code"] for item in connectors} >= {
        "akshare",
        "tushare",
        "ecb",
        "wind_indices",
        "news_file_import",
    }
    modes = {item["code"]: item["access_mode"] for item in connectors}
    assert modes["akshare"] == modes["tushare"] == "wealth_quant_adapter"
    assert modes["ecb"] == modes["wind_indices"] == "managed_public_observation"
    assert modes["news_file_import"] == "registered_file"

    configured = service.configure_source(
        "tushare",
        ConfigureSourceRequest(
            connector_revision=1,
            expected_lock_version=None,
            name="TuShare 研究来源",
            environment="development",
            credential_ref=None,
            credentials={"access_token": "never-persist-plain-token"},
            config={"timeout_seconds": 30},
            enabled=False,
            health_check_interval_seconds=3600,
            quota_policy={},
            compliance_policy={"purposes": ["research"]},
        ),
        admin,
    )
    source = configured["source"]
    assert isinstance(source, Mapping)
    source_id = str(source["id"])
    assert source["credential_configured"] is True

    enabled = service.set_source_enabled(
        source_id,
        SetSourceEnabledRequest(expected_lock_version=1, enabled=True),
        operator,
    )
    assert enabled["source"]["enabled"] is True  # type: ignore[index]
    checked = service.run_source_health_check(source_id, operator)
    assert checked["results"][0]["status"] == "healthy"  # type: ignore[index]
    assert service.probe_due(limit=10) == 0

    listed = service.list_sources(
        SourceCatalogFilter(),
        CatalogPageRequest(limit=10),
        admin,
    )
    assert listed["total"] == 1
    with sessions() as session:
        persisted = session.get(SourceControlConnection, source_id)
        assert persisted is not None
        assert "never-persist-plain-token" not in persisted.credential_ref
        assert session.scalar(sa.select(sa.func.count(SourceControlAuditEvent.id))) == 2
        assert session.scalar(sa.select(sa.func.count(SourceControlHealthObservation.id))) == 1


def test_source_control_metadata_has_no_wealth_data_foreign_keys() -> None:
    tables = (
        SourceControlConnection.__table__,
        SourceControlHealthObservation.__table__,
        SourceControlAuditEvent.__table__,
    )
    assert all(table.metadata is Base.metadata for table in tables)
    assert all(
        "wealth_data" not in foreign_key.target_fullname
        for table in tables
        for foreign_key in table.foreign_keys
    )


def test_source_control_http_api_uses_new_platform_control_plane(tmp_path: Path) -> None:
    service, _sessions = _service(tmp_path)
    app = create_app()
    principal = {"value": CatalogPrincipal(subject="user:admin", roles=frozenset({"admin"}))}
    app.dependency_overrides[get_source_control_service] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: principal["value"]
    client = TestClient(app)

    connectors = client.get("/api/v1/data/source-connectors")
    assert connectors.status_code == 200
    assert {item["code"] for item in connectors.json()} >= {
        "akshare",
        "tushare",
        "ecb",
        "wind_indices",
        "news_file_import",
    }

    configuration_url = "/api/v1/data/source-connectors/tushare/configuration"
    payload = {
        "connector_revision": 1,
        "name": "TuShare 研究来源",
        "environment": "development",
        "credentials": {"access_token": "never-persist-plain-token"},
        "config": {"timeout_seconds": 30},
        "enabled": False,
        "health_check_interval_seconds": 3600,
        "quota_policy": {},
        "compliance_policy": {"purposes": ["research"]},
    }
    created = client.put(configuration_url, json=payload)
    assert created.status_code == 200
    assert "never-persist-plain-token" not in json.dumps(created.json())
    source_id = created.json()["source"]["id"]

    conflict = client.put(configuration_url, json=payload)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "release_conflict"

    principal["value"] = CatalogPrincipal(
        subject="user:operator",
        roles=frozenset({"operator"}),
    )
    enabled = client.patch(
        f"/api/v1/data/sources/{source_id}/enabled",
        json={"expected_lock_version": 1, "enabled": True},
    )
    assert enabled.status_code == 200
    assert enabled.json()["source"]["enabled"] is True

    checked = client.post(f"/api/v1/data/sources/{source_id}/health-check", json={})
    assert checked.status_code == 200
    assert checked.json()["results"][0]["status"] == "healthy"
