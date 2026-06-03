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


def test_stock_research_catalog_expands_stock_raw_provider_apis() -> None:
    from app.datahub.catalog.stock_research import STOCK_RESEARCH_PROVIDER_API_SPECS

    apis_by_code = {api.code: api for api in STOCK_RESEARCH_PROVIDER_API_SPECS}

    expected_tushare_stock_apis = {
        "tushare:stock_company",
        "tushare:stk_managers",
        "tushare:stk_premarket",
        "tushare:suspend_d",
        "tushare:weekly",
        "tushare:monthly",
        "tushare:stk_mins",
        "tushare:stk_limit",
        "tushare:limit_list_d",
        "tushare:stk_auction_o",
        "tushare:forecast",
        "tushare:express",
        "tushare:dividend",
        "tushare:fina_mainbz",
        "tushare:disclosure_date",
        "tushare:fina_audit",
        "tushare:margin",
        "tushare:margin_detail",
        "tushare:stk_holdernumber",
        "tushare:top10_holders",
        "tushare:top10_floatholders",
        "tushare:pledge_stat",
        "tushare:pledge_detail",
        "tushare:repurchase",
        "tushare:share_float",
        "tushare:stk_holdertrade",
    }
    expected_akshare_stock_apis = {
        "akshare:stock_sse_summary",
        "akshare:stock_szse_summary",
        "akshare:stock_individual_info_em",
        "akshare:stock_zh_a_spot_em",
        "akshare:stock_bid_ask_em",
        "akshare:stock_zh_a_hist_min_em",
        "akshare:stock_zh_a_tick_tx_js",
        "akshare:stock_zh_a_st_em",
        "akshare:stock_report_disclosure",
        "akshare:stock_yjbb_em",
        "akshare:stock_yjkb_em",
        "akshare:stock_yjyg_em",
        "akshare:stock_balance_sheet_by_report_em",
        "akshare:stock_profit_sheet_by_report_em",
        "akshare:stock_cash_flow_sheet_by_report_em",
        "akshare:stock_zygc_em",
        "akshare:stock_dividend_cninfo",
        "akshare:stock_hsgt_hold_stock_em",
        "akshare:stock_margin_sse",
        "akshare:stock_margin_szse",
        "akshare:stock_gpzy_profile_em",
        "akshare:stock_shareholder_num_detail_em",
        "akshare:stock_board_industry_name_em",
        "akshare:stock_board_industry_cons_em",
        "akshare:stock_board_concept_name_em",
        "akshare:stock_board_concept_cons_em",
        "akshare:stock_hot_rank_em",
        "akshare:stock_zt_pool_em",
    }

    assert expected_tushare_stock_apis.issubset(apis_by_code)
    assert expected_akshare_stock_apis.issubset(apis_by_code)
    assert apis_by_code["tushare:stk_limit"].params == (
        "ts_code",
        "trade_date",
        "start_date",
        "end_date",
    )
    assert apis_by_code["akshare:stock_zh_a_hist_min_em"].params == (
        "symbol",
        "period",
        "start_date",
        "end_date",
        "adjust",
    )
    assert apis_by_code["akshare:stock_profit_sheet_by_report_em"].group == "公司与财务"
    tushare_api_count = len(
        [api for api in STOCK_RESEARCH_PROVIDER_API_SPECS if api.provider_code == "tushare"]
    )
    akshare_api_count = len(
        [api for api in STOCK_RESEARCH_PROVIDER_API_SPECS if api.provider_code == "akshare"]
    )
    assert tushare_api_count >= 45
    assert akshare_api_count >= 50


def test_stock_research_catalog_includes_selected_stock_impact_cross_domain_apis() -> None:
    from app.datahub.catalog.stock_research import STOCK_RESEARCH_PROVIDER_API_SPECS

    apis_by_code = {api.code: api for api in STOCK_RESEARCH_PROVIDER_API_SPECS}

    expected_cross_domain_apis = {
        "tushare:shibor",
        "tushare:shibor_lpr",
        "tushare:fx_obasic",
        "tushare:fx_daily",
        "tushare:repo_daily",
        "tushare:cb_basic",
        "tushare:cb_daily",
        "akshare:macro_china_foreign_exchange_gold",
        "akshare:currency_boc_sina",
        "akshare:currency_boc_safe",
        "akshare:fx_spot_quote",
        "akshare:fx_swap_quote",
        "akshare:bond_spot_quote",
        "akshare:bond_spot_deal",
        "akshare:bond_zh_hs_spot",
        "akshare:bond_zh_hs_daily",
    }

    assert expected_cross_domain_apis.issubset(apis_by_code)
    assert apis_by_code["tushare:fx_daily"].group == "外汇"
    assert apis_by_code["tushare:repo_daily"].params == (
        "ts_code",
        "trade_date",
        "start_date",
        "end_date",
    )
    assert apis_by_code["akshare:currency_boc_sina"].params == (
        "symbol",
        "start_date",
        "end_date",
    )
    assert apis_by_code["akshare:bond_spot_quote"].group == "债券利率"
    assert "akshare:macro_china_postal_telecommunicational" not in apis_by_code
    assert "akshare:macro_china_passenger_load_factor" not in apis_by_code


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
