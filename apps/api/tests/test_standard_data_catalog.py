from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_standard_data_catalog,
)
from app.application.source_control_contracts import CatalogPrincipal
from app.application.standard_data_catalog import StandardDataCatalog
from app.main import create_app


def test_catalog_only_publishes_wealth_quant_snapshot_products() -> None:
    catalog = StandardDataCatalog()
    items = catalog.list_items()

    assert len(items) == 27
    assert all(item.update_policy.storage_mode == "persisted" for item in items)
    assert all(not item.code.startswith("live_") for item in items)
    assert {item.code for item in catalog.list_items(search="daily")} >= {
        "cn_a_daily_bars",
        "cn_index_daily_bars",
        "cn_fund_daily_bars",
    }


def test_standard_data_http_catalog_has_no_legacy_live_read_surface() -> None:
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        subject="user:catalog-reader",
        roles=frozenset({"viewer"}),
    )
    app.dependency_overrides[get_standard_data_catalog] = StandardDataCatalog
    client = TestClient(app)

    response = client.get("/api/v1/data/standard-items")
    assert response.status_code == 200
    assert response.json()["total"] == 27
    assert all(
        item["update_policy"]["storage_mode"] == "persisted"
        for item in response.json()["items"]
    )

    paths = set(app.openapi()["paths"])
    assert "/api/v1/data/standard-items/{item_code}/live" not in paths
    assert "/api/v1/data/standard-items/{item_code}/read" not in paths
