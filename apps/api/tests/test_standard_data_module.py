from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api.dependencies.data_platform import (
    get_cached_standard_data_service,
    get_data_platform_principal,
    get_live_standard_data_service,
)
from app.application.data import (
    CatalogPrincipal,
    DataPlatformUnitOfWorkFactory,
)
from app.application.data.connectors import ConnectorCredentials
from app.application.data.source_packages import (
    SourcePackageRegistration,
    SourcePackageRegistry,
)
from app.application.data.standard_data import (
    LiveStandardDataRequest,
    StandardDataApplicationService,
    StandardDataPythonStrategyInterface,
    StandardDataReadRequest,
)
from app.application.data.standard_data_cache import (
    CachedStandardDataResult,
    CachedStandardDataService,
    calculate_standard_data_fresh_until,
)
from app.application.data.standard_data_catalog import (
    STANDARD_DATA_CATEGORY_PATHS,
    StandardDataCatalog,
    StandardDataExpirationPolicy,
)
from app.application.data.standard_data_converters import (
    convert_standard_data,
    standard_exchange_code,
    standard_index_code,
    standard_security_code,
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
    CredentialRef,
    Source,
    SourceEnvironment,
    SourceHealthStatus,
    SourceKey,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    SqlAlchemyStandardDataCacheStore,
    create_data_platform_session_factory,
)
from app.infrastructure.data.builtin_source_catalog import ensure_supported_source_definitions
from app.main import create_app

NOW = datetime(2026, 7, 31, 10, tzinfo=UTC)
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
            "turnover_rate_f": 1.2,
            "pe_ttm": 8,
            "pb": 0.9,
            "dv_ttm": 2.1,
            "total_mv": 10,
            "circ_mv": 8,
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


def persisted_standard_data_item_codes() -> tuple[str, ...]:
    return tuple(
        item.code
        for item in StandardDataCatalog().list_items()
        if item.update_policy.storage_mode == "persisted"
    )


def test_catalog_covers_medium_low_frequency_and_live_boundaries() -> None:
    items = StandardDataCatalog().list_items()

    assert len(items) == 18
    assert {item.code for item in items} >= {
        "cn_a_daily_bars",
        "cn_a_daily_valuation",
        "cn_a_financial_facts",
        "cn_index_constituents",
        "cn_fund_daily_bars",
        "cn_macro_indicators",
        "live_cn_a_quotes",
    }
    for item in items:
        assert item.sources
        assert item.converter_ref
        if item.update_policy.storage_mode == "persisted":
            assert item.update_policy.trigger == "on_request_cached"
            assert item.update_policy.expiration_policy is not None
            assert item.update_policy.cache_scope is not None
            assert {field.name for field in item.fields} >= {"known_at", "ingested_at"}
        else:
            assert item.update_policy.trigger == "on_request"


