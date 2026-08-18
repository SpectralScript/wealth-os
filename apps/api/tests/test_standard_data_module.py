from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_live_standard_data_service,
    get_materialized_standard_data_service,
)
from app.application.data import (
    CatalogPrincipal,
    DataPlatformUnitOfWorkFactory,
)
from app.application.data.connectors import ConnectorCredentials
from app.application.data.materialized_standard_data import (
    MaterializedStandardDataService,
    StandardDataMaterializationResult,
    calculate_standard_data_fresh_until,
)
from app.application.data.source_packages import (
    SourcePackageRegistration,
    SourcePackageRegistry,
)
from app.application.data.source_replica_catalog import SOURCE_REPLICA_API_CONTRACTS
from app.application.data.standard_data import (
    LiveStandardDataRequest,
    StandardDataApplicationService,
    StandardDataPythonStrategyInterface,
    StandardDataReadRequest,
)
from app.application.data.standard_data_catalog import (
    STANDARD_DATA_CATEGORY_PATHS,
    STANDARD_DATA_SOURCE_REFERENCES_BY_API,
    STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API,
    STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE,
    StandardDataCatalog,
    StandardDataExpirationPolicy,
)
from app.application.data.standard_data_converters import (
    convert_standard_data,
    standard_exchange_code,
    standard_index_code,
    standard_security_code,
)
from app.application.data.standard_data_coverage import (
    merge_standard_data_rows,
)
from app.application.data.standard_data_filters import (
    StandardDataFilter,
    filter_standard_data_rows,
)
from app.application.data.standard_data_runtime import (
    LiveStandardDataResult,
    LiveStandardDataService,
    StandardDataRequestError,
    StandardDataSourceUnavailableError,
    fetch_standard_package_payload_bundle,
    standard_package_request_plans,
)
from app.domain.data import (
    ConnectorCode,
    ContentHash,
    CredentialRef,
    Source,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    LocalImmutableObjectBackend,
    SqlAlchemyDataPlatformUnitOfWork,
    SqlAlchemyLayeredDataPartitionStore,
    create_data_platform_session_factory,
)
from app.infrastructure.data.builtin_source_catalog import ensure_supported_source_definitions
from app.main import create_app

NOW = datetime(2026, 7, 31, 10, tzinfo=UTC)
CN_TIMEZONE = ZoneInfo("Asia/Shanghai")
SECURITY_CODES = {"000001": "000001.SZ", "000001.SZ": "000001.SZ"}
PRINCIPAL = CatalogPrincipal(subject="user:standard-data-viewer", roles=frozenset({"viewer"}))
SAMPLE_SOURCE_ROWS_BY_API: dict[str, list[dict[str, object]]] = {
    "stock_basic": [
        {
            "ts_code": "000001.SZ",
            "symbol": "000001",
            "name": "平安银行",
            "exchange": "SZSE",
            "market": "主板",
            "list_status": "L",
            "list_date": "19910403",
        }
    ],
    "trade_cal": [
        {
            "exchange": "SSE",
            "cal_date": "20260730",
            "is_open": 1,
            "pretrade_date": "20260729",
        }
    ],
    "daily": [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260730",
            "open": 10,
            "high": 11,
            "low": 9,
            "close": 10.5,
            "vol": 12,
            "amount": 34,
        }
    ],
    "daily_basic": [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260730",
            "close": 10.5,
            "turnover_rate": 1.4,
            "turnover_rate_f": 1.2,
            "volume_ratio": 0.8,
            "pe": 8.5,
            "pe_ttm": 8,
            "pb": 0.9,
            "ps": 1.1,
            "ps_ttm": 1.0,
            "dv_ratio": 1.9,
            "dv_ttm": 2.1,
            "total_share": 100,
            "float_share": 80,
            "free_share": 60,
            "total_mv": 10,
            "circ_mv": 8,
        }
    ],
    "namechange": [
        {
            "ts_code": "000001.SZ",
            "name": "ST平安",
            "start_date": "20260701",
            "end_date": "20260730",
            "ann_date": "20260630",
            "change_reason": "实施其他风险警示",
        }
    ],
    "suspend_d": [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260730",
            "suspend_timing": "09:30-10:30",
            "suspend_type": "S",
        }
    ],
    "stk_limit": [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260730",
            "pre_close": 10,
            "up_limit": 11,
            "down_limit": 9,
        }
    ],
    "moneyflow": [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260730",
            "buy_sm_vol": 100,
            "buy_sm_amount": 10,
            "sell_sm_vol": 30,
            "sell_sm_amount": 3,
            "buy_md_vol": 80,
            "buy_md_amount": 8,
            "sell_md_vol": 20,
            "sell_md_amount": 2,
            "buy_lg_vol": 70,
            "buy_lg_amount": 7,
            "sell_lg_vol": 40,
            "sell_lg_amount": 4,
            "buy_elg_vol": 60,
            "buy_elg_amount": 6,
            "sell_elg_vol": 50,
            "sell_elg_amount": 5,
            "net_mf_vol": 321,
            "net_mf_amount": 42,
        }
    ],
    "margin_detail": [
        {
            "ts_code": "000001.SZ",
            "trade_date": "20260730",
            "name": "平安银行",
            "rzye": 100,
            "rqye": 10,
            "rzmre": 20,
            "rzche": 15,
            "rqmcl": 2,
            "rqchl": 1,
            "rqyl": 3,
            "rzrqye": 110,
        }
    ],
    "share_float": [
        {
            "ts_code": "000001.SZ",
            "ann_date": "20260701",
            "float_date": "20260730",
            "float_share": 25_076_106,
            "float_ratio": 0.5,
            "holder_name": "示例股东",
            "share_type": "首发原股东限售股份",
        }
    ],
    "forecast": [
        {
            "ts_code": "000001.SZ",
            "ann_date": "20260720",
            "first_ann_date": "20260718",
            "end_date": "20260630",
            "type": "预增",
            "p_change_min": 5,
            "p_change_max": 10,
            "net_profit_min": 50_000,
            "net_profit_max": 55_000,
            "last_parent_net": 45_000,
            "summary": "预计净利润增长",
            "change_reason": "主营业务增长",
        }
    ],
    "express": [
        {
            "ts_code": "000001.SZ",
            "ann_date": "20260720",
            "end_date": "20260630",
            "revenue": 100,
            "operate_profit": 20,
            "total_profit": 18,
            "n_income": 10,
            "total_assets": 1_000,
            "total_hldr_eqy_exc_min_int": 500,
            "diluted_eps": 0.2,
            "diluted_roe": 2.5,
            "yoy_net_profit": 8,
            "bps": 5,
            "yoy_sales": 6,
            "yoy_op": 7,
            "yoy_tp": 8,
            "yoy_dedu_np": 9,
            "yoy_eps": 10,
            "yoy_roe": 11,
            "growth_assets": 12,
            "yoy_equity": 13,
            "growth_bps": 14,
            "or_last_year": 90,
            "op_last_year": 16,
            "tp_last_year": 15,
            "np_last_year": 8,
            "eps_last_year": 0.18,
            "open_net_assets": 450,
            "open_bps": 4.5,
            "perf_summary": "业绩稳步增长",
            "is_audit": 1,
            "remark": "未经正式年报替代",
        }
    ],
    "anns_d": [
        {
            "ts_code": "000001.SZ",
            "ann_date": "20260720",
            "name": "平安银行",
            "title": "2026年半年度业绩公告",
            "url": "https://example.com/announcement.pdf",
            "rec_time": "2026-07-20 18:30:00",
        }
    ],
    "adj_factor": [{"ts_code": "000001.SZ", "trade_date": "20260730", "adj_factor": 1.23}],
    "fina_indicator": [
        {
            "ts_code": "000001.SZ",
            "end_date": "20260630",
            "ann_date": "20260720",
            "roe_waa": 9,
        }
    ],
    "income": [
        {
            "ts_code": "000001.SZ",
            "end_date": "20260630",
            "ann_date": "20260720",
            "revenue": 100,
        }
    ],
    "balancesheet": [],
    "cashflow": [],
    "dividend": [
        {
            "ts_code": "000001.SZ",
            "ann_date": "20260720",
            "end_date": "20260630",
            "div_proc": "实施",
            "cash_div_tax": 0.1,
        }
    ],
    "index_daily": [
        {
            "ts_code": "000300.SH",
            "trade_date": "20260730",
            "open": 4000,
            "high": 4050,
            "low": 3990,
            "close": 4020,
            "vol": 12,
            "amount": 34,
        }
    ],
    "index_basic": [
        {
            "ts_code": "000300.SH",
            "name": "沪深300",
            "fullname": "沪深300指数",
            "market": "CSI",
            "publisher": "中证指数有限公司",
            "index_type": "规模指数",
            "category": "宽基指数",
            "base_date": "20041231",
            "base_point": 1_000,
            "list_date": "20050408",
            "weight_rule": "自由流通市值加权",
            "desc": "反映沪深市场大盘股表现",
            "exp_date": None,
        }
    ],
    "index_weight": [
        {
            "index_code": "000300.SH",
            "trade_date": "20260730",
            "con_code": "000001.SZ",
            "weight": 1.2,
        }
    ],
    "index_classify": [
        {
            "index_code": "850111.SI",
            "industry_name": "银行",
            "level": "L3",
            "src": "SW2021",
        }
    ],
    "index_member_all": [
        {
            "l3_code": "850111.SI",
            "l3_name": "银行",
            "ts_code": "000001.SZ",
            "in_date": "20210101",
        }
    ],
    "fund_basic": [
        {
            "ts_code": "510300.SH",
            "name": "沪深300ETF",
            "market": "E",
            "fund_type": "股票型",
            "status": "L",
        }
    ],
    "fund_daily": [
        {
            "ts_code": "510300.SH",
            "trade_date": "20260730",
            "open": 4,
            "high": 4.2,
            "low": 3.9,
            "close": 4.1,
            "vol": 12,
            "amount": 34,
        }
    ],
    "fund_nav": [
        {
            "ts_code": "510300.SH",
            "ann_date": "20260731",
            "nav_date": "20260730",
            "unit_nav": 4.1,
            "accum_nav": 4.5,
            "accum_div": 0.4,
            "net_asset": 100_000_000,
            "total_netasset": 100_000_000,
            "adj_nav": 4.6,
        }
    ],
    "fund_adj": [{"ts_code": "510300.SH", "trade_date": "20260730", "adj_factor": 1.2}],
    "cn_gdp": [{"quarter": "2026Q2", "gdp": 100, "gdp_yoy": 5}],
    "cn_cpi": [{"month": "202606", "nt_val": 100.5, "nt_yoy": 0.5}],
    "cn_pmi": [{"month": "202606", "pmi010000": 50.1}],
    "shibor": [{"date": "20260730", "on": 1.5, "1w": 1.6}],
    "shibor_lpr": [{"date": "20260730", "1y": 3.0, "5y": 3.5}],
    "macro_china_gdp": [{"季度": "2026年第2季度", "国内生产总值-绝对值": 100}],
    "rate_interbank": [
        {
            "报告日": "2026-07-30",
            "利率": 1.5,
        }
    ],
    "stock_zh_a_spot_em": [{"代码": "000001", "名称": "平安银行", "最新价": 10.5}],
    "fund_etf_spot_em": [{"代码": "510300", "名称": "沪深300ETF", "最新价": 4.1}],
    "stock_zh_index_spot_em": [{"代码": "sh000300", "名称": "沪深300", "最新价": 4020}],
}

