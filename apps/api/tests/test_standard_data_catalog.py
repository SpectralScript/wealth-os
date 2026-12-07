from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_standard_data_catalog,
)
from app.application.source_control_contracts import CatalogPrincipal
from app.application.standard_data_catalog import StandardDataCatalog
from app.main import create_app


def test_catalog_preserves_fixed_products_and_registers_external_sources() -> None:
    catalog = StandardDataCatalog()
    items = catalog.list_items()

    assert sum(item.update_policy.storage_mode == "persisted" for item in items) == 28
    observations = {
        item.code: item
        for item in items
        if item.update_policy.storage_mode == "managed_observation"
    }
    assert observations["global_market_quotes"].sources[0].connector_code == "sina_finance"
    assert observations["wind_all_a_daily_bars"].storage_strategy is None
    assert observations["etf_daily_sizes"].sources[0].api_name == "etf_share_size"
    assert observations["etf_product_snapshots"].sources[0].api_name == "etf_basic"
    assert observations["etf_iopv_quotes"].sources[0].api_name == "rt_etf_sz_iopv"
    assert observations["etf_equity_portfolio_snapshots"].sources[0].api_name == "fund_portfolio"
    assert catalog.get_item("etf_fee_schedules").sources[0].api_name == "etf_fee_evidence"
    assert (
        catalog.get_item("external_news_documents").update_policy.storage_mode
        == "registered_document"
    )
    margin = catalog.get_item("exchange_margin_balances")
    assert margin.sources[0].api_name == "margin"
    assert margin.primary_key == ("exchange", "trade_date", "known_at")
    assert margin.query_time_field == "trade_date"
    assert margin.update_policy.object_id_parameter == "exchange_id"
    terms = catalog.get_item("equity_index_futures_contract_terms")
    mapping = catalog.get_item("equity_index_futures_active_contracts")
    assert terms.sources[0].api_name == "fut_basic"
    assert mapping.sources[0].api_name == "fut_mapping"
    assert terms.primary_key == ("contract", "known_at")
    assert mapping.primary_key == ("series", "trade_date", "known_at")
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
    items = response.json()["items"]
    assert response.json()["total"] == len(items)
    assert sum(item["update_policy"]["storage_mode"] == "persisted" for item in items) == 28
    assert any(item["code"] == "ecb_reference_fx" for item in items)

    paths = set(app.openapi()["paths"])
    assert "/api/v1/data/standard-items/{item_code}/live" not in paths
    assert "/api/v1/data/standard-items/{item_code}/read" not in paths