def test_internal_standard_data_service_is_the_shared_business_entry() -> None:
    captured: dict[str, object] = {}
    expected = object()

    class CachedService:
        def read(self, item_code: str, **parameters: object) -> object:
            captured.update({"item_code": item_code, **parameters})
            return expected

    service = StandardDataApplicationService(
        cached=cast(CachedStandardDataService, CachedService()),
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
        "refresh": "if_stale",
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
    read_result = CachedStandardDataResult(
        item_code="cn_a_daily_bars",
        cache_status="hit",
        cache_scope="instrument:000001.SZ",
        object_ids=("000001.SZ",),
        fetched_at=NOW,
        fresh_until=NOW + timedelta(hours=1),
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
        ) -> CachedStandardDataResult:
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
        "cn_a_adjustment_factors": ("000001.SZ",),
        "cn_a_financial_indicators": ("000001.SZ",),
        "cn_a_financial_facts": ("000001.SZ",),
        "cn_a_corporate_actions": ("000001.SZ",),
        "cn_index_daily_bars": ("000300.SH",),
        "cn_index_constituents": ("000300.SH",),
        "cn_fund_daily_bars": ("510300.SH",),
        "cn_macro_indicators": ("macro_china_gdp",),
        "interest_rates": ("隔夜",),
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
        def __init__(self) -> None:
            self.calls: list[tuple[str, dict[str, object]]] = []

        def __getattr__(self, api_name: str):  # type: ignore[no-untyped-def]
            if api_name not in SAMPLE_SOURCE_ROWS_BY_API:
                raise AttributeError(api_name)

            def call(**parameters: object) -> list[dict[str, object]]:
                self.calls.append((api_name, dict(parameters)))
                return SAMPLE_SOURCE_ROWS_BY_API[api_name]

            return call

    clients = {
        ConnectorCode("tushare"): FixturePackageClient(),
        ConnectorCode("akshare"): FixturePackageClient(),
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

    cache_store = SqlAlchemyStandardDataCacheStore(sessions)
    cached = CachedStandardDataService(
        unit_of_work_factory=factory,
        cache_store=cache_store,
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
        "cn_a_adjustment_factors": ("000001.SZ",),
        "cn_a_financial_indicators": ("000001.SZ",),
        "cn_a_financial_facts": ("000001.SZ",),
        "cn_a_corporate_actions": ("000001.SZ",),
        "cn_index_daily_bars": ("000300.SH",),
        "cn_index_constituents": ("000300.SH",),
        "cn_fund_daily_bars": ("510300.SH",),
        "cn_macro_indicators": ("macro_china_gdp",),
        "interest_rates": ("隔夜",),
    }
    catalog = StandardDataCatalog()

    for item in catalog.list_items():
        if item.update_policy.storage_mode == "persisted":
            result = cached.read(
                item.code,
                object_ids=object_ids_by_item.get(item.code, ()),
                start=datetime(1990, 1, 1, tzinfo=UTC),
                end=datetime(2027, 1, 1, tzinfo=UTC),
                refresh="force",
                limit=20_000,
            )
            overview = cached.list_cache(item.code)
            assert result.cache_status == "refreshed", item.code
            assert result.rows, item.code
            assert overview.total == 1, item.code
            assert overview.row_count > 0, item.code
        else:
            result = live.query(item.code, limit=100)
            assert result.rows, item.code
            assert result.row_count > 0, item.code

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
        and not (item.code == "cn_macro_indicators" and binding.api_name != "macro_china_gdp")
    }
    assert expected_primary_apis <= called_apis


def test_every_persisted_item_uses_on_request_cache_instead_of_a_schedule() -> None:
    for item_code in persisted_standard_data_item_codes():
        policy = StandardDataCatalog().get_item(item_code).update_policy
        assert policy.trigger == "on_request_cached"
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


def test_standard_data_read_reuses_object_cache_and_force_refreshes(tmp_path: Path) -> None:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'standard-cache.db'}")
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
                source_key=SourceKey("tushare_cache_test"),
                name="TuShare 缓存测试源",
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

    service = CachedStandardDataService(
        unit_of_work_factory=factory,
        cache_store=SqlAlchemyStandardDataCacheStore(sessions),
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW,
    )
    request = {
        "object_ids": ("000001",),
        "start": datetime(2026, 7, 1, tzinfo=UTC),
        "end": datetime(2026, 8, 1, tzinfo=UTC),
        "limit": 100,
    }

    first = service.read("cn_a_daily_bars", refresh="if_stale", **request)
    second = service.read(
        "cn_a_daily_bars",
        refresh="if_stale",
        **{
            **request,
            "start": datetime(2026, 7, 15, tzinfo=UTC),
            "end": datetime(2026, 7, 31, tzinfo=UTC),
        },
    )
    forced = service.read("cn_a_daily_bars", refresh="force", **request)
    expired_service = CachedStandardDataService(
        unit_of_work_factory=factory,
        cache_store=SqlAlchemyStandardDataCacheStore(sessions),
        package_registry=packages,
        credential_resolver=Credentials(),
        clock=lambda: NOW + timedelta(days=2),
    )
    expired = expired_service.read("cn_a_daily_bars", refresh="if_stale", **request)

    assert first.cache_status == "refreshed"
    assert second.cache_status == "hit"
    assert forced.cache_status == "refreshed"
    assert expired.cache_status == "refreshed"
    assert first.object_ids == ("000001.SZ",)
    assert native_client.calls[0]["ts_code"] == "000001.SZ"
    assert first.fresh_until == datetime(2026, 7, 31, 10, 30, tzinfo=UTC)
    overview = service.list_cache("cn_a_daily_bars")
    assert overview.total == 1
    assert overview.row_count == 1
    assert overview.entries[0].scope_identity == "000001.SZ"
    refreshed = service.refresh_cache_entry(
        "cn_a_daily_bars",
        overview.entries[0].cache_id,
    )
    assert refreshed.cache_status == "refreshed"
    assert service.delete_cache_entry(
        "cn_a_daily_bars",
        overview.entries[0].cache_id,
    )
    assert service.list_cache("cn_a_daily_bars").total == 0
    assert len(native_client.calls) == 4
    assert native_client.calls == [
        {
            "ts_code": "000001.SZ",
            "start_date": "20260701",
            "end_date": "20260801",
        },
        {
            "ts_code": "000001.SZ",
            "start_date": "20260701",
            "end_date": "20260801",
        },
        {
            "ts_code": "000001.SZ",
            "start_date": "20260701",
            "end_date": "20260801",
        },
        {
            "ts_code": "000001.SZ",
            "start_date": "20260701",
            "end_date": "20260801",
        },
    ]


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
        "cn_macro_indicators": {
            "akshare.macro_china_gdp": [{"季度": "2026年第2季度", "国内生产总值-绝对值": 100}],
            "akshare.macro_china_cpi": [],
            "akshare.macro_china_pmi": [],
        },
        "interest_rates": {
            "akshare.rate_interbank": [
                {
                    "market": "上海银行同业拆借市场",
                    "symbol": "Shibor人民币",
                    "indicator": "隔夜",
                    "报告日": "2026-07-30",
                    "利率": 1.5,
                }
            ]
        },
    }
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