# 这些接口可能因当前 TuShare 账号积分或权限不足而无法在线调用。测试固定使用
# 官方文档定义的输出字段，保证实现完整性不依赖本机 Token 当下的访问范围。
TUSHARE_DOCUMENT_SAMPLE_FIELDS: dict[str, frozenset[str]] = {
    "namechange": frozenset(
        {"ts_code", "name", "start_date", "end_date", "ann_date", "change_reason"}
    ),
    "suspend_d": frozenset({"ts_code", "trade_date", "suspend_timing", "suspend_type"}),
    "stk_limit": frozenset({"ts_code", "trade_date", "pre_close", "up_limit", "down_limit"}),
    "moneyflow": frozenset(
        {
            "ts_code",
            "trade_date",
            "buy_sm_vol",
            "buy_sm_amount",
            "sell_sm_vol",
            "sell_sm_amount",
            "buy_md_vol",
            "buy_md_amount",
            "sell_md_vol",
            "sell_md_amount",
            "buy_lg_vol",
            "buy_lg_amount",
            "sell_lg_vol",
            "sell_lg_amount",
            "buy_elg_vol",
            "buy_elg_amount",
            "sell_elg_vol",
            "sell_elg_amount",
            "net_mf_vol",
            "net_mf_amount",
        }
    ),
    "margin_detail": frozenset(
        {
            "trade_date",
            "ts_code",
            "name",
            "rzye",
            "rqye",
            "rzmre",
            "rqyl",
            "rzche",
            "rqchl",
            "rqmcl",
            "rzrqye",
        }
    ),
    "share_float": frozenset(
        {
            "ts_code",
            "ann_date",
            "float_date",
            "float_share",
            "float_ratio",
            "holder_name",
            "share_type",
        }
    ),
    "forecast": frozenset(
        {
            "ts_code",
            "ann_date",
            "end_date",
            "type",
            "p_change_min",
            "p_change_max",
            "net_profit_min",
            "net_profit_max",
            "last_parent_net",
            "first_ann_date",
            "summary",
            "change_reason",
        }
    ),
    "express": frozenset(
        {
            "ts_code",
            "ann_date",
            "end_date",
            "revenue",
            "operate_profit",
            "total_profit",
            "n_income",
            "total_assets",
            "total_hldr_eqy_exc_min_int",
            "diluted_eps",
            "diluted_roe",
            "yoy_net_profit",
            "bps",
            "yoy_sales",
            "yoy_op",
            "yoy_tp",
            "yoy_dedu_np",
            "yoy_eps",
            "yoy_roe",
            "growth_assets",
            "yoy_equity",
            "growth_bps",
            "or_last_year",
            "op_last_year",
            "tp_last_year",
            "np_last_year",
            "eps_last_year",
            "open_net_assets",
            "open_bps",
            "perf_summary",
            "is_audit",
            "remark",
        }
    ),
    "anns_d": frozenset({"ann_date", "ts_code", "name", "title", "url", "rec_time"}),
    "index_basic": frozenset(
        {
            "ts_code",
            "name",
            "fullname",
            "market",
            "publisher",
            "index_type",
            "category",
            "base_date",
            "base_point",
            "list_date",
            "weight_rule",
            "desc",
            "exp_date",
        }
    ),
    "fund_nav": frozenset(
        {
            "ts_code",
            "ann_date",
            "nav_date",
            "unit_nav",
            "accum_nav",
            "accum_div",
            "net_asset",
            "total_netasset",
            "adj_nav",
        }
    ),
    "fund_adj": frozenset({"ts_code", "trade_date", "adj_factor"}),
}


def persisted_standard_data_item_codes() -> tuple[str, ...]:
    return tuple(
        item.code
        for item in StandardDataCatalog().list_items()
        if item.update_policy.storage_mode == "persisted"
    )


@pytest.mark.parametrize(
    ("api_name", "documented_fields"),
    TUSHARE_DOCUMENT_SAMPLE_FIELDS.items(),
)
def test_permission_gated_tushare_document_contracts_are_tested_offline(
    api_name: str,
    documented_fields: frozenset[str],
) -> None:
    """当前账号无接口权限时，仍按官方输出契约验证完整字段形状。"""

    assert frozenset(SAMPLE_SOURCE_ROWS_BY_API[api_name][0]) == documented_fields


def test_catalog_covers_medium_low_frequency_and_live_boundaries() -> None:
    items = StandardDataCatalog().list_items()

    assert len(items) == 30
    assert {item.code for item in items} >= {
        "cn_a_daily_bars",
        "cn_a_daily_valuation",
        "cn_a_financial_facts",
        "cn_a_suspensions",
        "cn_a_price_limits",
        "cn_a_money_flows",
        "cn_a_earnings_forecasts",
        "cn_a_announcements",
        "cn_index_constituents",
        "cn_index_master",
        "cn_fund_daily_bars",
        "cn_fund_nav",
        "cn_macro_indicators",
        "live_cn_a_quotes",
    }
    for item in items:
        assert item.sources
        assert item.converter_ref
        if item.update_policy.storage_mode == "persisted":
            assert item.update_policy.trigger == "on_request_materialized"
            assert item.update_policy.expiration_policy is not None
            assert item.update_policy.storage_scope is not None
            assert {field.name for field in item.fields} >= {"known_at", "ingested_at"}
        else:
            assert item.update_policy.trigger == "on_request"


def test_internal_standard_data_service_is_the_shared_business_entry() -> None:
    captured: dict[str, object] = {}
    expected = object()

    class MaterializedService:
        def read(self, item_code: str, **parameters: object) -> object:
            captured.update({"item_code": item_code, **parameters})
            return expected

    service = StandardDataApplicationService(
        materialized=cast(MaterializedStandardDataService, MaterializedService()),
        live=cast(LiveStandardDataService, object()),
    )
    request = StandardDataReadRequest(
        object_ids=("000001.SZ",),
        start=datetime(2026, 7, 1, tzinfo=UTC),
        end=datetime(2026, 8, 1, tzinfo=UTC),
    )

    assert service.read("cn_a_daily_bars", request) is expected
    assert captured == {
        "item_code": "cn_a_daily_bars",
        "object_ids": ("000001.SZ",),
        "start": request.start,
        "end": request.end,
        "refresh": "if_missing_or_stale",
        "limit": 5_000,
        "filters": (),
    }


def test_standard_data_fields_publish_executable_type_constraints() -> None:
    catalog = StandardDataCatalog()
    calendar = catalog.get_item("cn_a_trade_calendar")
    exchange = next(field for field in calendar.fields if field.name == "exchange")
    calendar_date = next(field for field in calendar.fields if field.name == "calendar_date")
    ingested_at = next(field for field in calendar.fields if field.name == "ingested_at")
    is_open = next(field for field in calendar.fields if field.name == "is_open")

    assert [(option.value, option.label) for option in exchange.allowed_values] == [
        ("SSE", "上海证券交易所"),
        ("SZSE", "深圳证券交易所"),
        ("BSE", "北京证券交易所"),
    ]
    assert exchange.filter_operators == ("eq", "in")
    assert calendar_date.format == "YYYY-MM-DD"
    assert calendar_date.pattern == r"^\d{4}-\d{2}-\d{2}$"
    assert ingested_at.format == "RFC3339"
    assert "+08:00" in str(ingested_at.example)
    assert is_open.type == "boolean"
    assert is_open.filter_operators == ("eq", "in")

    for item in catalog.list_items():
        assert item.query_time_field is None or item.query_time_field in {
            field.name for field in item.fields
        }
        for field in item.fields:
            assert field.format
            assert field.example is not None
            assert field.filter_operators


def test_standard_data_filters_validate_enum_date_and_boolean() -> None:
    calendar = StandardDataCatalog().get_item("cn_a_trade_calendar")
    rows = (
        {"exchange": "SSE", "calendar_date": "2026-07-30", "is_open": True},
        {"exchange": "SZSE", "calendar_date": "2026-08-01", "is_open": False},
    )

    assert filter_standard_data_rows(
        calendar,
        rows,
        (
            StandardDataFilter("exchange", "in", ("SSE", "SZSE")),
            StandardDataFilter("calendar_date", "gte", ("2026-07-31",)),
            StandardDataFilter("is_open", "eq", (False,)),
        ),
    ) == (rows[1],)

    with pytest.raises(StandardDataRequestError, match="只能选择"):
        filter_standard_data_rows(
            calendar,
            rows,
            (StandardDataFilter("exchange", "eq", ("NYSE",)),),
        )
    with pytest.raises(StandardDataRequestError, match="YYYY-MM-DD"):
        filter_standard_data_rows(
            calendar,
            rows,
            (StandardDataFilter("calendar_date", "eq", ("2026/08/01",)),),
        )
    with pytest.raises(StandardDataRequestError, match="true 或 false"):
        filter_standard_data_rows(
            calendar,
            rows,
            (StandardDataFilter("is_open", "eq", ("true",)),),
        )


