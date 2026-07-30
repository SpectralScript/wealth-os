from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import cast

import pytest
import test_data_platform_query_fitness_kernel as query_kernel_fixtures
from fastapi.testclient import TestClient
from test_data_platform_access_evidence_kernel import (
    NOW as LINEAGE_NOW,
)
from test_data_platform_access_evidence_kernel import (
    SNAPSHOT_ID as LINEAGE_SNAPSHOT_ID,
)
from test_data_platform_access_evidence_kernel import (
    _receipt_request,
    _signer,
    _state,
)
from test_data_platform_access_evidence_kernel import (
    _uow_factory as lineage_uow_factory,
)
from test_data_platform_query_fitness_kernel import (
    DECISION_TIME,
    SNAPSHOT_AS_OF,
    SNAPSHOT_ID,
    _Kernel,
)
from test_data_platform_query_fitness_kernel import (
    _uow_factory as query_uow_factory,
)

from app.api.dependencies.data_platform import (
    get_data_platform_access_service,
    get_data_platform_principal,
)
from app.application.data import (
    AuditedAssetExporter,
    CatalogPrincipal,
    DataAccessService,
    QueryConsumptionRecorder,
    SnapshotLineageRecorder,
)
from app.infrastructure.data import LocalAssetExportStore
from app.main import create_app


@pytest.fixture
def query_kernel(tmp_path: Path) -> _Kernel:
    factory = cast(
        Callable[[Path], _Kernel],
        query_kernel_fixtures.kernel.__wrapped__,
    )
    return factory(tmp_path)


def _query_payload(*, limit: int = 2) -> dict[str, object]:
    return {
        "selector": {
            "asset_key": "cn_daily_bars",
            "release_channel": "research",
        },
        "mode": "snapshot",
        "purpose": "research",
        "scope": {
            "start": "2026-07-29T00:00:00Z",
            "end": SNAPSHOT_AS_OF.isoformat(),
            "partitions": [{"market": "CN", "trade_date": "2026-07"}],
            "entity_ids": ["000001.SZ"],
        },
        "decision_time": DECISION_TIME.isoformat(),
        "semantics": {"price": "raw"},
        "selected_fields": [
            "instrument_id",
            "trade_date",
            "close",
            "known_at",
        ],
        "limit": limit,
        "max_scan_bytes": 64 * 1024 * 1024,
    }


def _client(
    service: DataAccessService,
    *,
    roles: frozenset[str] = frozenset({"admin"}),
) -> tuple[TestClient, dict[str, CatalogPrincipal]]:
    app = create_app()
    principal = {
        "value": CatalogPrincipal(
            subject="user:data-access-test",
            roles=roles,
        )
    }
    app.dependency_overrides[get_data_platform_access_service] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: principal["value"]
    return TestClient(app), principal


