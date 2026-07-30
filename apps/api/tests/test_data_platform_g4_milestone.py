from __future__ import annotations

import ast
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Self, cast

import httpx
import pytest
import test_data_platform_query_fitness_kernel as query_fixtures
from fastapi.testclient import TestClient
from test_data_platform_architecture import imported_modules
from test_data_platform_query_fitness_kernel import (
    DECISION_TIME,
    SNAPSHOT_AS_OF,
    _Kernel,
)

from app.api.dependencies.data_platform import (
    get_data_platform_access_service,
    get_data_platform_principal,
)
from app.application.data import (
    CatalogPrincipal,
    DataAccessService,
    QueryConsumptionRecorder,
    RepositorySnapshotResolver,
    UnifiedDataQueryService,
)
from app.application.data.asset_definitions.cn_a_daily_bars import (
    build_cn_a_daily_bars_definition,
)
from app.domain.data import AssetKey, ContractVersion
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
)
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[3]
SDK_SRC = REPO_ROOT / "packages" / "wealth_quant_data" / "src"
sys.path.insert(0, str(SDK_SRC))

from wealth_quant_data import (  # noqa: E402
    DataClient,
    DataScope,
    QueryRequest,
    RestrictedDataTools,
    SnapshotSelector,
)

ASSET_KEY = "cn_a_daily_bars"
PRINCIPAL = CatalogPrincipal(
    subject="user:g4-milestone",
    roles=frozenset({"viewer"}),
)
VOLATILE_RECEIPT_FIELDS = frozenset({"id", "receipt_hash", "signature"})
FORBIDDEN_LEGACY_DATA_MODULES = (
    "app.api.v1.data",
    "app.api.v1.data_products",
    "app.application.data_background",
    "app.application.data_bootstrap",
    "app.application.data_imports",
    "app.application.data_jobs",
    "app.application.data_overview",
    "app.application.data_products",
    "app.application.data_providers",
    "app.application.data_records",
    "app.application.data_sources",
    "app.application.data_workspace",
    "app.datahub",
    "app.models.data_product",
    "app.models.datahub",
    "app.models.market_data",
    "app.schemas.data_products",
    "app.schemas.datahub",
)
TARGET_API_FILES = (
    REPO_ROOT / "apps/api/app/api/v1/data_platform.py",
    REPO_ROOT / "apps/api/app/api/dependencies/data_platform.py",
)
TARGET_CODE_ROOTS = (
    REPO_ROOT / "apps/api/app/domain/data",
    REPO_ROOT / "apps/api/app/application/data",
    REPO_ROOT / "apps/api/app/infrastructure/data",
    REPO_ROOT / "apps/api/app/workers/data",
    SDK_SRC / "wealth_quant_data",
)


class _G4Contracts:
    def __init__(self, contract: object) -> None:
        self.contract = contract

    def get_revision(
        self,
        asset_key: AssetKey,
        version: ContractVersion,
    ) -> object | None:
        contract = self.contract
        if (
            asset_key == AssetKey(ASSET_KEY)
            and version == cast(object, contract).version  # type: ignore[attr-defined]
        ):
            return contract
        return None

    def get_active(self, asset_key: AssetKey) -> object | None:
        return self.contract if asset_key == AssetKey(ASSET_KEY) else None


class _G4UnitOfWork(query_fixtures._Uow):
    def __enter__(self) -> Self:
        super().__enter__()
        self.data_contracts = _G4Contracts(self._state.contract)  # type: ignore[assignment]
        return self