def test_python_strategy_interface_adapts_the_internal_service_without_http() -> None:
    captured: list[tuple[str, str, object]] = []
    read_result = StandardDataMaterializationResult(
        item_code="cn_a_daily_bars",
        materialization_status="reused",
        storage_scope="instrument",
        object_ids=("000001.SZ",),
        snapshot_id="00000000-0000-4000-8000-000000000001",
        snapshot_hash="sha256:" + "1" * 64,
        partition_ids=("00000000-0000-4000-8000-000000000002",),
        materialized_at=NOW,
        fresh_until=NOW + timedelta(hours=1),
        partition_row_count=1,
        range_row_count=1,
        matched_row_count=1,
        empty_reason=None,
        rows=({"ts_code": "000001.SZ"},),
        row_count=1,
        truncated=False,
    )
    live_result = LiveStandardDataResult(
        item_code="live_cn_a_quotes",
        source_id="source-akshare",
        connector_code="akshare",
        api_name="stock_zh_a_spot_em",
        fetched_at=NOW,
        rows=({"ts_code": "000001.SZ", "last": 10.2},),
        row_count=1,
        truncated=False,
    )

    class ApplicationService:
        def read(
            self, item_code: str, request: StandardDataReadRequest
        ) -> StandardDataMaterializationResult:
            captured.append(("read", item_code, request))
            return read_result

        def live(self, item_code: str, request: LiveStandardDataRequest) -> LiveStandardDataResult:
            captured.append(("live", item_code, request))
            return live_result

    strategy = StandardDataPythonStrategyInterface(
        cast(StandardDataApplicationService, ApplicationService())
    )
    start = datetime(2026, 7, 1, tzinfo=UTC)
    end = datetime(2026, 8, 1, tzinfo=UTC)

    assert (
        strategy.read(
            "cn_a_daily_bars",
            object_ids=("000001.SZ",),
            start=start,
            end=end,
        )
        == read_result.rows
    )
    assert strategy.live("live_cn_a_quotes", limit=20) == live_result.rows
    assert captured == [
        (
            "read",
            "cn_a_daily_bars",
            StandardDataReadRequest(object_ids=("000001.SZ",), start=start, end=end),
        ),
        (
            "live",
            "live_cn_a_quotes",
            LiveStandardDataRequest(limit=20),
        ),
    ]


def test_persisted_runtime_calls_fixed_package_api_and_builds_transient_bundle() -> None:
    class FakeTuShare:
        def daily_basic(self, **parameters: object) -> list[dict[str, object]]:
            assert parameters == {
                "ts_code": "000001.SZ",
                "start_date": "20260730",
                "end_date": "20260731",
            }
            return [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": "20260730",
                    "turnover_rate_f": 1.2,
                    "pe_ttm": 8.0,
                    "pb": 0.9,
                    "dv_ttm": 2.1,
                    "total_mv": 10,
                    "circ_mv": 8,
                }
            ]

    item = StandardDataCatalog().get_item("cn_a_daily_valuation")
    body, row_count = fetch_standard_package_payload_bundle(
        item,
        connector_code="tushare",
        client=FakeTuShare(),
        start=datetime(2026, 7, 30, tzinfo=UTC),
        end=datetime(2026, 7, 31, tzinfo=UTC),
        fetched_at=NOW,
        object_ids=("000001.SZ",),
    )

    assert row_count == 1
    assert b"tushare.daily_basic" in body
    assert b"000001.SZ" in body


def test_request_plans_match_tushare_required_parameters() -> None:
    catalog = StandardDataCatalog()
    start = datetime(2026, 7, 30, tzinfo=UTC)
    end = datetime(2026, 7, 30, tzinfo=UTC)

    stock_plans = standard_package_request_plans(
        catalog.get_item("cn_a_instruments"), connector_code="tushare", start=start, end=end
    )
    assert {plan[1]["list_status"] for plan in stock_plans} == {"L", "D", "P", "G"}

    fund_plans = standard_package_request_plans(
        catalog.get_item("cn_fund_master"), connector_code="tushare", start=start, end=end
    )
    assert {(plan[1]["market"], plan[1]["status"]) for plan in fund_plans} == {
        (market, status) for market in ("E", "O") for status in ("L", "D", "I")
    }

    dividend_plans = standard_package_request_plans(
        catalog.get_item("cn_a_corporate_actions"),
        connector_code="tushare",
        start=start,
        end=end,
        object_ids=("000001.SZ",),
    )
    assert [parameters for _, parameters in dividend_plans] == [{"ts_code": "000001.SZ"}]

    index_plans = standard_package_request_plans(
        catalog.get_item("cn_index_daily_bars"),
        connector_code="tushare",
        start=start,
        end=end,
        object_ids=("000300.SH", "000905.SH"),
    )
    assert [parameters["ts_code"] for _, parameters in index_plans] == [
        "000300.SH",
        "000905.SH",
    ]

    index_master_plans = standard_package_request_plans(
        catalog.get_item("cn_index_master"), connector_code="tushare", start=start, end=end
    )
    assert index_master_plans == (("index_basic", {}),)

    for item_code, api_name, object_id in (
        ("cn_a_suspensions", "suspend_d", "000001.SZ"),
        ("cn_a_price_limits", "stk_limit", "000001.SZ"),
        ("cn_a_money_flows", "moneyflow", "000001.SZ"),
        ("cn_a_margin_details", "margin_detail", "000001.SZ"),
        ("cn_a_share_float", "share_float", "000001.SZ"),
        ("cn_a_announcements", "anns_d", "000001.SZ"),
        ("cn_fund_nav", "fund_nav", "510300.SH"),
        ("cn_fund_adjustment_factors", "fund_adj", "510300.SH"),
    ):
        plans = standard_package_request_plans(
            catalog.get_item(item_code),
            connector_code="tushare",
            start=start,
            end=end,
            object_ids=(object_id,),
        )
        assert plans == (
            (
                api_name,
                {
                    "ts_code": object_id,
                    "start_date": "20260730",
                    "end_date": "20260730",
                },
            ),
        )

    for item_code, expected_apis in (
        ("cn_a_name_history", ("namechange",)),
        ("cn_a_earnings_forecasts", ("forecast",)),
        ("cn_a_earnings_express", ("express",)),
        ("cn_a_financial_facts", ("income", "balancesheet", "cashflow")),
    ):
        plans = standard_package_request_plans(
            catalog.get_item(item_code),
            connector_code="tushare",
            start=start,
            end=end,
            object_ids=("000001.SZ",),
        )
        assert plans == tuple((api_name, {"ts_code": "000001.SZ"}) for api_name in expected_apis)

    rate_plans = standard_package_request_plans(
        catalog.get_item("interest_rates"),
        connector_code="tushare",
        start=start,
        end=end,
        object_ids=(),
    )
    assert rate_plans == (
        ("shibor", {"start_date": "20260730", "end_date": "20260730"}),
        ("shibor_lpr", {"start_date": "20260730", "end_date": "20260730"}),
    )


def test_every_persisted_item_has_an_executable_package_plan() -> None:
    class RecordingClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict[str, object]]] = []

        def __getattr__(self, api_name: str):  # type: ignore[no-untyped-def]
            def call(**parameters: object) -> list[dict[str, object]]:
                self.calls.append((api_name, dict(parameters)))
                return []

            return call

    catalog = StandardDataCatalog()
    object_ids_by_item = {
        "cn_a_trade_calendar": ("SSE",),
        "cn_a_daily_bars": ("000001.SZ",),
        "cn_a_daily_valuation": ("000001.SZ",),
        "cn_a_name_history": ("000001.SZ",),
        "cn_a_suspensions": ("000001.SZ",),
        "cn_a_price_limits": ("000001.SZ",),
        "cn_a_money_flows": ("000001.SZ",),
        "cn_a_margin_details": ("000001.SZ",),
        "cn_a_share_float": ("000001.SZ",),
        "cn_a_earnings_forecasts": ("000001.SZ",),
        "cn_a_earnings_express": ("000001.SZ",),
        "cn_a_announcements": ("000001.SZ",),
        "cn_a_adjustment_factors": ("000001.SZ",),
        "cn_a_financial_indicators": ("000001.SZ",),
        "cn_a_financial_facts": ("000001.SZ",),
        "cn_a_corporate_actions": ("000001.SZ",),
        "cn_index_daily_bars": ("000300.SH",),
        "cn_index_constituents": ("000300.SH",),
        "cn_index_master": (),
        "cn_fund_daily_bars": ("510300.SH",),
        "cn_fund_nav": ("510300.SH",),
        "cn_fund_adjustment_factors": ("510300.SH",),
        "cn_macro_indicators": (),
        "interest_rates": (),
    }
    for item_code in persisted_standard_data_item_codes():
        item = catalog.get_item(item_code)
        connector_code = next(
            source.connector_code for source in item.sources if source.role == "primary"
        )
        client = RecordingClient()
        body, row_count = fetch_standard_package_payload_bundle(
            item,
            connector_code=connector_code,
            client=client,
            start=datetime(2026, 7, 30, tzinfo=UTC),
            end=datetime(2026, 7, 30, tzinfo=UTC),
            fetched_at=NOW,
            object_ids=object_ids_by_item.get(item.code, ()),
        )
        document = json.loads(body)
        assert client.calls, item_code
        assert document["item_code"] == item_code
        assert row_count == 0


