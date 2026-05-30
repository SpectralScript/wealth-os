import asyncio
from dataclasses import dataclass


def test_stock_research_catalog_filters_stock_impact_domain() -> None:
    from app.datahub.catalog.stock_research import (
        STOCK_RESEARCH_DATA_ITEM_SPECS,
        STOCK_RESEARCH_PROVIDER_API_SPECS,
        data_item_codes_by_group,
    )

    item_codes = {item.code for item in STOCK_RESEARCH_DATA_ITEM_SPECS}
    api_codes = {api.code for api in STOCK_RESEARCH_PROVIDER_API_SPECS}

    assert {
        "cn_a_daily_bars",
        "cn_a_finance_basic",
        "cn_stock_news",
        "cn_stock_announcements",
        "cn_macro_indicators",
        "cn_market_sentiment",
    }.issubset(item_codes)
    assert "cn_fund_nav" not in item_codes
    assert "crypto_daily_bars" not in item_codes
    assert "akshare:stock_zh_a_hist" in api_codes
    assert "tushare:daily" in api_codes
    assert "tushare:cn_gdp" in api_codes
    assert "akshare:macro_china_lpr" in api_codes
    assert "tushare:moneyflow" in api_codes
    assert "akshare:stock_hsgt_fund_flow_summary_em" in api_codes
    assert all(api.domain == "stock_research" for api in STOCK_RESEARCH_PROVIDER_API_SPECS)

    groups = data_item_codes_by_group()
    assert "股票行情" in groups
    assert "宏观经济" in groups
    assert "新闻公告" in groups
    assert "cn_macro_indicators" in groups["宏观经济"]
    assert "cn_a_money_flow" in groups["资金与交易结构"]
    assert "cn_a_dragon_tiger" in groups["资金与交易结构"]
    assert "cn_a_block_trades" in groups["资金与交易结构"]


def test_stock_research_adapter_registry_contains_existing_ashare_items() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    assert set(STOCK_RESEARCH_ADAPTER_REGISTRY) >= {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }
    daily_bar_adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_daily_bars"]

    assert daily_bar_adapter.target_table == "daily_bars"
    assert daily_bar_adapter.provider_apis["tushare"] == "daily"
    assert daily_bar_adapter.provider_apis["akshare"] == "stock_zh_a_hist"
    assert daily_bar_adapter.transform_version == "cn_a_daily_bars.v1"


def test_raw_fetcher_calls_tushare_query_with_fields_and_params() -> None:
    from app.datahub.raw_fetcher import RawDataRequest, fetch_raw_data

    @dataclass
    class FakeTushareClient:
        queries: list[tuple[str, dict[str, object]]]

        def query(self, api_name: str, **params: object) -> dict[str, object]:
            self.queries.append((api_name, params))
            return {"fields": ["ts_code"], "items": [["600000.SH"]]}

    client = FakeTushareClient(queries=[])
    result = asyncio.run(
        fetch_raw_data(
            RawDataRequest(
                provider_code="tushare",
                api_name="stock_basic",
                params={"list_status": "L"},
                fields=["ts_code", "name"],
            ),
            tushare_client=client,
        )
    )

    assert client.queries == [
        (
            "stock_basic",
            {"fields": "ts_code,name", "list_status": "L"},
        )
    ]
    assert result.provider_code == "tushare"
    assert result.api_name == "stock_basic"
    assert result.rows == [{"ts_code": "600000.SH"}]
    assert result.row_count == 1


def test_raw_fetcher_calls_akshare_function_with_params() -> None:
    from app.datahub.raw_fetcher import RawDataRequest, fetch_raw_data

    class FakeAKShareClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def stock_zh_a_hist(self, **params: object) -> list[dict[str, object]]:
            self.calls.append(params)
            return [{"日期": "2026-05-14", "收盘": "10.49"}]

    client = FakeAKShareClient()
    result = asyncio.run(
        fetch_raw_data(
            RawDataRequest(
                provider_code="akshare",
                api_name="stock_zh_a_hist",
                params={"symbol": "600000", "period": "daily"},
            ),
            akshare_client=client,
        )
    )

    assert client.calls == [{"symbol": "600000", "period": "daily"}]
    assert result.provider_code == "akshare"
    assert result.api_name == "stock_zh_a_hist"
    assert result.rows == [{"日期": "2026-05-14", "收盘": "10.49"}]
    assert result.row_count == 1


def test_raw_data_result_builds_snapshot_values_with_stable_hash() -> None:
    from app.datahub.raw_fetcher import RawDataResult

    result = RawDataResult(
        provider_code="akshare",
        api_name="stock_news_em",
        params={"symbol": "600000"},
        fields=["标题", "发布时间"],
        rows=[{"标题": "浦发银行新闻", "发布时间": "2026-05-30 09:00:00"}],
    )

    snapshot_values = result.to_snapshot_values(dataset="cn_stock_news")

    assert snapshot_values["provider_code"] == "akshare"
    assert snapshot_values["api_name"] == "stock_news_em"
    assert snapshot_values["dataset"] == "cn_stock_news"
    assert snapshot_values["params"] == {"symbol": "600000"}
    assert snapshot_values["fields"] == ["标题", "发布时间"]
    assert snapshot_values["row_count"] == 1
    assert snapshot_values["payload"] == {
        "rows": [{"标题": "浦发银行新闻", "发布时间": "2026-05-30 09:00:00"}]
    }
    assert isinstance(snapshot_values["payload_hash"], str)
    assert snapshot_values["payload_hash"].startswith("sha256:")