def test_daily_bar_converter_keeps_tushare_primary_and_normalizes_units() -> None:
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


def test_macro_converter_normalizes_quarter_and_month_periods() -> None:
    rows = convert_standard_data(
        "cn_macro_indicators",
        {
            "akshare.macro_china_gdp": [
                {"季度": "2026年第2季度", "国内生产总值-绝对值": 100},
                {"季度": "2025年第1-4季度", "国内生产总值-绝对值": 90},
            ],
            "akshare.macro_china_cpi": [{"月份": "2026年06月份", "全国-同比增长": 0.5}],
            "akshare.macro_china_pmi": [],
        },
        fetched_at=NOW,
    )

    assert {(row["indicator_code"], row["period"]) for row in rows} == {
        ("gdp", datetime(2026, 6, 30).date()),
        ("gdp", datetime(2025, 12, 31).date()),
        ("cpi_yoy", datetime(2026, 6, 30).date()),
    }


def test_fastapi_exposes_searchable_standard_data_catalog() -> None:
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        subject="user:standard-data-viewer",
        roles=frozenset({"viewer"}),
    )
    client = TestClient(app)

    response = client.get("/api/v1/data/standard-items", params={"search": "市盈率"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["code"] == "cn_a_daily_valuation"
    assert payload["items"][0]["sources"][0]["api_name"] == "daily_basic"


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


def test_fastapi_reads_standard_data_by_object_through_cache() -> None:
    captured: dict[str, object] = {}

    class CacheService:
        def read(self, item_code: str, **parameters: object) -> dict[str, object]:
            captured.update({"item_code": item_code, **parameters})
            return {
                "item_code": item_code,
                "cache_status": "hit",
                "cache_scope": "instrument",
                "object_ids": parameters["object_ids"],
                "fetched_at": NOW,
                "fresh_until": NOW + timedelta(days=1),
                "rows": (),
                "row_count": 0,
                "truncated": False,
            }

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_cached_standard_data_service] = CacheService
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
    assert response.json()["cache_status"] == "hit"
    assert captured["item_code"] == "cn_a_daily_bars"
    assert captured["object_ids"] == ("000001.SZ",)
    assert captured["refresh"] == "if_stale"
    assert captured["filters"] == (StandardDataFilter("trade_date", "gte", ("2026-07-15",)),)


def test_fastapi_requires_timezone_in_standard_data_range() -> None:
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


def test_fastapi_returns_standard_data_original_error_diagnostics() -> None:
    class CacheService:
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
    app.dependency_overrides[get_cached_standard_data_service] = CacheService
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


def test_fastapi_manages_standard_data_cache() -> None:
    class CacheService:
        def list_cache(self, item_code: str, *, status: str) -> dict[str, object]:
            assert item_code == "cn_a_daily_bars"
            assert status == "fresh"
            return {
                "item_code": item_code,
                "entries": (),
                "total": 1,
                "fresh_count": 1,
                "expired_count": 0,
                "row_count": 20,
            }

        def delete_expired_cache(self, item_code: str) -> int:
            assert item_code == "cn_a_daily_bars"
            return 2

        def delete_cache_entry(self, item_code: str, cache_id: str) -> bool:
            return item_code == "cn_a_daily_bars" and cache_id == "cache-1"

    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_cached_standard_data_service] = CacheService
    client = TestClient(app)

    listed = client.get(
        "/api/v1/data/standard-items/cn_a_daily_bars/cache",
        params={"status": "fresh"},
    )
    expired = client.delete("/api/v1/data/standard-items/cn_a_daily_bars/cache/expired")
    deleted = client.delete("/api/v1/data/standard-items/cn_a_daily_bars/cache/cache-1")

    assert listed.status_code == 200
    assert listed.json()["fresh_count"] == 1
    assert expired.json() == {"deleted_count": 2}
    assert deleted.json() == {"deleted_count": 1}