def test_source_api_error_preserves_safe_original_diagnostics() -> None:
    class FailingClient:
        def daily(self, **_parameters: object) -> list[dict[str, object]]:
            raise RuntimeError("上游网关拒绝请求；access_token=should-not-leak；request_id=req-123")

    item = StandardDataCatalog().get_item("cn_a_daily_bars")

    with pytest.raises(StandardDataSourceUnavailableError) as captured:
        fetch_standard_package_payload_bundle(
            item,
            connector_code="tushare",
            client=FailingClient(),
            start=datetime(2026, 7, 1, tzinfo=UTC),
            end=datetime(2026, 8, 1, tzinfo=UTC),
            fetched_at=NOW,
            object_ids=("000001.SZ",),
        )

    assert captured.value.diagnostics == {
        "item_code": "cn_a_daily_bars",
        "stage": "request_source_api",
        "connector_code": "tushare",
        "api_name": "daily",
        "request_parameters": {
            "ts_code": "000001.SZ",
            "start_date": "20260701",
            "end_date": "20260801",
        },
        "original_error_type": "RuntimeError",
        "original_error_message": ("上游网关拒绝请求；access_token=<已隐藏>；request_id=req-123"),
    }


def test_every_standard_data_item_can_call_convert_and_update_cache_or_live(
    tmp_path: Path,
) -> None:
    """逐项走通目录定义、原生包调用、转换器以及最终缓存或实时结果。"""

    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'all-standard-items.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    sessions = create_data_platform_session_factory(engine, test_mode=True)
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(sessions),
    )
    ensure_supported_source_definitions(factory)
    with factory() as unit_of_work:
        connector_codes = (ConnectorCode("tushare"), ConnectorCode("akshare"))
        for index, connector_code in enumerate(connector_codes):
            definition = unit_of_work.source_connectors.get_active(connector_code)
            assert definition is not None
            unit_of_work.sources.add(
                Source(
                    id=f"00000000-0000-4000-8000-{index + 1:012d}",
                    connector_code=connector_code,
                    connector_revision=definition.revision,
                    source_key=SourceKey(f"{connector_code.value}_all_items_test"),
                    name=f"{connector_code.value} 全目录测试源",
                    environment=SourceEnvironment.TEST,
                    credential_ref=CredentialRef(f"vault://test/{connector_code.value}"),
                    config={},
                    enabled=True,
                    health_status=SourceHealthStatus.HEALTHY,
                    last_checked_at=NOW,
                    quota_policy={},
                    compliance_policy={},
                    created_by="system:test",
                    updated_by="system:test",
                    lock_version=1,
                )
            )
        unit_of_work.commit()

    class FixturePackageClient:
        def __init__(self, connector_code: ConnectorCode) -> None:
            self.connector_code = connector_code
            self.calls: list[tuple[str, dict[str, object]]] = []

        def __getattr__(self, api_name: str):  # type: ignore[no-untyped-def]
            if api_name not in SAMPLE_SOURCE_ROWS_BY_API:
                raise AttributeError(api_name)

            def call(**parameters: object) -> list[dict[str, object]]:
                self.calls.append((api_name, dict(parameters)))
                return SAMPLE_SOURCE_ROWS_BY_API[api_name]

            return call

    clients = {
        ConnectorCode("tushare"): FixturePackageClient(ConnectorCode("tushare")),
        ConnectorCode("akshare"): FixturePackageClient(ConnectorCode("akshare")),
    }
    packages = SourcePackageRegistry()
    for connector_code, native_client in clients.items():
        packages.register(
            SourcePackageRegistration(
                connector_code=connector_code,
                package_name=connector_code.value,
                package_version="test",
                documentation_url="https://example.com",
                client_factory=lambda _credentials, client=native_client: client,
            )
        )
    packages.seal()

    class Credentials:
        def resolve(self, _credential_ref: CredentialRef) -> ConnectorCredentials:
            return ConnectorCredentials({"access_token": "test-token"})

    partition_store = SqlAlchemyLayeredDataPartitionStore(
        sessions,
        LocalImmutableObjectBackend(
            tmp_path / "all-standard-items-objects",
            public_uri_prefix="https://data.test",
        ),
        max_object_bytes=64 * 1024 * 1024,
    )
    materialized = MaterializedStandardDataService(
        unit_of_work_factory=factory,
        store=partition_store,
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW,
    )
    live = LiveStandardDataService(
        unit_of_work_factory=factory,
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW,
    )
    object_ids_by_item = {
        "cn_a_trade_calendar": ("SSE",),
        "cn_a_daily_bars": ("000001.SZ",),
        "cn_a_daily_valuation": ("000001.SZ",),
        "cn_a_name_history": ("000001.SZ",),
        "cn_a_suspensions": ("000001.SZ",),
        "cn_a_price_limits": ("000001.SZ",),
        "cn_a_money_flows": ("000001.SZ",),
        "cn_a_margin_details": ("000001.SZ",),
        "cn_a_share_float": ("000001.SZ",),
        "cn_a_earnings_forecasts": ("000001.SZ",),
        "cn_a_earnings_express": ("000001.SZ",),
        "cn_a_announcements": ("000001.SZ",),
        "cn_a_adjustment_factors": ("000001.SZ",),
        "cn_a_financial_indicators": ("000001.SZ",),
        "cn_a_financial_facts": ("000001.SZ",),
        "cn_a_corporate_actions": ("000001.SZ",),
        "cn_index_daily_bars": ("000300.SH",),
        "cn_index_constituents": ("000300.SH",),
        "cn_fund_daily_bars": ("510300.SH",),
        "cn_fund_nav": ("510300.SH",),
        "cn_fund_adjustment_factors": ("510300.SH",),
        "cn_macro_indicators": (),
        "interest_rates": (),
    }
    catalog = StandardDataCatalog()

    for item in catalog.list_items():
        if item.update_policy.storage_mode == "persisted":
            result = materialized.read(
                item.code,
                object_ids=object_ids_by_item.get(item.code, ()),
                start=datetime(2026, 6, 1, tzinfo=CN_TIMEZONE),
                end=datetime(2026, 8, 1, tzinfo=CN_TIMEZONE),
                refresh="rematerialize",
                limit=20_000,
            )
            overview = materialized.list_partitions(item.code)
            assert result.materialization_status == "materialized", item.code
            assert overview.row_count > 0, item.code
            expected_partitions = 2 if item.storage_strategy.partition_granularity == "month" else 1
            assert overview.total == expected_partitions, item.code
            assert overview.row_count > 0, item.code
            if item.code in {"cn_macro_indicators", "interest_rates"}:
                assert overview.entries[0].scope_identity == "__global__"
        else:
            result = live.query(item.code, limit=100)
            assert result.rows, item.code
            assert result.row_count > 0, item.code

    akshare_calls_before_disable = len(clients[ConnectorCode("akshare")].calls)
    with factory() as unit_of_work:
        akshare_source = unit_of_work.sources.list_by_connector(ConnectorCode("akshare"))[0]
        assert unit_of_work.sources.update(
            replace(
                akshare_source,
                enabled=False,
                updated_by="system:test",
                lock_version=akshare_source.lock_version + 1,
            ),
            expected_lock_version=akshare_source.lock_version,
        )
        unit_of_work.commit()
    with pytest.raises(StandardDataSourceUnavailableError) as disabled_live:
        live.query("live_cn_a_quotes", limit=100)
    assert disabled_live.value.diagnostics["stage"] == "source_disabled"
    assert "不会切换到其他来源" in str(disabled_live.value)
    assert len(clients[ConnectorCode("akshare")].calls) == akshare_calls_before_disable

    called_apis = {
        api_name
        for native_client in clients.values()
        for api_name, _parameters in native_client.calls
    }
    expected_primary_apis = {
        binding.api_name
        for item in catalog.list_items()
        for binding in item.sources
        if binding.role == "primary"
    }
    assert expected_primary_apis <= called_apis


def test_every_persisted_item_uses_on_request_materialization() -> None:
    for item_code in persisted_standard_data_item_codes():
        policy = StandardDataCatalog().get_item(item_code).update_policy
        assert policy.trigger == "on_request_materialized"
        assert policy.expiration_policy is not None


def test_standard_object_codes_use_common_external_formats() -> None:
    assert standard_security_code("000001") == "000001.SZ"
    assert standard_security_code("sh600000") == "600000.SH"
    assert standard_security_code("510300") == "510300.SH"
    assert standard_security_code("430047") == "430047.BJ"
    assert standard_security_code("000001.OF") == "000001.OF"
    assert standard_index_code("sh000001") == "000001.SH"
    assert standard_index_code("399001") == "399001.SZ"
    assert standard_exchange_code("SH") == "SSE"
    assert standard_exchange_code("SZSE") == "SZSE"
    assert standard_exchange_code("BJ") == "BSE"


def test_cache_expiration_supports_duration_and_calendar_cutoffs() -> None:
    assert calculate_standard_data_fresh_until(
        StandardDataExpirationPolicy(mode="duration", duration_seconds=10_800),
        fetched_at=NOW,
    ) == NOW + timedelta(hours=3)
    assert calculate_standard_data_fresh_until(
        StandardDataExpirationPolicy(
            mode="daily_cutoff",
            cutoff_time="18:30",
            timezone="Asia/Shanghai",
            weekdays=(1, 2, 3, 4, 5),
        ),
        fetched_at=NOW,
    ) == datetime(2026, 7, 31, 10, 30, tzinfo=UTC)
    assert calculate_standard_data_fresh_until(
        StandardDataExpirationPolicy(
            mode="daily_cutoff",
            cutoff_time="18:30",
            timezone="Asia/Shanghai",
            weekdays=(1, 2, 3, 4, 5),
        ),
        fetched_at=datetime(2026, 7, 31, 11, tzinfo=UTC),
    ) == datetime(2026, 8, 3, 10, 30, tzinfo=UTC)
    assert calculate_standard_data_fresh_until(
        StandardDataExpirationPolicy(
            mode="weekly_cutoff",
            cutoff_time="07:30",
            timezone="Asia/Shanghai",
            weekdays=(1,),
        ),
        fetched_at=NOW,
    ) == datetime(2026, 8, 2, 23, 30, tzinfo=UTC)
    assert calculate_standard_data_fresh_until(
        StandardDataExpirationPolicy(
            mode="monthly_cutoff",
            cutoff_time="08:00",
            timezone="Asia/Shanghai",
            day_of_month=1,
        ),
        fetched_at=NOW,
    ) == datetime(2026, 8, 1, tzinfo=UTC)