def test_query_api_is_bounded_and_returns_signed_receipt(
    query_kernel: _Kernel,
) -> None:
    service = DataAccessService(
        uow_factory=query_uow_factory(query_kernel.state),
        query_service=query_kernel.query_service(),
        clock=lambda: DECISION_TIME + timedelta(minutes=2),
    )
    client, _ = _client(service, roles=frozenset({"viewer"}))

    response = client.post("/api/v1/data/query", json=_query_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["delivery_format"] == "json_records"
    assert body["row_count"] == 2
    assert body["truncated"] is True
    assert body["snapshot_id"] == SNAPSHOT_ID
    assert body["receipt"]["snapshot_id"] == SNAPSHOT_ID
    assert body["receipt"]["consumer_id"] == "user:data-access-test"
    assert body["receipt"]["persistence"] == "ephemeral_preview"
    assert body["receipt"]["signature"]["algorithm"] == "Ed25519"
    assert len(body["receipt"]["signature"]["signature"]) == 86
    serialized = json.dumps(body)
    assert "object_uri" not in serialized
    assert "manifest_uri" not in serialized
    assert "SELECT " not in serialized

    oversized = client.post(
        "/api/v1/data/query",
        json={**_query_payload(), "limit": 1_001},
    )
    assert oversized.status_code == 422

    arbitrary_sql = client.post(
        "/api/v1/data/query",
        json={**_query_payload(), "sql": "SELECT * FROM secrets"},
    )
    assert arbitrary_sql.status_code == 422


def test_export_api_requeries_and_returns_only_opaque_artifact_ref(
    query_kernel: _Kernel,
    tmp_path: Path,
) -> None:
    exporter = AuditedAssetExporter(
        store=LocalAssetExportStore(tmp_path / "exports"),
        signature_verifier=query_kernel.signer,
        clock=lambda: DECISION_TIME + timedelta(minutes=2),
    )
    service = DataAccessService(
        uow_factory=query_uow_factory(query_kernel.state),
        query_service=query_kernel.query_service(),
        export_port=exporter,
        clock=lambda: DECISION_TIME + timedelta(minutes=2),
    )
    client, _ = _client(service, roles=frozenset({"researcher"}))

    response = client.post(
        "/api/v1/data/exports",
        json={
            "query": _query_payload(limit=10),
            "format": "parquet",
            "reason": "approved_research_export",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["artifact_ref"].startswith("urn:wealth-quant:data-export:")
    assert body["receipt"]["persistence"] == "persisted"
    assert body["receipt"]["consumer_type"] == "data_export"
    assert body["artifact_hash"].startswith("sha256:")
    assert body["export_manifest_hash"].startswith("sha256:")
    assert "object_uri" not in body
    assert "manifest_uri" not in body
    export_id = body["export_id"]
    assert (
        tmp_path
        / "exports"
        / "exports"
        / SNAPSHOT_ID
        / export_id
        / "data.parquet"
    ).is_file()

    denied, _ = _client(service, roles=frozenset({"viewer"}))
    forbidden = denied.post(
        "/api/v1/data/exports",
        json={
            "query": _query_payload(),
            "format": "parquet",
            "reason": "viewer_export",
        },
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "permission_denied"


def test_lineage_api_returns_typed_bounded_graph_and_guards_consumers() -> None:
    state = _state()
    factory = lineage_uow_factory(state)
    SnapshotLineageRecorder(
        uow_factory=factory,
        clock=lambda: LINEAGE_NOW + timedelta(days=1, seconds=8),
    ).record(LINEAGE_SNAPSHOT_ID)
    QueryConsumptionRecorder(
        uow_factory=factory,
        signer=_signer(),
    ).record(_receipt_request())
    service = DataAccessService(
        uow_factory=factory,
        clock=lambda: LINEAGE_NOW + timedelta(days=1, seconds=10),
    )
    client, principal = _client(service)

    response = client.get(
        "/api/v1/data/lineage",
        params={
            "snapshot_id": LINEAGE_SNAPSHOT_ID,
            "include_consumers": True,
            "max_nodes": 200,
        },
    )

    assert response.status_code == 200
    body = response.json()
    node_types = {node["node_type"] for node in body["nodes"]}
    edge_types = {edge["edge_type"] for edge in body["edges"]}
    assert {
        "source",
        "source_stream",
        "extraction_event",
        "raw_object",
        "canonical_partition",
        "dataset_snapshot",
        "data_run",
        "lineage_job",
        "query_receipt",
        "consumer",
    } <= node_types
    assert {"contains_stream", "extracts", "produces_raw", "consumed_by"} <= edge_types
    serialized = json.dumps(body)
    assert "objects.local" not in serialized
    assert "manifest_uri" not in serialized

    bounded = client.get(
        "/api/v1/data/lineage",
        params={"snapshot_id": LINEAGE_SNAPSHOT_ID, "max_nodes": 2},
    )
    assert bounded.status_code == 200
    assert len(bounded.json()["nodes"]) == 2
    assert bounded.json()["truncated"] is True

    principal["value"] = CatalogPrincipal(
        subject="user:data-access-viewer",
        roles=frozenset({"viewer"}),
    )
    hidden_consumers = client.get(
        "/api/v1/data/lineage",
        params={
            "snapshot_id": LINEAGE_SNAPSHOT_ID,
            "include_consumers": True,
        },
    )
    assert hidden_consumers.status_code == 403


def test_openapi_has_single_target_access_contract_and_no_legacy_lineage_route() -> None:
    app = create_app()
    schema = app.openapi()

    assert {
        "/api/v1/data/query",
        "/api/v1/data/exports",
        "/api/v1/data/lineage",
    } <= set(schema["paths"])
    lineage_operation = schema["paths"]["/api/v1/data/lineage"]["get"]
    assert lineage_operation["responses"]["200"]["content"]["application/json"][
        "schema"
    ]["$ref"].endswith("/LineageGraphRead")

    route_source = (
        Path(__file__).resolve().parents[1] / "app/api/v1/data_platform.py"
    ).read_text()
    old_route_path = Path(__file__).resolve().parents[1] / "app/api/v1/data.py"
    assert "app.infrastructure" not in route_source
    assert "app.domain" not in route_source
    assert not old_route_path.exists()
