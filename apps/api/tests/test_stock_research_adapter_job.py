from datetime import date
from decimal import Decimal


def test_stock_research_adapter_registry_normalizes_tushare_daily_bars() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_daily_bars"]

    records = adapter.normalize(
        provider_code="tushare",
        rows=[
            {
                "ts_code": "600000.SH",
                "trade_date": "20260514",
                "open": 10.1,
                "high": 10.8,
                "low": 9.9,
                "close": 10.5,
                "vol": 1200000,
                "amount": 12345678.9,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.market == "CN_A"
    assert record.symbol == "600000.SH"
    assert record.trade_date == date(2026, 5, 14)
    assert record.close == Decimal("10.5")
    assert record.lineage["provider"] == "tushare"
    assert record.lineage["dataset"] == "cn_a_daily_bars"


def test_stock_research_adapter_registry_normalizes_akshare_daily_bars() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_daily_bars"]

    records = adapter.normalize(
        provider_code="akshare",
        rows=[
            {
                "日期": "2026-05-14",
                "股票代码": "600000",
                "开盘": "10.01",
                "最高": "10.50",
                "最低": "9.98",
                "收盘": "10.49",
                "成交量": "1195000",
                "成交额": "12550000.12",
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.market == "CN_A"
    assert record.symbol == "600000.SH"
    assert record.trade_date == date(2026, 5, 14)
    assert record.close == Decimal("10.49")
    assert record.lineage["provider"] == "akshare"
    assert record.lineage["dataset"] == "cn_a_daily_bars"


def test_stock_research_adapter_registry_rejects_unsupported_provider() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_daily_bars"]

    try:
        adapter.normalize(provider_code="unknown", rows=[])
    except ValueError as error:
        assert str(error) == "数据项 cn_a_daily_bars 不支持数据源 unknown。"
    else:
        raise AssertionError("unsupported provider should fail")


def test_stock_research_adapter_registry_normalizes_tushare_daily_indicators() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_daily_indicators"]

    records = adapter.normalize(
        provider_code="tushare",
        rows=[
            {
                "ts_code": "600000.SH",
                "trade_date": "20260514",
                "close": 10.5,
                "turnover_rate": 1.23,
                "pe_ttm": 8.9,
                "pb": 0.76,
                "total_mv": 1234567.89,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_a_daily_indicators"
    assert record.provider_code == "tushare"
    assert record.key == {"instrument_code": "600000.SH", "trade_date": "2026-05-14"}
    assert record.values["turnover_rate"] == 1.23
    assert record.values["pe_ttm"] == 8.9


def test_stock_research_adapter_registry_normalizes_tushare_financial_statement() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_financial_statements"]

    records = adapter.normalize(
        provider_code="tushare",
        provider_api="income",
        rows=[
            {
                "ts_code": "600000.SH",
                "ann_date": "20260430",
                "end_date": "20260331",
                "total_revenue": 123456.78,
                "n_income": 9876.54,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_a_financial_statements"
    assert record.key == {
        "instrument_code": "600000.SH",
        "period_end": "2026-03-31",
        "statement_type": "income",
    }
    assert record.values["announce_date"] == "2026-04-30"
    assert record.values["total_revenue"] == 123456.78


def test_stock_research_adapter_normalizes_point_in_time_fundamentals() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_finance_basic"]

    records = adapter.normalize(
        provider_code="tushare",
        provider_api="fina_indicator",
        rows=[
            {
                "ts_code": "600000.SH",
                "ann_date": "20260430",
                "end_date": "20260331",
                "roe": 18.2,
                "debt_to_assets": 64.5,
            }
        ],
    )

    assert adapter.target_table == "data_item_records"
    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_a_finance_basic"
    assert record.key == {
        "instrument_code": "600000.SH",
        "period_end": "2026-03-31",
    }
    assert record.values["announcement_date"] == "2026-04-30"
    assert record.values["roe_percent"] == 18.2
    assert record.values["debt_to_assets_percent"] == 64.5
    assert record.effective_at == date(2026, 3, 31)
    assert record.known_at == date(2026, 4, 30)


def test_stock_research_adapter_registry_normalizes_tushare_index_daily_bars() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_index_daily_bars"]

    records = adapter.normalize(
        provider_code="tushare",
        rows=[
            {
                "ts_code": "000300.SH",
                "trade_date": "20260514",
                "open": 3800.1,
                "high": 3820.2,
                "low": 3790.3,
                "close": 3810.4,
                "vol": 120000000,
                "amount": 234567890.1,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_index_daily_bars"
    assert record.key == {"index_code": "000300.SH", "trade_date": "2026-05-14"}
    assert record.values["close"] == 3810.4
    assert record.values["amount"] == 234567890.1


def test_stock_research_adapter_registry_normalizes_akshare_index_daily_bars() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_index_daily_bars"]

    records = adapter.normalize(
        provider_code="akshare",
        provider_api="index_zh_a_hist",
        rows=[
            {
                "指数代码": "000300",
                "日期": "2026-05-14",
                "开盘": "3800.1",
                "最高": "3820.2",
                "最低": "3790.3",
                "收盘": "3810.4",
                "成交量": "120000000",
                "成交额": "234567890.1",
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_index_daily_bars"
    assert record.provider_code == "akshare"
    assert record.key == {"index_code": "000300.SH", "trade_date": "2026-05-14"}
    assert record.values["close"] == "3810.4"
    assert record.values["amount"] == "234567890.1"
    assert record.lineage["provider_api"] == "index_zh_a_hist"


def test_stock_research_adapter_registry_normalizes_tushare_index_weights() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_index_weights"]

    records = adapter.normalize(
        provider_code="tushare",
        rows=[
            {
                "index_code": "000300.SH",
                "con_code": "600000.SH",
                "trade_date": "20260514",
                "weight": 0.85,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_index_weights"
    assert record.key == {
        "index_code": "000300.SH",
        "instrument_code": "600000.SH",
        "trade_date": "2026-05-14",
    }
    assert record.values["weight"] == 0.85


def test_stock_research_adapter_registry_normalizes_macro_indicator_rows() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_macro_indicators"]

    records = adapter.normalize(
        provider_code="tushare",
        provider_api="cn_cpi",
        rows=[
            {
                "month": "202604",
                "nt_val": 102.3,
                "nt_yoy": 2.3,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_macro_indicators"
    assert record.provider_code == "tushare"
    assert record.key == {"indicator_code": "cn_cpi", "period": "2026-04"}
    assert record.values["nt_yoy"] == 2.3


def test_stock_research_adapter_registry_normalizes_stock_news() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_stock_news"]

    records = adapter.normalize(
        provider_code="akshare",
        provider_api="stock_news_em",
        rows=[
            {
                "关键词": "600000",
                "新闻标题": "浦发银行发布经营动态",
                "新闻内容": "经营保持稳健。",
                "发布时间": "2026-05-30 09:00:00",
                "文章来源": "东方财富",
                "新闻链接": "https://example.com/news/1",
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_stock_news"
    assert record.key["document_id"]
    assert record.values["title"] == "浦发银行发布经营动态"
    assert record.values["publish_time"] == "2026-05-30 09:00:00"
    assert record.values["instrument_code"] == "600000.SH"


def test_stock_research_adapter_registry_normalizes_announcements() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_stock_announcements"]

    records = adapter.normalize(
        provider_code="tushare",
        provider_api="anns",
        rows=[
            {
                "ts_code": "600000.SH",
                "ann_date": "20260530",
                "title": "浦发银行一季度报告",
                "url": "https://example.com/ann/1",
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_stock_announcements"
    assert record.values["title"] == "浦发银行一季度报告"
    assert record.values["publish_time"] == "2026-05-30"
    assert record.values["instrument_code"] == "600000.SH"


def test_stock_research_adapter_registry_normalizes_market_sentiment() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_market_sentiment"]

    records = adapter.normalize(
        provider_code="akshare",
        provider_api="stock_news_em",
        rows=[
            {
                "关键词": "600000",
                "新闻标题": "浦发银行发布经营动态",
                "发布时间": "2026-05-30 09:00:00",
                "文章来源": "东方财富",
            },
            {
                "关键词": "000001",
                "新闻标题": "平安银行披露业务进展",
                "发布时间": "2026-05-30 10:30:00",
                "文章来源": "东方财富",
            },
            {
                "关键词": "600000",
                "新闻标题": "浦发银行回应市场关注",
                "发布时间": "2026-05-31 09:00:00",
                "文章来源": "东方财富",
            },
        ],
    )

    assert len(records) == 2
    assert records[0].data_item_code == "cn_market_sentiment"
    assert records[0].provider_code == "akshare"
    assert records[0].key == {"indicator_code": "stock_news_heat", "period": "2026-05-30"}
    assert records[0].values == {
        "article_count": 2,
        "related_instrument_count": 2,
        "source_count": 1,
    }
    assert records[0].lineage["provider_api"] == "stock_news_em"
    assert records[1].key == {"indicator_code": "stock_news_heat", "period": "2026-05-31"}
    assert records[1].values["article_count"] == 1


def test_stock_research_adapter_registry_normalizes_money_flow() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_money_flow"]

    records = adapter.normalize(
        provider_code="tushare",
        provider_api="moneyflow",
        rows=[
            {
                "ts_code": "600000.SH",
                "trade_date": "20260514",
                "buy_sm_amount": 123.4,
                "sell_sm_amount": 56.7,
                "net_mf_amount": 66.7,
            }
        ],
    )

    assert len(records) == 1
    record = records[0]
    assert record.data_item_code == "cn_a_money_flow"
    assert record.key == {
        "flow_scope": "stock",
        "instrument_code": "600000.SH",
        "trade_date": "2026-05-14",
    }
    assert record.values["net_mf_amount"] == 66.7


def test_stock_research_adapter_registry_normalizes_dragon_tiger_and_block_trade() -> None:
    from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY

    dragon_tiger = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_dragon_tiger"].normalize(
        provider_code="tushare",
        provider_api="top_list",
        rows=[
            {
                "ts_code": "600000.SH",
                "trade_date": "20260514",
                "name": "浦发银行",
                "net_amount": 1234.5,
            }
        ],
    )
    block_trades = STOCK_RESEARCH_ADAPTER_REGISTRY["cn_a_block_trades"].normalize(
        provider_code="tushare",
        provider_api="block_trade",
        rows=[
            {
                "ts_code": "600000.SH",
                "trade_date": "20260514",
                "price": 10.5,
                "vol": 100.0,
                "buyer": "机构专用",
            }
        ],
    )

    assert dragon_tiger[0].key == {
        "instrument_code": "600000.SH",
        "trade_date": "2026-05-14",
        "event_id": "tushare:top_list:600000.SH:2026-05-14:0",
    }
    assert dragon_tiger[0].values["net_amount"] == 1234.5
    assert block_trades[0].key == {
        "instrument_code": "600000.SH",
        "trade_date": "2026-05-14",
        "event_id": "tushare:block_trade:600000.SH:2026-05-14:0",
    }
    assert block_trades[0].values["buyer"] == "机构专用"