def test_standard_data_read_reuses_parquet_and_can_rematerialize(tmp_path: Path) -> None:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'standard-materialized.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    sessions = create_data_platform_session_factory(engine, test_mode=True)
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(sessions),
    )
    ensure_supported_source_definitions(factory)
    with factory() as unit_of_work:
        definition = next(
            value
            for value in unit_of_work.stream_definitions.list_active()
            if value.connector_code == ConnectorCode("tushare")
        )
        unit_of_work.sources.add(
            Source(
                id="4bdf962d-1512-4478-a37d-d7c2f3c16c50",
                connector_code=ConnectorCode("tushare"),
                connector_revision=definition.connector_revision,
                source_key=SourceKey("tushare_materialized_test"),
                name="TuShare 正式物化测试源",
                environment=SourceEnvironment.TEST,
                credential_ref=CredentialRef("vault://test/tushare"),
                config={},
                enabled=True,
                health_status=SourceHealthStatus.HEALTHY,
                last_checked_at=NOW,
                quota_policy={},
                compliance_policy={},
                created_by="system:test",
                updated_by="system:test",
                lock_version=1,
            )
        )
        unit_of_work.commit()

    class RecordingTuShare:
        calls: list[dict[str, object]] = []

        def daily(self, **parameters: object) -> list[dict[str, object]]:
            self.calls.append(dict(parameters))
            return [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": "20260730",
                    "open": 10,
                    "high": 11,
                    "low": 9,
                    "close": 10.5,
                    "vol": 12,
                    "amount": 34,
                }
            ]

    native_client = RecordingTuShare()
    packages = SourcePackageRegistry()
    packages.register(
        SourcePackageRegistration(
            connector_code=ConnectorCode("tushare"),
            package_name="tushare",
            package_version="1.4.29",
            documentation_url="https://tushare.pro/document/2?doc_id=27",
            client_factory=lambda _credentials: native_client,
        )
    )
    packages.seal()

    class Credentials:
        def resolve(self, _credential_ref: CredentialRef) -> ConnectorCredentials:
            return ConnectorCredentials({"token": "test-token"})

    store = SqlAlchemyLayeredDataPartitionStore(
        sessions,
        LocalImmutableObjectBackend(
            tmp_path / "standard-materialized-objects",
            public_uri_prefix="https://data.test",
        ),
        max_object_bytes=64 * 1024 * 1024,
    )
    service = MaterializedStandardDataService(
        unit_of_work_factory=factory,
        store=store,
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW,
    )
    request = {
        "object_ids": ("000001",),
        "start": datetime(2026, 7, 1, tzinfo=CN_TIMEZONE),
        "end": datetime(2026, 8, 1, tzinfo=CN_TIMEZONE),
        "limit": 100,
    }

    first = service.read("cn_a_daily_bars", refresh="if_missing_or_stale", **request)
    second = service.read(
        "cn_a_daily_bars",
        refresh="if_missing_or_stale",
        **{
            **request,
            "start": datetime(2026, 7, 15, tzinfo=CN_TIMEZONE),
            "end": datetime(2026, 7, 31, tzinfo=CN_TIMEZONE),
        },
    )
    forced = service.read("cn_a_daily_bars", refresh="rematerialize", **request)
    expired_service = MaterializedStandardDataService(
        unit_of_work_factory=factory,
        store=store,
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW + timedelta(days=2),
    )
    expired = expired_service.read("cn_a_daily_bars", refresh="if_missing_or_stale", **request)

    assert first.materialization_status == "materialized"
    assert second.materialization_status == "reused"
    assert forced.materialization_status == "materialized"
    assert expired.materialization_status == "materialized"
    assert first.object_ids == ("000001.SZ",)
    assert native_client.calls[0]["ts_code"] == "000001.SZ"
    assert first.fresh_until == datetime(2026, 7, 31, 10, 30, tzinfo=UTC)
    overview = service.list_partitions("cn_a_daily_bars")
    assert overview.total == 1
    assert overview.row_count == 1
    assert overview.entries[0].scope_identity == "000001.SZ"
    assert overview.entries[0].object_uri is not None
    assert overview.entries[0].object_uri.endswith(".parquet")
    assert len(native_client.calls) == 3

    first_fragment = service.read(
        "cn_a_daily_bars",
        object_ids=("000001",),
        start=datetime(2026, 4, 10, tzinfo=CN_TIMEZONE),
        end=datetime(2026, 4, 21, tzinfo=CN_TIMEZONE),
        refresh="if_missing_or_stale",
        limit=100,
    )
    second_fragment = service.read(
        "cn_a_daily_bars",
        object_ids=("000001",),
        start=datetime(2026, 5, 20, tzinfo=CN_TIMEZONE),
        end=datetime(2026, 5, 31, tzinfo=CN_TIMEZONE),
        refresh="if_missing_or_stale",
        limit=100,
    )
    partial = service.read(
        "cn_a_daily_bars",
        object_ids=("000001",),
        start=datetime(2026, 4, 1, tzinfo=CN_TIMEZONE),
        end=datetime(2026, 7, 10, tzinfo=CN_TIMEZONE),
        refresh="if_missing_or_stale",
        limit=100,
    )

    assert first_fragment.materialization_status == "materialized"
    assert second_fragment.materialization_status == "materialized"
    assert partial.materialization_status == "partial_materialized"
    assert native_client.calls[-1:] == [
        {
            "ts_code": "000001.SZ",
            "start_date": "20260601",
            "end_date": "20260701",
        },
    ]

    calls_before_disable = len(native_client.calls)
    with factory() as unit_of_work:
        source = unit_of_work.sources.get("4bdf962d-1512-4478-a37d-d7c2f3c16c50")
        assert source is not None
        assert unit_of_work.sources.update(
            replace(
                source,
                enabled=False,
                updated_by="system:test",
                lock_version=source.lock_version + 1,
            ),
            expected_lock_version=source.lock_version,
        )
        unit_of_work.commit()

    disabled_service = MaterializedStandardDataService(
        unit_of_work_factory=factory,
        store=store,
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW + timedelta(days=4),
    )
    cached = disabled_service.read("cn_a_daily_bars", refresh="if_missing_or_stale", **request)
    stored_only = disabled_service.read("cn_a_daily_bars", refresh="stored_only", **request)
    assert cached.materialization_status == "reused"
    assert stored_only.materialization_status == "reused"
    assert len(native_client.calls) == calls_before_disable

    with pytest.raises(StandardDataSourceUnavailableError) as forced_disabled:
        disabled_service.read("cn_a_daily_bars", refresh="rematerialize", **request)
    assert forced_disabled.value.diagnostics == {
        "item_code": "cn_a_daily_bars",
        "stage": "source_disabled",
        "connector_code": "tushare",
    }
    assert "已存储的标准数据仍可读取" in str(forced_disabled.value)
    assert len(native_client.calls) == calls_before_disable

    with pytest.raises(StandardDataSourceUnavailableError) as missing_disabled:
        disabled_service.read(
            "cn_a_daily_bars",
            object_ids=("000001",),
            start=datetime(2026, 8, 1, tzinfo=CN_TIMEZONE),
            end=datetime(2026, 9, 1, tzinfo=CN_TIMEZONE),
            refresh="if_missing_or_stale",
            limit=100,
        )
    assert missing_disabled.value.diagnostics["stage"] == "source_disabled"
    assert len(native_client.calls) == calls_before_disable


def test_name_history_uses_entity_snapshot_and_interval_overlap(tmp_path: Path) -> None:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'name-history.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    sessions = create_data_platform_session_factory(engine, test_mode=True)
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(sessions),
    )
    ensure_supported_source_definitions(factory)
    with factory() as unit_of_work:
        definition = next(
            value
            for value in unit_of_work.stream_definitions.list_active()
            if value.connector_code == ConnectorCode("tushare")
        )
        unit_of_work.sources.add(
            Source(
                id="8d840149-0fb0-453e-bf60-d1c9b5938863",
                connector_code=ConnectorCode("tushare"),
                connector_revision=definition.connector_revision,
                source_key=SourceKey("tushare_name_history_test"),
                name="TuShare 名称历史测试源",
                environment=SourceEnvironment.TEST,
                credential_ref=CredentialRef("vault://test/tushare"),
                config={},
                enabled=True,
                health_status=SourceHealthStatus.HEALTHY,
                last_checked_at=NOW,
                quota_policy={},
                compliance_policy={},
                created_by="system:test",
                updated_by="system:test",
                lock_version=1,
            )
        )
        unit_of_work.commit()

    class RecordingTuShare:
        calls: list[dict[str, object]] = []

        def namechange(self, **parameters: object) -> list[dict[str, object]]:
            self.calls.append(dict(parameters))
            return [
                {
                    "ts_code": "000001.SZ",
                    "name": "深发展A",
                    "start_date": "19910403",
                    "end_date": "20061008",
                },
                {
                    "ts_code": "000001.SZ",
                    "name": "S深发展A",
                    "start_date": "20061009",
                    "end_date": "20070619",
                },
                {
                    "ts_code": "000001.SZ",
                    "name": "深发展A",
                    "start_date": "20070620",
                    "end_date": "20120801",
                },
                {
                    "ts_code": "000001.SZ",
                    "name": "平安银行",
                    "start_date": "20120802",
                    "end_date": None,
                },
            ]

    native_client = RecordingTuShare()
    packages = SourcePackageRegistry()
    packages.register(
        SourcePackageRegistration(
            connector_code=ConnectorCode("tushare"),
            package_name="tushare",
            package_version="1.4.29",
            documentation_url="https://tushare.pro/document/2?doc_id=100",
            client_factory=lambda _credentials: native_client,
        )
    )
    packages.seal()

    class Credentials:
        def resolve(self, _credential_ref: CredentialRef) -> ConnectorCredentials:
            return ConnectorCredentials({"token": "test-token"})

    store = SqlAlchemyLayeredDataPartitionStore(
        sessions,
        LocalImmutableObjectBackend(
            tmp_path / "name-history-objects",
            public_uri_prefix="https://data.test",
        ),
        max_object_bytes=64 * 1024 * 1024,
    )
    service = MaterializedStandardDataService(
        unit_of_work_factory=factory,
        store=store,
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW,
    )
    request = {
        "object_ids": ("000001.SZ",),
        "start": datetime(2025, 12, 31, 16, tzinfo=UTC),
        "end": datetime(2026, 1, 31, 16, tzinfo=UTC),
        "refresh": "if_missing_or_stale",
        "limit": 100,
    }

    current = service.read("cn_a_name_history", **request)
    filtered = service.read(
        "cn_a_name_history",
        **request,
        filters=(StandardDataFilter("name", "eq", ("不存在",)),),
    )
    before_listing = service.read(
        "cn_a_name_history",
        object_ids=("000001.SZ",),
        start=datetime(1990, 1, 1, tzinfo=UTC),
        end=datetime(1991, 1, 1, tzinfo=UTC),
        refresh="if_missing_or_stale",
        limit=100,
    )

    assert native_client.calls == [{"ts_code": "000001.SZ"}]
    assert current.materialization_status == "materialized"
    assert current.partition_row_count == 4
    assert current.range_row_count == 1
    assert current.matched_row_count == 1
    assert current.empty_reason is None
    assert current.row_count == 1
    assert current.rows[0]["name"] == "平安银行"
    assert str(current.rows[0]["valid_from"]) == "2012-08-02"
    assert filtered.empty_reason == "filters_excluded_all"
    assert filtered.range_row_count == 1
    assert filtered.matched_row_count == 0
    assert before_listing.empty_reason == "no_rows_in_range"
    assert before_listing.partition_row_count == 4
    assert before_listing.range_row_count == 0
    overview = service.list_partitions("cn_a_name_history")
    assert overview.total == 1
    assert overview.entries[0].partition_key == "snapshot=all"
    assert overview.entries[0].row_count == 4