class _TestClientTransport(httpx.BaseTransport):
    """让真实 SDK 经 HTTP wire contract 访问同一个 FastAPI TestClient。"""

    def __init__(self, client: TestClient) -> None:
        self._client = client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self._client.request(
            request.method,
            request.url.raw_path.decode(),
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(
            response.status_code,
            headers=response.headers,
            content=response.content,
            request=request,
        )


@pytest.fixture
def g4_kernel(tmp_path: Path) -> _Kernel:
    factory = cast(Callable[[Path], _Kernel], query_fixtures.kernel.__wrapped__)
    kernel = factory(tmp_path)
    formal_definition = build_cn_a_daily_bars_definition()
    kernel.state.asset = replace(
        kernel.state.asset,
        asset_key=formal_definition.asset.asset_key,
        name=formal_definition.asset.name,
        description=formal_definition.asset.description,
    )
    return kernel


def _g4_uow_factory(kernel: _Kernel) -> Callable[[], _G4UnitOfWork]:
    return lambda: _G4UnitOfWork(kernel.state)


def _access_service(kernel: _Kernel) -> DataAccessService:
    uow_factory = cast(object, _g4_uow_factory(kernel))
    resolver = RepositorySnapshotResolver(
        uow_factory=uow_factory,  # type: ignore[arg-type]
        clock=lambda: DECISION_TIME,
    )
    query_service = UnifiedDataQueryService(
        resolver=resolver,
        snapshot_query_port=kernel.snapshot_port,
        point_in_time_query_port=kernel.pit_port,
        consumption_recorder=QueryConsumptionRecorder(
            uow_factory=uow_factory,  # type: ignore[arg-type]
            signer=kernel.signer,
        ),
        clock=lambda: DECISION_TIME + timedelta(minutes=2),
    )
    return DataAccessService(
        uow_factory=uow_factory,  # type: ignore[arg-type]
        query_service=query_service,
        clock=lambda: DECISION_TIME + timedelta(minutes=2),
    )


def _api_payload() -> dict[str, object]:
    return {
        "selector": {
            "asset_key": ASSET_KEY,
            "release_channel": "research",
        },
        "mode": "snapshot",
        "purpose": "research",
        "scope": {
            "start": query_fixtures.NOW.isoformat(),
            "end": SNAPSHOT_AS_OF.isoformat(),
            "partitions": [{"market": "CN", "trade_date": "2026-07"}],
            "entity_ids": [],
        },
        "decision_time": DECISION_TIME.isoformat(),
        "semantics": {"price": "raw"},
        "selected_fields": [
            "instrument_id",
            "trade_date",
            "close",
            "known_at",
        ],
        "limit": 2,
        "max_scan_bytes": 64 * 1024 * 1024,
    }


def _sdk_request() -> QueryRequest:
    return QueryRequest(
        selector=SnapshotSelector.channel(ASSET_KEY, "research"),
        purpose="research",
        scope=DataScope(
            start=query_fixtures.NOW,
            end=SNAPSHOT_AS_OF,
            partitions=({"market": "CN", "trade_date": "2026-07"},),
        ),
        decision_time=DECISION_TIME,
        semantics={"price": "raw"},
        selected_fields=(
            "instrument_id",
            "trade_date",
            "close",
            "known_at",
        ),
        limit=2,
        max_scan_bytes=64 * 1024 * 1024,
    )


def _receipt_evidence(receipt: dict[str, object]) -> dict[str, object]:
    return {
        key: value
        for key, value in receipt.items()
        if key not in VOLATILE_RECEIPT_FIELDS
    }


def test_daily_bars_api_sdk_and_agent_share_snapshot_and_receipt_evidence(
    g4_kernel: _Kernel,
) -> None:
    service = _access_service(g4_kernel)
    app = create_app()
    app.dependency_overrides[get_data_platform_access_service] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL

    with TestClient(app) as api_client:
        api_response = api_client.post("/api/v1/data/query", json=_api_payload())
        assert api_response.status_code == 200
        api_result = api_response.json()

        with DataClient(
            base_url="https://g4-milestone.test",
            token="test-token",
            transport=_TestClientTransport(api_client),
        ) as sdk_client:
            sdk_result = sdk_client.query(_sdk_request())
            agent_result = RestrictedDataTools(
                sdk_client
            ).query_data_asset_preview(_sdk_request())

    receipts = (
        cast(dict[str, object], api_result["receipt"]),
        sdk_result.receipt.to_dict(),
        agent_result.receipt.to_dict(),
    )
    evidence = tuple(_receipt_evidence(receipt) for receipt in receipts)

    assert build_cn_a_daily_bars_definition().asset.asset_key == AssetKey(ASSET_KEY)
    assert api_result["snapshot_id"] == sdk_result.snapshot_id == agent_result.snapshot_id
    assert api_result["row_count"] == sdk_result.row_count == agent_result.row_count == 2
    assert len({cast(str, receipt["id"]) for receipt in receipts}) == 3
    assert len({cast(str, receipt["receipt_hash"]) for receipt in receipts}) == 3
    assert evidence[0] == evidence[1] == evidence[2]
    assert evidence[0]["snapshot_id"] == g4_kernel.state.snapshot.id
    assert evidence[0]["release_generation"] == 1
    assert cast(str, evidence[0]["manifest_hash"]).startswith("sha256:")
    assert cast(str, evidence[0]["query_hash"]).startswith("sha256:")
    assert cast(str, evidence[0]["result_hash"]).startswith("sha256:")


def _absolute_imports(path: Path) -> set[str]:
    source = path.read_text(encoding="utf-8")
    if path.is_relative_to(REPO_ROOT / "apps/api/app"):
        return imported_modules(path, source)
    imports: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imports.add(node.module)
    return imports


def test_g4_target_runtime_does_not_import_legacy_data_modules_or_tables() -> None:
    target_files = [
        *TARGET_API_FILES,
        *(
            path
            for root in TARGET_CODE_ROOTS
            for path in sorted(root.rglob("*.py"))
        ),
    ]
    violations = [
        f"{path.relative_to(REPO_ROOT)} -> {imported}"
        for path in target_files
        for imported in sorted(_absolute_imports(path))
        if any(
            imported == prefix or imported.startswith(f"{prefix}.")
            for prefix in FORBIDDEN_LEGACY_DATA_MODULES
        )
    ]

    assert violations == []
    assert DataPlatformBase.metadata.tables
    assert {
        table.schema for table in DataPlatformBase.metadata.tables.values()
    } == {DATA_PLATFORM_SCHEMA}
    assert all(
        table.fullname.startswith(f"{DATA_PLATFORM_SCHEMA}.")
        for table in DataPlatformBase.metadata.tables.values()
    )


def test_g8_only_exposes_target_data_route_handler() -> None:
    app = create_app()
    endpoint_modules = {
        route.path: route.endpoint.__module__
        for route in app.routes
        if hasattr(route, "endpoint")
    }

    assert endpoint_modules["/api/v1/data/query"] == "app.api.v1.data_platform"
    assert endpoint_modules["/api/v1/data/assets"] == "app.api.v1.data_platform"
    assert "/api/v1/data/products" not in endpoint_modules
    assert "/api/v1/data/product-workspace" not in endpoint_modules