def test_standard_data_primary_key_merge() -> None:
    item = StandardDataCatalog().get_item("cn_a_daily_bars")
    merged = merge_standard_data_rows(
        item,
        (
            (
                datetime(2026, 1, 2, tzinfo=UTC),
                ({"ts_code": "000001.SZ", "trade_date": "2026-01-02", "close": 10},),
            ),
            (
                datetime(2026, 1, 3, tzinfo=UTC),
                ({"ts_code": "000001.SZ", "trade_date": "2026-01-02", "close": 11},),
            ),
        ),
    )
    assert merged == ({"ts_code": "000001.SZ", "trade_date": "2026-01-02", "close": 11},)


def test_every_persisted_converter_outputs_complete_unique_standard_rows() -> None:
    payloads = {
        "cn_a_instruments": {
            "tushare.stock_basic": [
                {
                    "ts_code": "000001.SZ",
                    "symbol": "000001",
                    "name": "平安银行",
                    "exchange": "SZSE",
                    "market": "主板",
                    "list_status": "L",
                    "list_date": "19910403",
                }
            ]
        },
        "cn_a_trade_calendar": {
            "tushare.trade_cal": [
                {
                    "exchange": "SSE",
                    "cal_date": "20260730",
                    "is_open": 1,
                    "pretrade_date": "20260729",
                }
            ]
        },
        "cn_a_daily_bars": {
            "tushare.daily": [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": "20260730",
                    "open": 10,
                    "high": 11,
                    "low": 9,
                    "close": 10.5,
                    "vol": 12,
                    "amount": 34,
                }
            ]
        },
        "cn_a_daily_valuation": {
            "tushare.daily_basic": [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": "20260730",
                    "turnover_rate_f": 1.2,
                    "pe_ttm": 8,
                    "pb": 0.9,
                    "dv_ttm": 2.1,
                    "total_mv": 10,
                    "circ_mv": 8,
                }
            ]
        },
        "cn_a_adjustment_factors": {
            "tushare.adj_factor": [
                {"ts_code": "000001.SZ", "trade_date": "20260730", "adj_factor": 1.23}
            ]
        },
        "cn_a_financial_indicators": {
            "tushare.fina_indicator": [
                {
                    "ts_code": "000001.SZ",
                    "end_date": "20260630",
                    "ann_date": "20260720",
                    "roe_waa": 9,
                    "roa2_yearly": 1,
                    "grossprofit_margin": 30,
                    "netprofit_margin": 10,
                    "debt_to_assets": 80,
                    "or_yoy": 5,
                    "netprofit_yoy": 6,
                }
            ]
        },
        "cn_a_financial_facts": {
            "tushare.income": [
                {
                    "ts_code": "000001.SZ",
                    "end_date": "20260630",
                    "ann_date": "20260720",
                    "revenue": 100,
                }
            ],
            "tushare.balancesheet": [],
            "tushare.cashflow": [],
        },
        "cn_a_corporate_actions": {
            "tushare.dividend": [
                {
                    "ts_code": "000001.SZ",
                    "ann_date": "20260720",
                    "end_date": "20260630",
                    "div_proc": "实施",
                    "record_date": "20260728",
                    "ex_date": "20260729",
                    "pay_date": "20260729",
                    "cash_div_tax": 0.1,
                }
            ]
        },
        "cn_index_daily_bars": {
            "tushare.index_daily": [
                {
                    "ts_code": "000300.SH",
                    "trade_date": "20260730",
                    "open": 4000,
                    "high": 4050,
                    "low": 3990,
                    "close": 4020,
                    "vol": 12,
                    "amount": 34,
                }
            ]
        },
        "cn_index_constituents": {
            "tushare.index_weight": [
                {
                    "index_code": "000300.SH",
                    "trade_date": "20260730",
                    "con_code": "000001.SZ",
                    "weight": 1.2,
                }
            ]
        },
        "cn_a_industry_memberships": {
            "tushare.index_classify": [
                {"index_code": "850111.SI", "industry_name": "银行", "level": "L3", "src": "SW2021"}
            ],
            "tushare.index_member_all": [
                {
                    "l3_code": "850111.SI",
                    "l3_name": "银行",
                    "ts_code": "000001.SZ",
                    "in_date": "20210101",
                }
            ],
        },
        "cn_fund_master": {
            "tushare.fund_basic": [
                {
                    "ts_code": "510300.SH",
                    "name": "沪深300ETF",
                    "market": "E",
                    "fund_type": "股票型",
                    "status": "L",
                }
            ]
        },
        "cn_fund_daily_bars": {
            "tushare.fund_daily": [
                {
                    "ts_code": "510300.SH",
                    "trade_date": "20260730",
                    "open": 4,
                    "high": 4.2,
                    "low": 3.9,
                    "close": 4.1,
                    "vol": 12,
                    "amount": 34,
                }
            ]
        },
    }
    payloads.update(
        {
            "cn_a_name_history": {"tushare.namechange": SAMPLE_SOURCE_ROWS_BY_API["namechange"]},
            "cn_a_suspensions": {"tushare.suspend_d": SAMPLE_SOURCE_ROWS_BY_API["suspend_d"]},
            "cn_a_price_limits": {"tushare.stk_limit": SAMPLE_SOURCE_ROWS_BY_API["stk_limit"]},
            "cn_a_money_flows": {"tushare.moneyflow": SAMPLE_SOURCE_ROWS_BY_API["moneyflow"]},
            "cn_a_margin_details": {
                "tushare.margin_detail": SAMPLE_SOURCE_ROWS_BY_API["margin_detail"]
            },
            "cn_a_share_float": {"tushare.share_float": SAMPLE_SOURCE_ROWS_BY_API["share_float"]},
            "cn_a_earnings_forecasts": {"tushare.forecast": SAMPLE_SOURCE_ROWS_BY_API["forecast"]},
            "cn_a_earnings_express": {"tushare.express": SAMPLE_SOURCE_ROWS_BY_API["express"]},
            "cn_a_announcements": {"tushare.anns_d": SAMPLE_SOURCE_ROWS_BY_API["anns_d"]},
            "cn_index_master": {"tushare.index_basic": SAMPLE_SOURCE_ROWS_BY_API["index_basic"]},
            "cn_fund_nav": {"tushare.fund_nav": SAMPLE_SOURCE_ROWS_BY_API["fund_nav"]},
            "cn_fund_adjustment_factors": {
                "tushare.fund_adj": SAMPLE_SOURCE_ROWS_BY_API["fund_adj"]
            },
            "cn_macro_indicators": {"tushare.cn_gdp": SAMPLE_SOURCE_ROWS_BY_API["cn_gdp"]},
            "interest_rates": {"tushare.shibor": SAMPLE_SOURCE_ROWS_BY_API["shibor"]},
        }
    )
    catalog = StandardDataCatalog()
    for item_code in persisted_standard_data_item_codes():
        item = catalog.get_item(item_code)
        rows = convert_standard_data(
            item_code,
            payloads[item_code],
            fetched_at=NOW,
            security_code_by_alias=SECURITY_CODES,
        )
        assert rows, item_code
        assert len({tuple(row[field] for field in item.primary_key) for row in rows}) == len(rows)
        for row in rows:
            assert {field.name for field in item.fields} == set(row)
            assert all(row[field.name] is not None for field in item.fields if not field.nullable)


def test_daily_bar_converter_uses_only_tushare_and_normalizes_units() -> None:
    rows = convert_standard_data(
        "cn_a_daily_bars",
        {
            "tushare.daily": [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": "20260730",
                    "open": 10,
                    "high": 11,
                    "low": 9,
                    "close": 10.5,
                    "vol": 12,
                    "amount": 34,
                }
            ],
            "akshare.stock_zh_a_hist": [
                {
                    "代码": "000001",
                    "日期": "2026-07-30",
                    "开盘": 99,
                    "最高": 99,
                    "最低": 99,
                    "收盘": 99,
                    "成交量": 99,
                    "成交额": 99,
                }
            ],
        },
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )

    assert len(rows) == 1
    assert rows[0]["close"] == 10.5
    assert rows[0]["volume"] == 1_200
    assert rows[0]["amount"] == 34_000
    assert (
        convert_standard_data(
            "cn_a_daily_bars",
            {"akshare.stock_zh_a_hist": [{"代码": "000001", "日期": "2026-07-30", "收盘": 99}]},
            fetched_at=NOW,
            security_code_by_alias=SECURITY_CODES,
        )
        == ()
    )


def test_quant_source_converters_normalize_units_and_derived_raw_fields() -> None:
    valuation = convert_standard_data(
        "cn_a_daily_valuation",
        {"tushare.daily_basic": SAMPLE_SOURCE_ROWS_BY_API["daily_basic"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]
    money_flow = convert_standard_data(
        "cn_a_money_flows",
        {"tushare.moneyflow": SAMPLE_SOURCE_ROWS_BY_API["moneyflow"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]
    share_float = convert_standard_data(
        "cn_a_share_float",
        {"tushare.share_float": SAMPLE_SOURCE_ROWS_BY_API["share_float"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]
    margin_detail = convert_standard_data(
        "cn_a_margin_details",
        {"tushare.margin_detail": SAMPLE_SOURCE_ROWS_BY_API["margin_detail"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]
    forecast = convert_standard_data(
        "cn_a_earnings_forecasts",
        {"tushare.forecast": SAMPLE_SOURCE_ROWS_BY_API["forecast"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]
    express = convert_standard_data(
        "cn_a_earnings_express",
        {"tushare.express": SAMPLE_SOURCE_ROWS_BY_API["express"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]

    assert valuation["total_share"] == 1_000_000
    assert valuation["total_mv"] == 100_000
    assert valuation["turnover_rate"] == 1.4
    assert valuation["turnover_rate_free"] == 1.2
    assert money_flow["small_net_amount"] == 7
    assert money_flow["medium_net_amount"] == 6
    assert money_flow["large_net_amount"] == 3
    assert money_flow["extra_large_net_amount"] == 1
    assert money_flow["net_volume"] == 321
    assert money_flow["net_amount"] == 42
    assert share_float["float_share"] == 25_076_106
    assert margin_detail["security_name"] == "平安银行"
    assert forecast["first_announcement_date"].isoformat() == "2026-07-18"
    assert express["prior_net_profit_corrected"] == 8
    assert express["net_profit_yoy"] == 9
    assert express["is_audited"] is True


def test_financial_statement_converter_outputs_standard_long_table() -> None:
    rows = convert_standard_data(
        "cn_a_financial_facts",
        {
            "tushare.income": [
                {
                    "ts_code": "000001.SZ",
                    "end_date": "20260630",
                    "ann_date": "20260720",
                    "revenue": 100,
                    "n_income_attr_p": 12,
                }
            ],
            "tushare.balancesheet": [],
            "tushare.cashflow": [],
        },
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )

    assert {(row["line_item"], row["value"]) for row in rows} == {
        ("operating_revenue", 100.0),
        ("net_income_parent", 12.0),
    }
    assert all(row["known_at"] == datetime(2026, 7, 20, tzinfo=UTC) for row in rows)


def test_financial_converter_uses_actual_announcement_date_for_pit() -> None:
    rows = convert_standard_data(
        "cn_a_financial_facts",
        {
            "tushare.income": [
                {
                    "ts_code": "000001.SZ",
                    "end_date": "20260630",
                    "ann_date": "20260720",
                    "f_ann_date": "20260723",
                    "report_type": "1",
                    "update_flag": "1",
                    "revenue": 100,
                }
            ],
            "tushare.balancesheet": [],
            "tushare.cashflow": [],
        },
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )

    assert rows[0]["known_at"] == datetime(2026, 7, 23, tzinfo=UTC)
    assert rows[0]["published_at"] == datetime(2026, 7, 23, tzinfo=UTC)
    assert rows[0]["report_type"] == "1"
    assert rows[0]["update_flag"] == "1"


def test_announcement_converter_uses_source_publish_time_as_known_at() -> None:
    row = convert_standard_data(
        "cn_a_announcements",
        {"tushare.anns_d": SAMPLE_SOURCE_ROWS_BY_API["anns_d"]},
        fetched_at=NOW,
        security_code_by_alias=SECURITY_CODES,
    )[0]

    assert row["published_at"] == datetime(2026, 7, 20, 10, 30, tzinfo=UTC)
    assert row["known_at"] == row["published_at"]
    assert row["source_url"] == "https://example.com/announcement.pdf"


def test_live_converter_uses_fixed_akshare_api_shape() -> None:
    rows = convert_standard_data(
        "live_cn_etf_quotes",
        {
            "akshare.fund_etf_spot_em": [
                {
                    "代码": "510300",
                    "名称": "沪深300ETF",
                    "最新价": 4.123,
                    "涨跌幅": 0.8,
                    "成交量": 100,
                    "成交额": 412.3,
                }
            ]
        },
        fetched_at=NOW,
    )

    assert rows == (
        {
            "ts_code": "510300.SH",
            "name": "沪深300ETF",
            "price": 4.123,
            "change_pct": 0.8,
            "volume": 100.0,
            "amount": 412.3,
            "fetched_at": NOW,
        },
    )


def test_macro_converter_uses_only_tushare_and_normalizes_periods() -> None:
    rows = convert_standard_data(
        "cn_macro_indicators",
        {
            "tushare.cn_gdp": [{"quarter": "2026Q2", "gdp": 100}],
            "tushare.cn_cpi": [{"month": "202606", "nt_yoy": 0.5}],
            "tushare.cn_pmi": [],
        },
        fetched_at=NOW,
    )

    assert {(row["indicator_code"], row["period"]) for row in rows} == {
        ("gdp", datetime(2026, 6, 30).date()),
        ("cpi_yoy", datetime(2026, 6, 30).date()),
    }


def test_standard_data_catalog_has_no_fallback_or_cross_check_bindings() -> None:
    catalog = StandardDataCatalog()

    for item in catalog.list_items():
        connectors = {binding.connector_code for binding in item.sources}
        assert {binding.role for binding in item.sources} <= {"primary", "component"}
        if len(connectors) == 1:
            assert {binding.role for binding in item.sources} == {"primary"}
        else:
            assert connectors == {"tushare", "akshare"}
            assert {binding.role for binding in item.sources} == {"component"}

    assert {binding.connector_code for binding in catalog.get_item("cn_a_daily_bars").sources} == {
        "tushare"
    }
    assert {
        binding.connector_code for binding in catalog.get_item("cn_macro_indicators").sources
    } == {"tushare"}
    assert tuple(binding.api_name for binding in catalog.get_item("live_cn_a_quotes").sources) == (
        "stock_zh_a_spot_em",
    )


def test_every_persisted_standard_item_has_an_explicit_storage_strategy() -> None:
    persisted = {
        item.code: item
        for item in StandardDataCatalog().list_items()
        if item.update_policy.storage_mode == "persisted"
    }

    assert len(persisted) == 27
    assert set(STANDARD_DATA_STORAGE_STRATEGIES_BY_CODE) == set(persisted)
    for code, item in persisted.items():
        strategy = item.storage_strategy
        assert strategy is not None, code
        assert strategy.primary_key_fields == item.primary_key, code
        assert set(strategy.lookup_index_fields) >= set(item.primary_key), code
        assert 1 <= len(strategy.logical_partition_fields) <= 3, code
        assert len(strategy.physical_partition_fields) <= 3, code
        if strategy.coverage_mode == "partition":
            assert strategy.time_field == item.query_time_field, code
            assert strategy.time_field in item.primary_key, code
            assert bool(strategy.entity_key_fields) == item.update_policy.requires_object_ids, code
            assert strategy.logical_partition_fields == (
                *strategy.entity_key_fields,
                strategy.partition_granularity,
            ), code
            assert strategy.physical_partition_fields == (strategy.partition_granularity,), code
        else:
            assert strategy.logical_partition_fields == ("snapshot",), code
            assert strategy.physical_partition_fields == (), code

    assert persisted["interest_rates"].storage_strategy is not None
    assert persisted["interest_rates"].storage_strategy.logical_partition_fields == ("year",)
    assert persisted["cn_macro_indicators"].storage_strategy is not None
    assert persisted["cn_macro_indicators"].storage_strategy.logical_partition_fields == (
        "snapshot",
    )
    assert persisted["cn_a_industry_memberships"].storage_strategy is not None
    assert persisted["cn_a_industry_memberships"].storage_strategy.logical_partition_fields == (
        "snapshot",
    )


def test_fastapi_exposes_searchable_standard_data_catalog() -> None:
    def fail_if_materialized_storage_is_initialized() -> None:
        raise AssertionError("查询标准数据目录不应初始化物化对象存储。")

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        subject="user:standard-data-viewer",
        roles=frozenset({"viewer"}),
    )
    app.dependency_overrides[get_materialized_standard_data_service] = (
        fail_if_materialized_storage_is_initialized
    )
    client = TestClient(app)

    response = client.get("/api/v1/data/standard-items", params={"search": "市盈率"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["code"] == "cn_a_daily_valuation"
    assert payload["items"][0]["sources"][0]["api_name"] == "daily_basic"
    assert payload["items"][0]["storage_strategy"] == {
        "coverage_mode": "partition",
        "duplicate_detection": (
            "写入不可变分区前以 ts_code + trade_date 校验唯一性并幂等合并；不逐行覆盖旧分区。"
        ),
        "entity_key_fields": ["ts_code"],
        "l1_request_scope": "entity_range",
        "load_mode": "append_partition",
        "logical_partition_fields": ["ts_code", "month"],
        "logical_partition_rule": (
            "ts_code + month 组成逻辑请求键；对象维度与完整自然时间桶共同决定是否需要向下层请求。"
        ),
        "lookup_index_fields": ["ts_code", "trade_date"],
        "missing_range_rule": (
            "先把请求对齐为完整日/月/年自然分区，再按对象 + partition_key 精确检查；"
            "缺失或过期分区整块请求一次 L1，允许首尾有界过取，分区内按业务主键幂等合并。"
        ),
        "partition_granularity": "month",
        "partition_timezone": "Asia/Shanghai",
        "physical_partition_fields": ["month"],
        "physical_partition_rule": (
            "Parquet 仅按 month 切分，并在分区内按业务键排序；"
            "不按单证券、单指数或单基金生成物理文件。"
        ),
        "primary_key_fields": ["ts_code", "trade_date"],
        "shape": "append_timeseries",
        "time_field": "trade_date",
        "write_mode": "upsert_by_primary_key",
    }


def test_standard_data_catalog_uses_object_scope_topic_hierarchy() -> None:
    items = StandardDataCatalog().list_items()
    by_code = {item.code: item for item in items}
    allowed_paths = set(STANDARD_DATA_CATEGORY_PATHS.values())

    assert all(len(item.category_path) == 3 for item in items)
    assert all(item.category_path in allowed_paths for item in items)
    assert {item.category_path[0] for item in items} == {
        "股票",
        "指数",
        "基金",
        "宏观经济",
        "利率",
    }
    assert by_code["cn_a_instruments"].category_path == ("股票", "A 股", "基础数据")
    assert by_code["cn_a_trade_calendar"].category_path == ("股票", "A 股", "基础数据")
    assert by_code["cn_a_daily_bars"].category_path == ("股票", "A 股", "行情数据")
    assert by_code["live_cn_a_quotes"].category_path == ("股票", "A 股", "行情数据")
    assert by_code["cn_a_industry_memberships"].category_path == (
        "股票",
        "A 股",
        "行业分类",
    )
    assert by_code["cn_index_constituents"].category_path == (
        "指数",
        "中国指数",
        "成分与权重",
    )


def test_source_api_reference_index_contains_materialized_and_live_standard_data() -> None:
    daily_references = STANDARD_DATA_SOURCE_REFERENCES_BY_API[("tushare", "daily")]

    assert tuple(reference.item_code for reference in daily_references) == ("cn_a_daily_bars",)
    assert tuple(
        reference.item_code
        for reference in STANDARD_DATA_SOURCE_REFERENCES_BY_API[("akshare", "stock_zh_a_spot_em")]
    ) == ("live_cn_a_quotes",)
    assert tuple(
        reference.item_code
        for reference in STANDARD_DATA_SOURCE_REFERENCES_BY_API[("akshare", "fund_etf_spot_em")]
    ) == ("live_cn_etf_quotes",)
    assert tuple(
        reference.item_code
        for reference in STANDARD_DATA_SOURCE_REFERENCES_BY_API[
            ("akshare", "stock_zh_index_spot_em")
        ]
    ) == ("live_cn_index_quotes",)
    assert STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API[("tushare", "daily")] == (
        "l1_tushare_daily",
    )
    assert ("akshare", "stock_zh_a_spot_em") not in STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API
    assert ("tushare", "daily") in SOURCE_REPLICA_API_CONTRACTS


def _legacy_fastapi_reads_standard_data_by_object_through_materialization() -> None:
    captured: dict[str, object] = {}

    class MaterializedService:
        def read(self, item_code: str, **parameters: object) -> dict[str, object]:
            captured.update({"item_code": item_code, **parameters})
            return {
                "item_code": item_code,
                "materialization_status": "reused",
                "storage_scope": "instrument",
                "object_ids": parameters["object_ids"],
                "snapshot_id": "00000000-0000-4000-8000-000000000001",
                "snapshot_hash": "sha256:" + "1" * 64,
                "partition_ids": ("00000000-0000-4000-8000-000000000002",),
                "materialized_at": NOW,
                "fresh_until": NOW + timedelta(days=1),
                "partition_row_count": 0,
                "range_row_count": 0,
                "matched_row_count": 0,
                "empty_reason": "materialized_partitions_empty",
                "rows": (),
                "row_count": 0,
                "truncated": False,
            }

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_materialized_standard_data_service] = MaterializedService
    client = TestClient(app)

    response = client.post(
        "/api/v1/data/standard-items/cn_a_daily_bars/read",
        json={
            "object_ids": ["000001.SZ"],
            "start": "2026-07-01T00:00:00+08:00",
            "end": "2026-08-01T00:00:00+08:00",
            "filters": [{"field": "trade_date", "operator": "gte", "values": ["2026-07-15"]}],
        },
    )

    assert response.status_code == 200
    assert response.json()["materialization_status"] == "reused"
    assert captured["item_code"] == "cn_a_daily_bars"
    assert captured["object_ids"] == ("000001.SZ",)
    assert captured["refresh"] == "if_missing_or_stale"
    assert captured["filters"] == (StandardDataFilter("trade_date", "gte", ("2026-07-15",)),)


def _legacy_fastapi_requires_timezone_in_standard_data_range() -> None:
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    client = TestClient(app)

    response = client.post(
        "/api/v1/data/standard-items/cn_a_daily_bars/read",
        json={
            "object_ids": ["000001.SZ"],
            "start": "2026-07-01T00:00:00",
            "end": "2026-08-01T00:00:00",
        },
    )

    assert response.status_code == 422
    assert "包含时区" in response.text


def _legacy_fastapi_returns_standard_data_original_error_diagnostics() -> None:
    class MaterializedService:
        def read(self, item_code: str, **_parameters: object) -> object:
            original = RuntimeError("TuShare 返回：抱歉，您没有访问该接口的权限")
            raise StandardDataSourceUnavailableError(
                "tushare.daily 请求失败：当前数据源凭证没有该接口的访问权限。",
                item_code=item_code,
                stage="request_source_api",
                connector_code="tushare",
                api_name="daily",
                original_error=original,
            )

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_materialized_standard_data_service] = MaterializedService
    client = TestClient(app)

    response = client.post(
        "/api/v1/data/standard-items/cn_a_daily_bars/read",
        json={
            "object_ids": ["000001.SZ"],
            "start": "2026-07-01T00:00:00+08:00",
            "end": "2026-08-01T00:00:00+08:00",
        },
    )

    assert response.status_code == 503
    payload = response.json()
    assert payload["error"] == payload["detail"]
    assert isinstance(payload["error"]["request_id"], str)
    assert payload["error"]["code"] == "source_unavailable"
    assert payload["error"]["title"] == "外部数据读取失败"
    assert payload["error"]["message"] == (
        "tushare.daily 请求失败：当前数据源凭证没有该接口的访问权限。"
    )
    assert payload["error"]["retryable"] is True
    assert payload["error"]["diagnostics"] == {
        "item_code": "cn_a_daily_bars",
        "stage": "request_source_api",
        "connector_code": "tushare",
        "api_name": "daily",
        "original_error_type": "RuntimeError",
        "original_error_message": "TuShare 返回：抱歉，您没有访问该接口的权限",
    }
    assert response.headers["X-Request-ID"] == payload["error"]["request_id"]


def _legacy_fastapi_returns_fixed_source_disabled_error() -> None:
    class MaterializedService:
        def read(self, item_code: str, **_parameters: object) -> object:
            raise StandardDataSourceUnavailableError(
                "A 股日行情的固定数据源 tushare 已禁用，无法拉取新的 L1 数据。",
                item_code=item_code,
                stage="source_disabled",
                connector_code="tushare",
            )

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_materialized_standard_data_service] = MaterializedService
    client = TestClient(app)

    response = client.post(
        "/api/v1/data/standard-items/cn_a_daily_bars/read",
        json={
            "object_ids": ["000001.SZ"],
            "start": "2026-07-01T00:00:00+08:00",
            "end": "2026-08-01T00:00:00+08:00",
        },
    )

    assert response.status_code == 409
    payload = response.json()["error"]
    assert payload["code"] == "source_disabled"
    assert payload["title"] == "固定数据源已禁用"
    assert payload["retryable"] is False
    assert payload["diagnostics"] == {
        "item_code": "cn_a_daily_bars",
        "stage": "source_disabled",
        "connector_code": "tushare",
    }


def test_fastapi_reads_live_standard_data_through_internal_service() -> None:
    captured: dict[str, object] = {}

    class LiveService:
        def query(self, item_code: str, **parameters: object) -> dict[str, object]:
            captured.update({"item_code": item_code, **parameters})
            return {
                "item_code": item_code,
                "source_id": "akshare-main",
                "connector_code": "akshare",
                "api_name": "stock_zh_a_spot_em",
                "fetched_at": NOW,
                "rows": (),
                "row_count": 0,
                "truncated": False,
            }

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_live_standard_data_service] = LiveService
    client = TestClient(app)

    response = client.post(
        "/api/v1/data/standard-items/live_cn_a_quotes/live",
        json={"limit": 100},
    )

    assert response.status_code == 200
    assert response.json()["connector_code"] == "akshare"
    assert captured == {
        "item_code": "live_cn_a_quotes",
        "limit": 100,
        "index_scope": "沪深重要指数",
    }


def _legacy_fastapi_lists_standard_data_partitions() -> None:
    class MaterializedService:
        def list_partitions(self, item_code: str, *, status: str) -> dict[str, object]:
            assert item_code == "cn_a_daily_bars"
            assert status == "fresh"
            return {
                "item_code": item_code,
                "entries": (
                    {
                        "partition_id": "00000000-0000-4000-8000-000000000001",
                        "item_code": item_code,
                        "scope_kind": "instrument",
                        "scope_identity": "000001.SZ",
                        "partition_key": "month=2026-07",
                        "input_hash": ContentHash("sha256:" + "1" * 64),
                        "converter_ref": "standard_data.cn_a_daily_bars.v1",
                        "primary_key": ("ts_code", "trade_date"),
                        "range_start": NOW,
                        "range_end": NOW + timedelta(days=1),
                        "materialized_at": NOW,
                        "fresh_until": NOW + timedelta(days=1),
                        "object_uri": "objects/example.parquet",
                        "object_hash": ContentHash("sha256:" + "2" * 64),
                        "byte_size": 128,
                        "row_count": 20,
                        "source_partition_ids": ("00000000-0000-4000-8000-000000000002",),
                    },
                ),
                "total": 1,
                "fresh_count": 1,
                "stale_count": 0,
                "row_count": 20,
            }

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_materialized_standard_data_service] = MaterializedService
    client = TestClient(app)

    listed = client.get(
        "/api/v1/data/standard-items/cn_a_daily_bars/partitions",
        params={"status": "fresh"},
    )

    assert listed.status_code == 200
    assert listed.json()["fresh_count"] == 1
    assert listed.json()["entries"][0]["input_hash"] == "sha256:" + "1" * 64
    assert listed.json()["entries"][0]["object_hash"] == "sha256:" + "2" * 64
