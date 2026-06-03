from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataItemRecord,
    DataJob,
    DataLineageEvent,
    DataProviderHealth,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    FinanceBasicRecord,
    MarketCalendar,
)


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "DataHub Operator",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_datahub_fixture(db: Session) -> str:
    checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
    provider = DataProviderRecord(
        code="tushare",
        name="TuShare Pro",
        provider_type="market_data",
        config={"markets": ["CN_A"], "priority": 10},
        is_active=True,
    )
    health = DataProviderHealth(
        provider_code="tushare",
        status="OK",
        checked_at=checked_at,
        last_success_at=checked_at,
        latency_ms=100,
        details={"quota_remaining": 1000},
    )
    job = DataJob(
        job_code="cn_daily_bar_sync_20260517",
        provider_code="tushare",
        dataset="cn_a_daily_bars",
        market="CN_A",
        symbols=["600000.SH"],
        job_type="scheduled_sync",
        status="completed",
        started_at=checked_at,
        finished_at=datetime(2026, 5, 17, 9, 1, tzinfo=UTC),
        records_fetched=1,
        records_inserted=1,
        records_updated=0,
        records_failed=0,
        params={"trade_date": "2026-05-16"},
        lineage={"source": "tushare.daily"},
    )
    issue = DataQualityIssue(
        dataset="cn_a_daily_bars",
        provider_code="tushare",
        market="CN_A",
        symbol="600000.SH",
        issue_type="STALE_DATA",
        severity="warning",
        issue_date=date(2026, 5, 16),
        description="最近交易日日 K 尚未同步。",
        evidence={"latest_trade_date": "2026-05-15"},
        status="OPEN",
    )
    lineage = DataLineageEvent(
        job=job,
        dataset="cn_a_daily_bars",
        source_provider="tushare",
        source_ref={"api": "daily"},
        target_table="daily_bars",
        target_ref={"symbol": "600000.SH"},
        transform_version="daily-bars-normalizer-v1",
        input_hash="raw-hash",
        output_hash="core-hash",
    )
    db.add_all([provider, health, job, issue, lineage])
    db.commit()
    return issue.id


def test_datahub_provider_list_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/data/providers")

    assert response.status_code == 401


def test_list_data_providers_includes_latest_health() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-providers@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)
            db.add_all(
                [
                    DataProviderRecord(
                        code="legacy_public_source",
                        name="历史公开源",
                        provider_type="public",
                        config={},
                        is_active=True,
                    ),
                    DataProviderRecord(
                        code="legacy_global_source",
                        name="历史海外源",
                        provider_type="global",
                        config={},
                        is_active=True,
                    ),
                ]
            )
            db.commit()

        response = client.get("/api/v1/data/providers", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert [provider["code"] for provider in payload] == ["tushare"]
    assert payload[0]["operational_status"] == "ready"
    assert payload[0]["next_action"] == "可作为数据项主源或备用源。"
    assert payload[0]["health"]["status"] == "OK"
    assert payload[0]["health"]["details"]["quota_remaining"] == 1000


def test_provider_operational_state_prefers_health_suggested_action() -> None:
    from app.api.v1.data import provider_operational_state

    provider = DataProviderRecord(
        code="tushare",
        name="TuShare Pro",
        provider_type="market_data",
        config={},
        is_active=True,
    )
    health = DataProviderHealth(
        provider_code="tushare",
        status="DEGRADED",
        checked_at=datetime(2026, 5, 17, 9, 0, tzinfo=UTC),
        details={
            "failure_kind": "missing_credentials",
            "suggested_action": "请在数据源管理中保存 TuShare Pro Token 后重新测试连接。",
        },
    )

    assert provider_operational_state(provider, health) == (
        "degraded",
        "请在数据源管理中保存 TuShare Pro Token 后重新测试连接。",
    )


def test_provider_catalog_only_includes_tushare_and_akshare() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "data-provider-catalog@example.com")

        response = client.get("/api/v1/data/provider-catalog", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert all("region" not in provider for provider in payload["providers"])
    codes = {provider["code"] for provider in payload["providers"]}
    assert codes == {"tushare", "akshare"}
    catalog_provider_codes = codes
    for dataset in payload["datasets"]:
        assert set(dataset["recommended_providers"]).issubset(catalog_provider_codes)
    tushare = next(provider for provider in payload["providers"] if provider["code"] == "tushare")
    tushare_config_keys = {field["key"] for field in tushare["config_schema"]}
    assert "api_token" in tushare_config_keys
    assert "api_token_env" not in tushare_config_keys
    assert "python_package" not in tushare_config_keys
    assert "base_url" not in tushare_config_keys
    assert "markets" not in tushare_config_keys
    akshare = next(provider for provider in payload["providers"] if provider["code"] == "akshare")
    assert akshare["auth_type"] == "none"
    assert akshare["config_schema"] == []
    assert "cn_a_daily_bars" in tushare["supported_datasets"]
    assert tushare["supported_datasets"] == [
        capability["dataset"]
        for capability in tushare["capabilities"]
        if capability["status"] == "available"
    ]
    tushare_daily_bar = next(
        capability
        for capability in tushare["capabilities"]
        if capability["dataset"] == "cn_a_daily_bars"
    )
    assert tushare_daily_bar == {
        "dataset": "cn_a_daily_bars",
        "market": "CN_A",
        "category": "股票行情",
        "status": "available",
        "role": "primary",
        "provider_api": "daily",
        "execution_mode": "execute_now",
        "notes": "已接入标准化同步任务，可立即执行或排队运行。",
    }
    tushare_available = {
        capability["dataset"]: capability
        for capability in tushare["capabilities"]
        if capability["status"] == "available"
    }
    akshare_available = {
        capability["dataset"]: capability
        for capability in akshare["capabilities"]
        if capability["status"] == "available"
    }
    tushare_planned = {
        capability["dataset"]: capability
        for capability in tushare["capabilities"]
        if capability["status"] == "planned"
    }
    assert "cn_fund_nav" not in tushare_planned
    assert "cn_bond_rates" not in tushare_planned
    assert tushare_available["cn_macro_indicators"]["execution_mode"] == "queued"
    assert tushare_available["cn_macro_indicators"]["provider_api"] == (
        "cn_pmi/cn_cpi/cn_ppi/cn_m/sf_month/cn_gdp"
    )
    assert akshare_available["cn_macro_indicators"]["execution_mode"] == "queued"
    assert akshare_available["cn_index_daily_bars"]["execution_mode"] == "queued"
    assert akshare_available["cn_index_daily_bars"]["provider_api"] == "index_zh_a_hist"
    assert akshare_available["cn_market_sentiment"]["execution_mode"] == "queued"
    assert akshare_available["cn_market_sentiment"]["provider_api"] == "stock_news_em"
    dataset_codes = {dataset["code"] for dataset in payload["datasets"]}
    assert "cn_fund_nav" not in dataset_codes
    assert "cn_bond_rates" not in dataset_codes
    assert "global_fx_rates" not in dataset_codes
    assert "crypto_daily_bars" not in dataset_codes
    daily_bars = next(
        dataset for dataset in payload["datasets"] if dataset["code"] == "cn_a_daily_bars"
    )
    assert "A 股日 K 数据" == daily_bars["name"]
    stock_news = next(
        dataset for dataset in payload["datasets"] if dataset["code"] == "cn_stock_news"
    )
    assert stock_news["category"] == "新闻公告"
    akshare_daily_bar = next(
        capability
        for capability in akshare["capabilities"]
        if capability["dataset"] == "cn_a_daily_bars"
    )
    assert akshare_daily_bar["role"] == "fallback"
    assert akshare_daily_bar["provider_api"] == "stock_zh_a_hist"


def test_provider_catalog_lists_raw_stock_apis_independently_from_data_items() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "data-provider-raw-apis@example.com")

        response = client.get("/api/v1/data/provider-catalog", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    tushare = next(provider for provider in payload["providers"] if provider["code"] == "tushare")
    akshare = next(provider for provider in payload["providers"] if provider["code"] == "akshare")
    tushare_raw_apis = {raw_api["provider_api"]: raw_api for raw_api in tushare["raw_apis"]}
    akshare_raw_apis = {raw_api["provider_api"]: raw_api for raw_api in akshare["raw_apis"]}

    assert "stock_company" in tushare_raw_apis
    assert "stk_holdernumber" in tushare_raw_apis
    assert "stock_individual_info_em" in akshare_raw_apis
    assert "stock_board_concept_name_em" in akshare_raw_apis
    assert "macro_china_pmi" in akshare_raw_apis
    assert "macro_china_foreign_exchange_gold" in akshare_raw_apis
    assert "currency_boc_sina" in akshare_raw_apis
    assert "bond_spot_quote" in akshare_raw_apis
    assert "fx_daily" in tushare_raw_apis
    assert "repo_daily" in tushare_raw_apis
    assert "shibor_lpr" in tushare_raw_apis
    assert "macro_china_postal_telecommunicational" not in akshare_raw_apis
    assert all("/" not in raw_api["provider_api"] for raw_api in tushare["raw_apis"])
    assert all("dataset" not in raw_api for raw_api in tushare["raw_apis"])
    assert tushare_raw_apis["stk_limit"]["params"] == [
        "ts_code",
        "trade_date",
        "start_date",
        "end_date",
    ]
    assert akshare_raw_apis["stock_zh_a_hist_min_em"]["permission_level"] == "public"
    assert akshare_raw_apis["stock_zh_a_hist_min_em"]["category"] == "股票行情"
    assert akshare_raw_apis["currency_boc_sina"]["category"] == "外汇"
    assert akshare_raw_apis["bond_spot_quote"]["market"] == "CN_BOND"
    assert len(tushare["raw_apis"]) >= 70
    assert len(akshare["raw_apis"]) >= 70
    assert len(tushare["raw_apis"]) <= 90
    assert len(akshare["raw_apis"]) <= 90


def test_data_overview_groups_dataset_status_sources_jobs_and_quality() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-overview@example.com")
        checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
        with session_local() as db:
            db.add_all(
                [
                    DataProviderRecord(
                        code="tushare",
                        name="TuShare Pro",
                        provider_type="primary",
                        config={"markets": ["CN_A"]},
                        is_active=True,
                    ),
                    DataProviderRecord(
                        code="akshare",
                        name="AKShare",
                        provider_type="public",
                        config={},
                        is_active=True,
                    ),
                    DataProviderHealth(
                        provider_code="tushare",
                        status="OK",
                        checked_at=checked_at,
                        last_success_at=checked_at,
                        latency_ms=80,
                        details={"quota_remaining": 800},
                    ),
                    DataSourceSelection(
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        provider_code="tushare",
                        priority=1,
                        is_enabled=True,
                        purpose="primary",
                    ),
                    DataSourceSelection(
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        provider_code="akshare",
                        priority=2,
                        is_enabled=True,
                        purpose="fallback",
                    ),
                    DataJob(
                        job_code="manual_cn_a_daily_bars_sync",
                        provider_code="tushare",
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        symbols=["600000.SH"],
                        job_type="manual_sync",
                        status="completed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 1, tzinfo=UTC),
                        records_fetched=2,
                        records_inserted=1,
                        records_updated=1,
                        records_failed=0,
                        params={"start": "2026-05-16", "end": "2026-05-16"},
                        lineage={"source": "tushare.daily"},
                    ),
                    DataQualityIssue(
                        dataset="cn_a_daily_bars",
                        provider_code="tushare",
                        market="CN_A",
                        symbol="600000.SH",
                        issue_type="STALE_DATA",
                        severity="warning",
                        issue_date=date(2026, 5, 16),
                        description="最近交易日日 K 尚未同步。",
                        evidence={"latest_trade_date": "2026-05-15"},
                        status="OPEN",
                    ),
                ]
            )
            db.commit()

        response = client.get("/api/v1/data/overview", headers=auth_headers(tokens))
        financial_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"q": "财务指标"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["dataset_count"] >= 1
    assert payload["summary"]["degraded_dataset_count"] >= 1
    daily_bars = next(
        dataset for dataset in payload["datasets"] if dataset["code"] == "cn_a_daily_bars"
    )
    assert daily_bars["status"] == "degraded"
    assert daily_bars["primary_provider_code"] == "tushare"
    assert daily_bars["fallback_provider_codes"] == ["akshare"]
    assert daily_bars["open_quality_issue_count"] == 1
    assert daily_bars["worst_quality_severity"] == "warning"
    assert daily_bars["latest_job"]["status"] == "completed"
    assert daily_bars["latest_job"]["records_fetched"] == 2
    assert payload["summary"]["data_dimension_count"] >= 1
    market_category = next(
        category for category in payload["dimensions"] if category["code"] == "stock_market"
    )
    price_volume = next(item for item in market_category["items"] if item["code"] == "price_volume")
    assert price_volume["name"] == "价格成交量"
    assert price_volume["status"] == "degraded"
    assert price_volume["status_reason"] == "存在待处理质量问题。"
    assert price_volume["dataset_codes"] == ["cn_a_daily_bars"]
    assert "A 股日 K 数据" in price_volume["dataset_names"]
    assert price_volume["open_quality_issue_count"] == 1
    assert price_volume["quality_summary"] == {
        "open_issue_count": 1,
        "worst_severity": "warning",
        "issue_types": ["STALE_DATA"],
        "affected_datasets": ["cn_a_daily_bars"],
        "affected_symbols": ["600000.SH"],
        "latest_issue_at": "2026-05-16",
        "suggested_action": "sync",
        "blocking": False,
    }
    assert price_volume["recommended_action"] == "sync"
    assert price_volume["recommended_action_label"] == "补跑同步"
    assert price_volume["recommended_action_reason"] == "存在待处理质量问题，建议补跑受影响数据集。"
    assert price_volume["can_sync"] is True
    assert price_volume["sync_disabled_reason"] is None
    assert price_volume["source_health_summary"] == "主源 TuShare Pro 可用，备用源 AKShare 可用。"
    assert price_volume["latest_job"]["status"] == "completed"
    assert price_volume["primary_provider_code"] == "tushare"
    assert price_volume["fallback_provider_names"] == ["AKShare"]
    assert [source["code"] for source in price_volume["sources"]] == ["tushare", "akshare"]
    assert price_volume["sources"][0]["role"] == "primary"
    assert price_volume["sources"][0]["configured"] is True
    assert price_volume["latest_updated_at"].startswith("2026-05-17T09:01:00")
    assert price_volume["update_trigger"] == "定时任务"
    assert price_volume["update_frequency"] == "日频"
    assert price_volume["schema_version"] == "v1"
    assert {field["key"] for field in price_volume["schema_fields"]} >= {
        "instrument_code",
        "trade_date",
        "close",
        "volume",
    }
    assert price_volume["primary_key"] == ["instrument_code", "trade_date"]
    tushare_mapping = next(
        mapping
        for mapping in price_volume["provider_mappings"]
        if mapping["provider_code"] == "tushare"
    )
    assert tushare_mapping["provider_api"] == "daily"
    assert tushare_mapping["field_map"]["ts_code"] == "instrument_code"

    assert financial_response.status_code == 200
    financial_payload = financial_response.json()
    financial_indicator = next(
        item
        for category in financial_payload["categories"]
        for item in category["items"]
        if item["code"] == "financial_indicator"
    )
    assert financial_indicator["recommended_action"] == "configure_source"
    assert financial_indicator["recommended_action_label"] == "配置主源"
    assert financial_indicator["recommended_action_reason"] == "当前数据项尚未配置主数据源。"
    assert financial_indicator["can_sync"] is False
    assert financial_indicator["sync_disabled_reason"] == "请先配置主数据源。"


def test_data_overview_marks_dataset_stale_when_latest_success_exceeds_sla(monkeypatch) -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-overview-stale@example.com")
        monkeypatch.setattr(
            "app.api.v1.data.now_china",
            lambda: datetime(2026, 5, 23, 9, 0, tzinfo=UTC),
        )
        checked_at = datetime(2026, 5, 20, 9, 0, tzinfo=UTC)
        with session_local() as db:
            db.add_all(
                [
                    DataProviderRecord(
                        code="tushare",
                        name="TuShare Pro",
                        provider_type="primary",
                        config={"markets": ["CN_A"]},
                        is_active=True,
                    ),
                    DataProviderHealth(
                        provider_code="tushare",
                        status="OK",
                        checked_at=checked_at,
                        last_success_at=checked_at,
                        latency_ms=80,
                        details={"quota_remaining": 800},
                    ),
                    DataSourceSelection(
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        provider_code="tushare",
                        priority=1,
                        is_enabled=True,
                        purpose="primary",
                    ),
                    DataJob(
                        job_code="manual_cn_a_daily_bars_sync",
                        provider_code="tushare",
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        symbols=["600000.SH"],
                        job_type="manual_sync",
                        status="completed",
                        started_at=checked_at,
                        finished_at=checked_at,
                        records_fetched=2,
                        records_inserted=1,
                        records_updated=1,
                        records_failed=0,
                        params={"start": "2026-05-19", "end": "2026-05-19"},
                        lineage={"source": "tushare.daily"},
                    ),
                ]
            )
            db.commit()

        response = client.get("/api/v1/data/overview", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["stale_dataset_count"] >= 1
    daily_bars = next(
        dataset for dataset in payload["datasets"] if dataset["code"] == "cn_a_daily_bars"
    )
    assert daily_bars["status"] == "stale"
    assert daily_bars["status_reason"] == "最近成功同步已超过 36 小时 SLA。"
    assert daily_bars["freshness_status"] == "stale"
    assert daily_bars["freshness_reason"] == "最近成功同步已超过 36 小时 SLA。"
    assert daily_bars["sla_hours"] == 36
    assert daily_bars["stale_after_at"].startswith("2026-05-21T21:00:00")


def test_data_dimensions_api_returns_dimension_source_catalog() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-dimensions@example.com")
        checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
        with session_local() as db:
            db.add_all(
                [
                    DataProviderRecord(
                        code="tushare",
                        name="TuShare Pro",
                        provider_type="primary",
                        config={"markets": ["CN_A"]},
                        is_active=True,
                    ),
                    DataProviderHealth(
                        provider_code="tushare",
                        status="OK",
                        checked_at=checked_at,
                        last_success_at=checked_at,
                        latency_ms=80,
                        details={"quota_remaining": 800},
                    ),
                    DataSourceSelection(
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        provider_code="tushare",
                        priority=1,
                        is_enabled=True,
                        purpose="primary",
                    ),
                ]
            )
            db.commit()

        response = client.get("/api/v1/data/dimensions", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert {category["code"] for category in payload["categories"]} == {
        "stock",
        "stock_market",
        "stock_fundamental",
        "capital_behavior",
        "index_industry",
        "macro",
        "text_event",
    }
    dimension_codes = {
        item["code"] for category in payload["categories"] for item in category["items"]
    }
    assert {
        "security_master",
        "trading_calendar",
        "price_volume",
        "adjustment",
        "income_statement",
        "balance_sheet",
        "cash_flow_statement",
        "financial_indicator",
        "cn_gdp",
        "cn_cpi",
        "cn_pmi",
        "announcements",
        "news_flash",
        "index_daily_bar",
        "index_member_weight",
        "money_flow",
        "northbound_top10",
    }.issubset(dimension_codes)
    unsupported_dimension_codes = {
        "company_profile",
        "fund_nav",
        "limit_price",
        "macro_indicator",
        "margin_trading",
        "treasury_yield_curve",
        "fx_rates",
        "hk_daily_bar",
        "us_daily_bar",
    }
    assert unsupported_dimension_codes.isdisjoint(dimension_codes)
    assert len(dimension_codes) == 23
    market_category = next(
        category for category in payload["categories"] if category["code"] == "stock_market"
    )
    price_volume = next(item for item in market_category["items"] if item["code"] == "price_volume")
    assert price_volume["cadence"] == "日频"
    assert price_volume["latest_updated_at"] is None
    assert price_volume["update_trigger"] == "定时任务"
    assert price_volume["update_frequency"] == "日频"
    assert "datasets" not in price_volume
    assert price_volume["schema_version"] == "v1"
    assert price_volume["time_field"] == "trade_date"
    assert price_volume["primary_key"] == ["instrument_code", "trade_date"]
    assert {field["key"] for field in price_volume["schema_fields"]} >= {
        "instrument_code",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "amount",
    }
    assert price_volume["provider_mappings"] == [
        {
            "provider_code": "tushare",
            "provider_name": "TuShare Pro",
            "provider_api": "daily",
            "status": "available",
            "field_map": {
                "ts_code": "instrument_code",
                "trade_date": "trade_date",
                "open": "open",
                "high": "high",
                "low": "low",
                "close": "close",
                "vol": "volume",
                "amount": "amount",
            },
            "notes": "当前默认数据源，字段经适配层转换为 WealthQuant 内部 schema。",
        },
        {
            "provider_code": "akshare",
            "provider_name": "AKShare",
            "provider_api": "stock_zh_a_hist",
            "status": "available",
            "field_map": {
                "股票代码": "instrument_code",
                "日期": "trade_date",
                "开盘": "open",
                "最高": "high",
                "最低": "low",
                "收盘": "close",
                "成交量": "volume",
                "成交额": "amount",
            },
            "notes": "公开数据源，适合作为补充、校验和备用执行来源。",
        },
    ]
    assert price_volume["sources"][0]["code"] == "tushare"
    assert price_volume["sources"][0]["name"] == "TuShare Pro"
    assert price_volume["sources"][0]["role"] == "primary"
    assert price_volume["sources"][0]["configured"] is True
    assert price_volume["sources"][0]["health_status"] == "OK"
    announcements = next(
        item
        for category in payload["categories"]
        for item in category["items"]
        if item["code"] == "announcements"
    )
    assert announcements["schema_fields"][0]["key"] == "announcement_id"
    assert announcements["provider_mappings"][0]["provider_api"] == "anns"


def test_data_dimensions_api_filters_by_query_category_and_status() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-dimensions-filter@example.com")
        checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
        with session_local() as db:
            db.add_all(
                [
                    DataProviderRecord(
                        code="tushare",
                        name="TuShare Pro",
                        provider_type="primary",
                        config={"markets": ["CN_A"]},
                        is_active=True,
                    ),
                    DataProviderHealth(
                        provider_code="tushare",
                        status="OK",
                        checked_at=checked_at,
                        last_success_at=checked_at,
                        latency_ms=80,
                        details={"quota_remaining": 800},
                    ),
                    DataSourceSelection(
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        provider_code="tushare",
                        priority=1,
                        is_enabled=True,
                        purpose="primary",
                    ),
                    DataQualityIssue(
                        dataset="cn_a_daily_bars",
                        provider_code="tushare",
                        market="CN_A",
                        symbol="600000.SH",
                        issue_type="STALE_DATA",
                        severity="warning",
                        issue_date=date(2026, 5, 16),
                        description="最近交易日日 K 尚未同步。",
                        evidence={"latest_trade_date": "2026-05-15"},
                        status="OPEN",
                    ),
                ]
            )
            db.commit()

        query_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"q": "财务指标"},
        )
        category_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"category": "stock_market"},
        )
        status_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"status_filter": "degraded"},
        )
        attention_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"status_filter": "attention"},
        )
        quality_status_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"quality_status": "with_issues"},
        )
        issue_type_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={"issue_type": "STALE_DATA"},
        )
        combined_response = client.get(
            "/api/v1/data/dimensions",
            headers=auth_headers(tokens),
            params={
                "status_filter": "attention",
                "quality_status": "with_issues",
                "issue_type": "STALE_DATA",
            },
        )

    assert query_response.status_code == 200
    query_payload = query_response.json()
    query_codes = {
        item["code"]
        for category in query_payload["categories"]
        for item in category["items"]
    }
    assert "financial_indicator" in query_codes
    assert all(
        "财务" in " ".join([item["name"], item["description"], *item["dataset_names"]])
        or item["code"] == "financial_indicator"
        for category in query_payload["categories"]
        for item in category["items"]
    )

    assert category_response.status_code == 200
    category_payload = category_response.json()
    assert [category["code"] for category in category_payload["categories"]] == ["stock_market"]
    assert {item["code"] for item in category_payload["categories"][0]["items"]} >= {
        "price_volume",
        "adjustment",
    }

    assert status_response.status_code == 200
    status_payload = status_response.json()
    status_codes = {
        item["code"]
        for category in status_payload["categories"]
        for item in category["items"]
    }
    assert "price_volume" in status_codes
    assert all(
        item["status"] == "degraded"
        for category in status_payload["categories"]
        for item in category["items"]
    )

    assert attention_response.status_code == 200
    attention_payload = attention_response.json()
    assert attention_payload["total_count"] >= attention_payload["filtered_count"] >= 1
    assert attention_payload["status_counts"]["attention"] >= 1
    assert {
        item["code"]
        for category in attention_payload["categories"]
        for item in category["items"]
    } == {"price_volume"}
    assert all(
        item["status"] in {"blocked", "degraded", "failed", "stale"}
        for category in attention_payload["categories"]
        for item in category["items"]
    )

    assert quality_status_response.status_code == 200
    quality_status_payload = quality_status_response.json()
    quality_status_codes = {
        item["code"]
        for category in quality_status_payload["categories"]
        for item in category["items"]
    }
    assert quality_status_codes == {"price_volume"}
    assert all(
        item["quality_summary"]["open_issue_count"] > 0
        for category in quality_status_payload["categories"]
        for item in category["items"]
    )

    assert issue_type_response.status_code == 200
    issue_type_payload = issue_type_response.json()
    issue_type_codes = {
        item["code"]
        for category in issue_type_payload["categories"]
        for item in category["items"]
    }
    assert issue_type_codes == {"price_volume"}
    assert all(
        "STALE_DATA" in item["quality_summary"]["issue_types"]
        for category in issue_type_payload["categories"]
        for item in category["items"]
    )

    assert combined_response.status_code == 200
    combined_payload = combined_response.json()
    assert combined_payload["filtered_count"] == 1
    assert [
        item["code"]
        for category in combined_payload["categories"]
        for item in category["items"]
    ] == ["price_volume"]


def test_dimension_source_selection_api_saves_akshare_mapping_for_core_ashare_dimensions() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "dimension-source-selection@example.com")

        response = client.put(
            "/api/v1/data/dimensions/price_volume/source-selections",
            headers=auth_headers(tokens),
            json={"provider_codes": ["akshare"]},
        )

        with session_local() as db:
            selections = list(
                db.scalars(
                    select(DataSourceSelection).where(
                        DataSourceSelection.dataset == "cn_a_daily_bars"
                    )
                )
            )

    assert response.status_code == 200
    payload = response.json()
    saved_pairs = {
        (item["dataset"], item["provider_code"], item["purpose"]) for item in payload["items"]
    }
    assert ("cn_a_daily_bars", "akshare", "primary") in saved_pairs
    assert all(selection.provider_code == "akshare" for selection in selections)


def test_dimension_source_selection_supports_akshare_for_raw_stock_research_dimensions() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "dimension-source-selection-raw@example.com")

        response = client.put(
            "/api/v1/data/dimensions/announcements/source-selections",
            headers=auth_headers(tokens),
            json={"provider_codes": ["akshare"]},
        )

        with session_local() as db:
            selection = db.scalar(
                select(DataSourceSelection).where(
                    DataSourceSelection.dataset == "cn_stock_announcements",
                    DataSourceSelection.provider_code == "akshare",
                )
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["dataset"] == "cn_stock_announcements"
    assert payload["items"][0]["provider_code"] == "akshare"
    assert selection is not None
    assert selection.purpose == "primary"


def test_dimension_source_selection_rejects_provider_without_dimension_mapping() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "dimension-source-selection-reject@example.com")

        response = client.put(
            "/api/v1/data/dimensions/income_statement/source-selections",
            headers=auth_headers(tokens),
            json={"provider_codes": ["akshare"]},
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "所选数据源不支持该数据维度。"


def test_legacy_dataset_source_selection_api_is_removed() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "legacy-source-selection@example.com")

        list_response = client.get(
            "/api/v1/data/source-selections",
            headers=auth_headers(tokens),
        )
        save_response = client.put(
            "/api/v1/data/source-selections",
            headers=auth_headers(tokens),
            json={
                "items": [
                    {
                        "dataset": "cn_a_daily_bars",
                        "market": "CN_A",
                        "provider_code": "tushare",
                    }
                ],
            },
        )

    assert list_response.status_code == 404
    assert save_response.status_code == 404


def test_configure_provider_filters_config_fields(monkeypatch) -> None:
    from app.core.config import Settings
    from app.datahub import registry

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.setattr(registry, "get_settings", lambda: Settings(tushare_token=None))

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-provider-config@example.com")

        configure_response = client.put(
            "/api/v1/data/providers/tushare/config",
            headers=auth_headers(tokens),
            json={
                "name": "TuShare Pro",
                "provider_type": "primary",
                "is_active": True,
                "config": {
                    "api_token": "",
                    "python_package": "tushare",
                    "timeout_seconds": 30,
                    "markets": ["CN_A", "HK"],
                },
            },
        )
        with session_local() as db:
            provider = db.scalar(
                select(DataProviderRecord).where(DataProviderRecord.code == "tushare")
            )
            health = db.scalar(
                select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
            )

    assert configure_response.status_code == 200
    assert "api_token" not in configure_response.json()["config"]
    assert "api_token_env" not in configure_response.json()["config"]
    assert "markets" not in configure_response.json()["config"]
    assert "python_package" not in configure_response.json()["config"]
    assert configure_response.json()["health"]["status"] == "DEGRADED"
    assert provider is not None
    assert provider.config["timeout_seconds"] == 30
    assert "markets" not in provider.config
    assert "python_package" not in provider.config
    assert health is not None
    assert health.last_failure_at is not None


def test_configure_provider_preserves_existing_secret_without_exposing_it(monkeypatch) -> None:
    from app.api.v1 import data
    from app.core.time import now_china

    def fake_health_check(
        db: Session,
        *,
        provider: DataProviderRecord,
    ) -> DataProviderHealth:
        health = DataProviderHealth(
            provider_code=provider.code,
            status="OK",
            message="TuShare 探活请求成功。",
            checked_at=now_china(),
            last_success_at=now_china(),
            latency_ms=12,
            details={
                "provider_type": "primary",
                "probe_api": "daily",
                "probe_symbol": "000001.SZ",
                "sample_count": 1,
            },
        )
        db.add(health)
        return health

    monkeypatch.setattr(data, "run_provider_health_check", fake_health_check)

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-provider-secret@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"api_token": "persisted-token", "timeout_seconds": 30},
                    is_active=True,
                )
            )
            db.commit()

        response = client.put(
            "/api/v1/data/providers/tushare/config",
            headers=auth_headers(tokens),
            json={
                "name": "TuShare Pro",
                "provider_type": "primary",
                "is_active": True,
                "config": {"api_token": ""},
            },
        )

        list_response = client.get("/api/v1/data/providers", headers=auth_headers(tokens))
        with session_local() as db:
            provider = db.scalar(
                select(DataProviderRecord).where(DataProviderRecord.code == "tushare")
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["configured_secret_keys"] == ["api_token"]
    assert "api_token" not in payload["config"]
    assert payload["config"]["timeout_seconds"] == 30
    assert payload["health"]["details"]["probe_api"] == "daily"
    assert list_response.status_code == 200
    assert list_response.json()[0]["configured_secret_keys"] == ["api_token"]
    assert "api_token" not in list_response.json()[0]["config"]
    assert provider is not None
    assert provider.config["api_token"] == "persisted-token"


def test_configure_provider_rejects_unknown_catalog_code() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-provider-unknown@example.com")

        response = client.put(
            "/api/v1/data/providers/unknown-source/config",
            headers=auth_headers(tokens),
            json={
                "name": "未知数据源",
                "provider_type": "custom",
                "is_active": True,
                "config": {},
            },
        )

        with session_local() as db:
            provider_count = len(list(db.scalars(select(DataProviderRecord))))

    assert response.status_code == 404
    assert response.json()["detail"] == "未找到数据源。"
    assert provider_count == 0


def test_health_check_updates_provider_health(monkeypatch) -> None:
    from app.core.config import Settings
    from app.datahub import registry

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.setattr(registry, "get_settings", lambda: Settings(tushare_token=None))

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-health@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)

        response = client.post(
            "/api/v1/data/providers/tushare/health-check",
            headers=auth_headers(tokens),
        )

        with session_local() as db:
            health = db.scalar(
                select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider_code"] == "tushare"
    assert payload["status"] == "DEGRADED"
    assert "token" in payload["message"].lower()
    assert health is not None
    assert health.last_failure_at is not None


def test_health_check_registers_catalog_akshare_provider(monkeypatch) -> None:
    from app.core.time import now_china
    from app.datahub import registry
    from app.datahub.providers.common import ProviderHealth

    def fake_probe(provider: DataProviderRecord) -> ProviderHealth:
        return ProviderHealth(
            provider_code=provider.code,
            status="OK",
            message="AKShare 轻量探活成功，返回 1 条交易日历记录。",
            checked_at=now_china(),
            details={
                "provider_type": "supplemental",
                "overwrite_policy": "requires_explicit_fallback",
                "probe_api": "tool_trade_date_hist_sina",
                "sample_count": 1,
            },
        )

    monkeypatch.setattr(registry, "run_provider_probe", fake_probe)

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-health-akshare@example.com")

        response = client.post(
            "/api/v1/data/providers/akshare/health-check",
            headers=auth_headers(tokens),
        )

        with session_local() as db:
            provider = db.scalar(
                select(DataProviderRecord).where(DataProviderRecord.code == "akshare")
            )
            health = db.scalar(
                select(DataProviderHealth).where(DataProviderHealth.provider_code == "akshare")
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider_code"] == "akshare"
    assert payload["status"] == "OK"
    assert payload["details"]["probe_api"] == "tool_trade_date_hist_sina"
    assert payload["details"]["sample_count"] == 1
    assert provider is not None
    assert provider.name == "AKShare"
    assert provider.provider_type == "public"
    assert provider.config == {}
    assert health is not None
    assert health.last_success_at is not None


def test_batch_health_check_registers_and_checks_all_catalog_providers(monkeypatch) -> None:
    from app.api.v1 import data
    from app.core.time import now_china

    checked_codes: list[str] = []

    def fake_health_check(
        db: Session,
        *,
        provider: DataProviderRecord,
    ) -> DataProviderHealth:
        checked_codes.append(provider.code)
        health = DataProviderHealth(
            provider_code=provider.code,
            status="OK",
            message=f"{provider.name} 探活成功。",
            checked_at=now_china(),
            last_success_at=now_china(),
            latency_ms=10,
            details={"probe_api": "health_check", "probe_symbol": provider.code},
        )
        db.add(health)
        return health

    monkeypatch.setattr(data, "run_provider_health_check", fake_health_check)

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-health-all@example.com")

        response = client.post(
            "/api/v1/data/providers/health-checks",
            headers=auth_headers(tokens),
        )

        with session_local() as db:
            providers = list(db.scalars(select(DataProviderRecord)))
            health_records = list(db.scalars(select(DataProviderHealth)))

    assert response.status_code == 200
    payload = response.json()
    assert [item["provider_code"] for item in payload] == ["tushare", "akshare"]
    assert checked_codes == ["tushare", "akshare"]
    assert {provider.code for provider in providers} == {"tushare", "akshare"}
    assert {health.provider_code for health in health_records} == {"tushare", "akshare"}


def test_list_data_jobs_and_create_queued_job() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-jobs@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)

        list_response = client.get("/api/v1/data/jobs", headers=auth_headers(tokens))
        create_response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_cn_daily_bar_sync",
                "provider_code": "tushare",
                "dataset": "cn_a_daily_bars",
                "market": "CN_A",
                "symbols": ["600000.SH"],
                "job_type": "manual_sync",
                "params": {"trade_date": "2026-05-16"},
            },
        )

    assert list_response.status_code == 200
    assert list_response.json()[0]["job_code"] == "cn_daily_bar_sync_20260517"
    assert create_response.status_code == 202
    created = create_response.json()
    assert created["status"] == "queued"
    assert created["records_fetched"] == 0


def test_create_raw_fetch_job_derives_provider_params_from_symbols_and_dates() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-raw-job-params@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="akshare",
                    name="AKShare",
                    provider_type="public",
                    config={},
                    is_active=True,
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_cn_stock_news_raw",
                "provider_code": "akshare",
                "dataset": "cn_stock_news",
                "market": "CN_A",
                "symbols": ["600000.SH"],
                "job_type": "raw_fetch",
                "params": {"start": "2026-05-14", "end": "2026-05-15"},
            },
        )

        with session_local() as db:
            job = db.scalar(select(DataJob).where(DataJob.job_code == "manual_cn_stock_news_raw"))

    assert response.status_code == 202
    assert job is not None
    assert job.params == {
        "start": "2026-05-14",
        "end": "2026-05-15",
        "symbol": "600000",
    }
    assert job.lineage["provider_api"] == "stock_news_em"
    assert job.lineage["provider_params_source"] == "derived_from_job_payload"


def test_create_raw_fetch_job_derives_index_code_for_tushare_index_weight() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-raw-index-params@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="market_data",
                    config={},
                    is_active=True,
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_cn_index_weight_raw",
                "provider_code": "tushare",
                "dataset": "cn_index_weights",
                "market": "CN_A",
                "symbols": ["000300.SH"],
                "job_type": "raw_fetch",
                "params": {"start": "2026-05-01", "end": "2026-05-31"},
            },
        )

        with session_local() as db:
            job = db.scalar(select(DataJob).where(DataJob.job_code == "manual_cn_index_weight_raw"))

    assert response.status_code == 202
    assert job is not None
    assert job.params == {
        "start": "2026-05-01",
        "end": "2026-05-31",
        "index_code": "000300.SH",
    }
    assert job.lineage["provider_api"] == "index_weight"


def test_list_data_job_workbench_returns_summary_and_total() -> None:
    checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-job-workbench@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)
            db.add_all(
                [
                    DataJob(
                        job_code="manual_failed_cn_daily_bar_sync",
                        provider_code="tushare",
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        symbols=["600000.SH"],
                        job_type="manual_sync",
                        status="failed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 2, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=1,
                        error_message="上游接口返回空结果。",
                        params={"trade_date": "2026-05-16"},
                        lineage={"source": "tushare.daily"},
                    ),
                    DataJob(
                        job_code="manual_queued_cn_fund_nav_sync",
                        provider_code="tushare",
                        dataset="cn_fund_nav",
                        market="CN",
                        symbols=[],
                        job_type="manual_sync",
                        status="queued",
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=0,
                        params={},
                        lineage={"created_by": "user-1"},
                    ),
                    DataJob(
                        job_code="manual_running_cn_trade_calendar_sync",
                        provider_code="akshare",
                        dataset="cn_a_trade_calendar",
                        market="CN_A",
                        symbols=[],
                        job_type="manual_sync",
                        status="running",
                        started_at=datetime(2026, 5, 17, 9, 3, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=0,
                        params={"start": "2026-05-16", "end": "2026-05-17"},
                        lineage={"source": "akshare.calendar"},
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/data/jobs/workbench",
            headers=auth_headers(tokens),
            params={"limit": 2, "offset": 0},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 4
    assert payload["limit"] == 2
    assert payload["offset"] == 0
    assert len(payload["items"]) == 2
    assert payload["summary"] == {
        "running_count": 1,
        "failed_count": 1,
        "queued_count": 1,
        "completed_count": 1,
        "latest_success_at": "2026-05-17T09:01:00",
    }


def test_list_data_job_workbench_applies_filters_and_search() -> None:
    checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-job-workbench-filter@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)
            db.add_all(
                [
                    DataProviderRecord(
                        code="akshare",
                        name="AKShare",
                        provider_type="public",
                        config={},
                        is_active=True,
                    ),
                    DataJob(
                        job_code="manual_failed_cn_daily_bar_sync",
                        provider_code="tushare",
                        dataset="cn_a_daily_bars",
                        market="CN_A",
                        symbols=["600000.SH"],
                        job_type="manual_sync",
                        status="failed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 2, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=1,
                        error_message="上游接口返回空结果。",
                        params={"trade_date": "2026-05-16"},
                        lineage={"source": "tushare.daily"},
                    ),
                    DataJob(
                        job_code="manual_failed_cn_trade_calendar_sync",
                        provider_code="akshare",
                        dataset="cn_a_trade_calendar",
                        market="CN_A",
                        symbols=[],
                        job_type="manual_sync",
                        status="failed",
                        started_at=checked_at,
                        finished_at=datetime(2026, 5, 17, 9, 4, tzinfo=UTC),
                        records_fetched=0,
                        records_inserted=0,
                        records_updated=0,
                        records_failed=1,
                        error_message="交易日历接口超时。",
                        params={"start": "2026-05-16", "end": "2026-05-17"},
                        lineage={"source": "akshare.calendar"},
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/data/jobs/workbench",
            headers=auth_headers(tokens),
            params={
                "dataset": "cn_a_daily_bars",
                "provider_code": "tushare",
                "status_filter": "failed",
                "job_type": "manual_sync",
                "search": "空结果",
                "limit": 50,
                "offset": 0,
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["summary"]["failed_count"] == 1
    assert payload["summary"]["completed_count"] == 0
    assert payload["items"][0]["job_code"] == "manual_failed_cn_daily_bar_sync"
    assert payload["items"][0]["error_message"] == "上游接口返回空结果。"


def test_ashare_bootstrap_status_reports_token_and_ordered_steps() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-bootstrap-status@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"markets": ["CN_A"]},
                    is_active=True,
                )
            )
            db.commit()

        response = client.get(
            "/api/v1/data/bootstrap/ashare",
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider_code"] == "tushare"
    assert payload["tushare_token_configured"] is False
    assert payload["provider_ready"] is False
    assert payload["steps"][0]["status"] == "blocked"
    assert payload["steps"][0]["message"] == "TUSHARE_TOKEN 未配置。"
    assert [step["step_code"] for step in payload["steps"]] == [
        "provider_check",
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    ]


def test_run_ashare_bootstrap_executes_ordered_steps() -> None:
    from app.api.v1.data import (
        TushareRuntimeConfig,
        get_ashare_dataset_provider,
        get_daily_bar_provider,
        get_tushare_runtime_config,
    )
    from app.datahub.providers.common import (
        NormalizedAdjustmentFactor,
        NormalizedDailyBar,
        NormalizedFinanceBasic,
        NormalizedInstrument,
        NormalizedTradeCalendar,
    )

    calls: list[str] = []

    class FakeBootstrapProvider:
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            calls.append("cn_a_instruments")
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600000.SH",
                    exchange="SSE",
                    name="浦发银行",
                    instrument_type="stock",
                    listing_status="listed",
                    list_date=date(1999, 11, 10),
                    lot_size=100,
                    tick_size="0.01",
                    lineage={"provider": "tushare", "dataset": "cn_a_instruments"},
                )
            ]

        async def fetch_trade_calendar(
            self,
            *,
            start: date,
            end: date,
        ) -> list[NormalizedTradeCalendar]:
            calls.append("cn_a_trade_calendar")
            return [
                NormalizedTradeCalendar(
                    market="CN_A",
                    exchange="SSE",
                    trade_date=start,
                    is_open=True,
                    previous_trade_date=None,
                    lineage={"provider": "tushare", "dataset": "cn_a_trade_calendar"},
                )
            ]

        async def fetch_daily_bars(
            self,
            *,
            symbols: list[str],
            start: date,
            end: date,
        ) -> list[NormalizedDailyBar]:
            calls.append("cn_a_daily_bars")
            return [
                NormalizedDailyBar(
                    market="CN_A",
                    symbol=symbols[0],
                    trade_date=start,
                    open=Decimal("10.00"),
                    high=Decimal("10.60"),
                    low=Decimal("9.90"),
                    close=Decimal("10.50"),
                    volume=1_200_000,
                    amount=Decimal("12345678.90"),
                    lineage={"provider": "tushare", "dataset": "cn_a_daily_bars"},
                )
            ]

        async def fetch_adj_factors(
            self,
            *,
            symbols: list[str],
            start: date,
            end: date,
        ):
            calls.append("cn_a_adj_factors")
            return [
                NormalizedAdjustmentFactor(
                    market="CN_A",
                    symbol=symbols[0],
                    trade_date=start,
                    adj_factor=Decimal("1.2345"),
                    lineage={"provider": "tushare", "dataset": "cn_a_adj_factors"},
                )
            ]

        async def fetch_finance_basic(
            self,
            *,
            symbols: list[str],
        ) -> list[NormalizedFinanceBasic]:
            calls.append("cn_a_finance_basic")
            return [
                NormalizedFinanceBasic(
                    market="CN_A",
                    symbol=symbols[0],
                    period_end=date(2026, 3, 31),
                    announcement_date=date(2026, 4, 30),
                    eps=Decimal("0.42"),
                    bps=Decimal("12.34"),
                    roe=Decimal("3.21"),
                    roa=Decimal("1.23"),
                    gross_profit_margin=Decimal("35.10"),
                    net_profit_margin=Decimal("20.50"),
                    debt_to_assets=Decimal("64.50"),
                    lineage={"provider": "tushare", "dataset": "cn_a_finance_basic"},
                )
            ]

    fake_provider = FakeBootstrapProvider()
    with build_api_client() as (client, session_local):
        app.dependency_overrides[get_daily_bar_provider] = lambda: fake_provider
        app.dependency_overrides[get_ashare_dataset_provider] = lambda: fake_provider
        app.dependency_overrides[get_tushare_runtime_config] = lambda: TushareRuntimeConfig(
            token_configured=True,
            base_url="https://api.tushare.pro",
        )
        tokens = register_user(client, "data-bootstrap-run@example.com")

        response = client.post(
            "/api/v1/data/bootstrap/ashare/run",
            headers=auth_headers(tokens),
            json={
                "symbols": ["600000.SH"],
                "start": "2026-05-14",
                "end": "2026-05-14",
            },
        )

        with session_local() as db:
            jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at)))

    assert response.status_code == 200
    payload = response.json()
    assert payload["provider_health"]["status"] == "OK"
    assert [step["status"] for step in payload["steps"]] == [
        "completed",
        "completed",
        "completed",
        "completed",
        "completed",
        "completed",
    ]
    assert calls == [
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    ]
    assert [job.dataset for job in jobs] == [
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    ]


def test_run_ashare_bootstrap_uses_saved_tushare_config(monkeypatch) -> None:
    from app.api.v1 import data as data_api
    from app.core.config import Settings
    from app.datahub import registry
    from app.datahub.providers.common import (
        NormalizedAdjustmentFactor,
        NormalizedDailyBar,
        NormalizedFinanceBasic,
        NormalizedInstrument,
        NormalizedTradeCalendar,
    )
    from app.datahub.providers.tushare_provider import TushareProvider

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.setattr(data_api, "get_settings", lambda: Settings(tushare_token=None))
    monkeypatch.setattr(registry, "get_settings", lambda: Settings(tushare_token=None))

    async def fake_fetch_instruments(self: TushareProvider) -> list[NormalizedInstrument]:
        assert self.token == "dynamic-token"
        return [
            NormalizedInstrument(
                market="CN_A",
                symbol="600000.SH",
                exchange="SSE",
                name="浦发银行",
                instrument_type="stock",
                listing_status="listed",
                list_date=date(1999, 11, 10),
                lot_size=100,
                tick_size="0.01",
                lineage={"provider": "tushare", "dataset": "cn_a_instruments"},
            )
        ]

    async def fake_fetch_trade_calendar(
        self: TushareProvider,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradeCalendar]:
        assert self.token == "dynamic-token"
        return [
            NormalizedTradeCalendar(
                market="CN_A",
                exchange="SSE",
                trade_date=start,
                is_open=True,
                previous_trade_date=None,
                lineage={"provider": "tushare", "dataset": "cn_a_trade_calendar"},
            )
        ]

    async def fake_fetch_daily_bars(
        self: TushareProvider,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedDailyBar]:
        assert self.token == "dynamic-token"
        return [
            NormalizedDailyBar(
                market="CN_A",
                symbol=symbols[0],
                trade_date=start,
                open=Decimal("10.00"),
                high=Decimal("10.60"),
                low=Decimal("9.90"),
                close=Decimal("10.50"),
                volume=1_200_000,
                amount=Decimal("12345678.90"),
                lineage={"provider": "tushare", "dataset": "cn_a_daily_bars"},
            )
        ]

    async def fake_fetch_adj_factors(
        self: TushareProvider,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedAdjustmentFactor]:
        assert self.token == "dynamic-token"
        return [
            NormalizedAdjustmentFactor(
                market="CN_A",
                symbol=symbols[0],
                trade_date=start,
                adj_factor=Decimal("1.2345"),
                lineage={"provider": "tushare", "dataset": "cn_a_adj_factors"},
            )
        ]

    async def fake_fetch_finance_basic(
        self: TushareProvider,
        *,
        symbols: list[str],
    ) -> list[NormalizedFinanceBasic]:
        assert self.token == "dynamic-token"
        return [
            NormalizedFinanceBasic(
                market="CN_A",
                symbol=symbols[0],
                period_end=date(2026, 3, 31),
                announcement_date=date(2026, 4, 30),
                eps=Decimal("0.42"),
                bps=Decimal("12.34"),
                roe=Decimal("3.21"),
                roa=Decimal("1.23"),
                gross_profit_margin=Decimal("35.10"),
                net_profit_margin=Decimal("20.50"),
                debt_to_assets=Decimal("64.50"),
                lineage={"provider": "tushare", "dataset": "cn_a_finance_basic"},
            )
        ]

    monkeypatch.setattr(TushareProvider, "fetch_instruments", fake_fetch_instruments)
    monkeypatch.setattr(TushareProvider, "fetch_trade_calendar", fake_fetch_trade_calendar)
    monkeypatch.setattr(TushareProvider, "fetch_daily_bars", fake_fetch_daily_bars)
    monkeypatch.setattr(TushareProvider, "fetch_adj_factors", fake_fetch_adj_factors)
    monkeypatch.setattr(TushareProvider, "fetch_finance_basic", fake_fetch_finance_basic)

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-bootstrap-dynamic-token@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"api_token": "dynamic-token", "markets": ["CN_A"]},
                    is_active=True,
                )
            )
            db.commit()

        status_response = client.get("/api/v1/data/bootstrap/ashare", headers=auth_headers(tokens))
        run_response = client.post(
            "/api/v1/data/bootstrap/ashare/run",
            headers=auth_headers(tokens),
            json={
                "symbols": ["600000.SH"],
                "start": "2026-05-14",
                "end": "2026-05-14",
            },
        )

    assert status_response.status_code == 200
    assert status_response.json()["tushare_token_configured"] is True
    assert status_response.json()["provider_ready"] is True
    assert run_response.status_code == 200
    assert [step["status"] for step in run_response.json()["steps"]] == [
        "completed",
        "completed",
        "completed",
        "completed",
        "completed",
        "completed",
    ]


def test_run_data_job_executes_cn_a_daily_bars_immediately() -> None:
    from app.api.v1.data import get_daily_bar_provider
    from app.datahub.providers.common import NormalizedDailyBar

    class FakeDailyBarProvider:
        async def fetch_daily_bars(
            self,
            *,
            symbols: list[str],
            start: date,
            end: date,
        ) -> list[NormalizedDailyBar]:
            assert symbols == ["600000.SH"]
            assert start == date(2026, 5, 14)
            assert end == date(2026, 5, 14)
            return [
                NormalizedDailyBar(
                    market="CN_A",
                    symbol="600000.SH",
                    trade_date=date(2026, 5, 14),
                    open=Decimal("10.00"),
                    high=Decimal("10.60"),
                    low=Decimal("9.90"),
                    close=Decimal("10.50"),
                    volume=1_200_000,
                    amount=Decimal("12345678.90"),
                    lineage={"provider": "tushare", "dataset": "cn_a_daily_bars"},
                )
            ]

    with build_api_client() as (client, session_local):
        app.dependency_overrides[get_daily_bar_provider] = lambda: FakeDailyBarProvider()
        tokens = register_user(client, "data-job-execute@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"markets": ["CN_A"]},
                    is_active=True,
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_cn_daily_bar_sync",
                "provider_code": "tushare",
                "dataset": "cn_a_daily_bars",
                "market": "CN_A",
                "symbols": ["600000.SH"],
                "job_type": "manual_sync",
                "execute_now": True,
                "params": {
                    "start": "2026-05-14",
                    "end": "2026-05-14",
                },
            },
        )

        with session_local() as db:
            bar = db.scalar(select(DailyBarRecord).where(DailyBarRecord.symbol == "600000.SH"))
            lineage = db.scalar(select(DataLineageEvent))

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["records_fetched"] == 1
    assert payload["records_inserted"] == 1
    assert bar is not None
    assert bar.close == Decimal("10.5000")
    assert lineage is not None
    assert lineage.target_table == "daily_bars"


def test_run_data_job_executes_cn_a_instruments_immediately() -> None:
    from app.api.v1.data import get_ashare_dataset_provider
    from app.datahub.providers.common import NormalizedInstrument
    from app.models import Instrument, Market

    class FakeAshareProvider:
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600000.SH",
                    exchange="SSE",
                    name="浦发银行",
                    instrument_type="stock",
                    listing_status="listed",
                    list_date=date(1999, 11, 10),
                    lot_size=100,
                    tick_size="0.01",
                    lineage={"provider": "tushare", "dataset": "cn_a_instruments"},
                )
            ]

    with build_api_client() as (client, session_local):
        app.dependency_overrides[get_ashare_dataset_provider] = lambda: FakeAshareProvider()
        tokens = register_user(client, "data-job-instruments@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"markets": ["CN_A"]},
                    is_active=True,
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_cn_a_instrument_sync",
                "provider_code": "tushare",
                "dataset": "cn_a_instruments",
                "market": "CN_A",
                "job_type": "manual_sync",
                "execute_now": True,
            },
        )

        with session_local() as db:
            market = db.scalar(select(Market).where(Market.code == "CN_A"))
            instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SH"))
            lineage = db.scalar(
                select(DataLineageEvent).where(DataLineageEvent.target_table == "instruments")
            )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["dataset"] == "cn_a_instruments"
    assert payload["records_inserted"] == 1
    assert market is not None
    assert instrument is not None
    assert instrument.market_id == market.id
    assert lineage is not None
    assert lineage.target_ref["symbol"] == "600000.SH"


def test_run_data_job_executes_akshare_cn_a_instruments_immediately(monkeypatch) -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider
    from app.datahub.providers.common import NormalizedInstrument
    from app.models import Instrument

    async def fake_fetch_instruments(self: AKShareProvider) -> list[NormalizedInstrument]:
        return [
            NormalizedInstrument(
                market="CN_A",
                symbol="600000.SH",
                exchange="SSE",
                name="浦发银行",
                instrument_type="stock",
                listing_status="listed",
                list_date=date(1999, 11, 10),
                lot_size=100,
                tick_size="0.01",
                lineage={"provider": "akshare", "dataset": "cn_a_instruments"},
            )
        ]

    monkeypatch.setattr(AKShareProvider, "fetch_instruments", fake_fetch_instruments)

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-job-akshare-instruments@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="akshare",
                    name="AKShare",
                    provider_type="public",
                    config={},
                    is_active=True,
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_akshare_cn_a_instrument_sync",
                "provider_code": "akshare",
                "dataset": "cn_a_instruments",
                "market": "CN_A",
                "job_type": "manual_sync",
                "execute_now": True,
            },
        )

        with session_local() as db:
            instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SH"))
            lineage = db.scalar(
                select(DataLineageEvent).where(DataLineageEvent.source_provider == "akshare")
            )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["provider_code"] == "akshare"
    assert payload["records_inserted"] == 1
    assert instrument is not None
    assert lineage is not None
    assert lineage.target_table == "instruments"


def test_run_data_job_uses_saved_tushare_config_for_immediate_sync(monkeypatch) -> None:
    from app.core.config import Settings
    from app.datahub import registry
    from app.datahub.providers.common import NormalizedDailyBar
    from app.datahub.providers.tushare_provider import TushareProvider

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.setattr(registry, "get_settings", lambda: Settings(tushare_token=None))

    async def fake_fetch_daily_bars(
        self: TushareProvider,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedDailyBar]:
        assert self.token == "dynamic-token"
        assert symbols == ["600000.SH"]
        return [
            NormalizedDailyBar(
                market="CN_A",
                symbol="600000.SH",
                trade_date=start,
                open=Decimal("10.00"),
                high=Decimal("10.60"),
                low=Decimal("9.90"),
                close=Decimal("10.50"),
                volume=1_200_000,
                amount=Decimal("12345678.90"),
                lineage={"provider": "tushare", "dataset": "cn_a_daily_bars"},
            )
        ]

    monkeypatch.setattr(TushareProvider, "fetch_daily_bars", fake_fetch_daily_bars)

    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-job-dynamic-token@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"api_token": "dynamic-token", "markets": ["CN_A"]},
                    is_active=True,
                )
            )
            db.commit()

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_cn_daily_bar_sync",
                "provider_code": "tushare",
                "dataset": "cn_a_daily_bars",
                "market": "CN_A",
                "symbols": ["600000.SH"],
                "job_type": "manual_sync",
                "execute_now": True,
                "params": {
                    "start": "2026-05-14",
                    "end": "2026-05-14",
                },
            },
        )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["records_fetched"] == 1


def test_run_data_job_executes_remaining_tushare_ashare_datasets_immediately() -> None:
    from app.api.v1.data import get_ashare_dataset_provider
    from app.datahub.providers.common import (
        NormalizedAdjustmentFactor,
        NormalizedFinanceBasic,
        NormalizedTradeCalendar,
    )

    class FakeAshareProvider:
        async def fetch_instruments(self):
            raise AssertionError("本测试不应同步证券主数据。")

        async def fetch_trade_calendar(
            self,
            *,
            start: date,
            end: date,
        ) -> list[NormalizedTradeCalendar]:
            assert start == date(2026, 5, 14)
            assert end == date(2026, 5, 15)
            return [
                NormalizedTradeCalendar(
                    market="CN_A",
                    exchange="SSE",
                    trade_date=start,
                    is_open=True,
                    previous_trade_date=date(2026, 5, 13),
                    lineage={"provider": "tushare", "dataset": "cn_a_trade_calendar"},
                )
            ]

        async def fetch_adj_factors(
            self,
            *,
            symbols: list[str],
            start: date,
            end: date,
        ) -> list[NormalizedAdjustmentFactor]:
            assert symbols == ["600000.SH"]
            assert start == date(2026, 5, 14)
            assert end == date(2026, 5, 15)
            return [
                NormalizedAdjustmentFactor(
                    market="CN_A",
                    symbol="600000.SH",
                    trade_date=start,
                    adj_factor=Decimal("1.2345"),
                    lineage={"provider": "tushare", "dataset": "cn_a_adj_factors"},
                )
            ]

        async def fetch_finance_basic(
            self,
            *,
            symbols: list[str],
        ) -> list[NormalizedFinanceBasic]:
            assert symbols == ["600000.SH"]
            return [
                NormalizedFinanceBasic(
                    market="CN_A",
                    symbol="600000.SH",
                    period_end=date(2026, 3, 31),
                    announcement_date=date(2026, 4, 30),
                    eps=Decimal("0.42"),
                    bps=Decimal("12.34"),
                    roe=Decimal("3.21"),
                    roa=Decimal("1.23"),
                    gross_profit_margin=Decimal("35.10"),
                    net_profit_margin=Decimal("20.50"),
                    debt_to_assets=Decimal("64.50"),
                    lineage={"provider": "tushare", "dataset": "cn_a_finance_basic"},
                )
            ]

    fake_provider = FakeAshareProvider()
    with build_api_client() as (client, session_local):
        app.dependency_overrides[get_ashare_dataset_provider] = lambda: fake_provider
        tokens = register_user(client, "data-job-remaining-datasets@example.com")
        with session_local() as db:
            db.add(
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="primary",
                    config={"markets": ["CN_A"]},
                    is_active=True,
                )
            )
            db.commit()

        requests = [
            {
                "job_code": "manual_cn_a_trade_calendar_sync",
                "dataset": "cn_a_trade_calendar",
                "symbols": [],
                "params": {"start": "2026-05-14", "end": "2026-05-15"},
            },
            {
                "job_code": "manual_cn_a_adj_factors_sync",
                "dataset": "cn_a_adj_factors",
                "symbols": ["600000.SH"],
                "params": {"start": "2026-05-14", "end": "2026-05-15"},
            },
            {
                "job_code": "manual_cn_a_finance_basic_sync",
                "dataset": "cn_a_finance_basic",
                "symbols": ["600000.SH"],
                "params": {},
            },
        ]
        responses = [
            client.post(
                "/api/v1/data/jobs/run",
                headers=auth_headers(tokens),
                json={
                    "provider_code": "tushare",
                    "market": "CN_A",
                    "job_type": "manual_sync",
                    "execute_now": True,
                    **request_payload,
                },
            )
            for request_payload in requests
        ]

        with session_local() as db:
            calendar = db.scalar(
                select(MarketCalendar).where(MarketCalendar.trade_date == date(2026, 5, 14))
            )
            factor = db.scalar(select(AdjustmentFactorRecord))
            finance = db.scalar(select(FinanceBasicRecord))
            lineage_events = list(
                db.scalars(select(DataLineageEvent).order_by(DataLineageEvent.target_table))
            )

    assert [response.status_code for response in responses] == [202, 202, 202]
    assert [response.json()["status"] for response in responses] == [
        "completed",
        "completed",
        "completed",
    ]
    assert calendar is not None
    assert calendar.is_open is True
    assert factor is not None
    assert factor.adj_factor == Decimal("1.23450000")
    assert finance is not None
    assert finance.eps == Decimal("0.420000")
    assert {event.target_table for event in lineage_events} >= {
        "adjustment_factors",
        "finance_basic",
        "market_calendars",
    }


def test_create_data_job_rejects_unknown_provider() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "data-job-invalid@example.com")

        response = client.post(
            "/api/v1/data/jobs/run",
            headers=auth_headers(tokens),
            json={
                "job_code": "manual_unknown_sync",
                "provider_code": "unknown",
                "dataset": "cn_a_daily_bars",
                "job_type": "manual_sync",
            },
        )

    assert response.status_code == 404


def test_list_quality_issues_and_resolve_issue() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-quality@example.com")
        with session_local() as db:
            issue_id = seed_datahub_fixture(db)

        list_response = client.get(
            "/api/v1/data/quality/issues",
            headers=auth_headers(tokens),
            params={"status_filter": "OPEN"},
        )
        resolve_response = client.post(
            f"/api/v1/data/quality/issues/{issue_id}/resolve",
            headers=auth_headers(tokens),
        )

    assert list_response.status_code == 200
    assert list_response.json()[0]["issue_type"] == "STALE_DATA"
    assert resolve_response.status_code == 200
    resolved = resolve_response.json()
    assert resolved["status"] == "RESOLVED"
    assert resolved["resolved_at"] is not None


def test_list_data_lineage() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-lineage@example.com")
        with session_local() as db:
            seed_datahub_fixture(db)

        response = client.get("/api/v1/data/lineage", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert payload[0]["source_provider"] == "tushare"
    assert payload[0]["target_table"] == "daily_bars"


def test_list_data_item_records_filters_by_provider_and_key() -> None:
    with build_api_client() as (client, session_local):
        tokens = register_user(client, "data-item-records@example.com")
        with session_local() as db:
            db.add_all(
                [
                    DataItemRecord(
                        data_item_code="cn_macro_indicators",
                        provider_code="tushare",
                        record_key={"indicator_code": "cn_cpi", "period": "2026-04"},
                        key_hash="sha256:cpi-key",
                        values={"nt_yoy": 2.3},
                        lineage={"provider_api": "cn_cpi"},
                        source_hash="sha256:cpi-source",
                        observed_at=datetime(2026, 5, 31, 9, 0, tzinfo=UTC),
                    ),
                    DataItemRecord(
                        data_item_code="cn_macro_indicators",
                        provider_code="akshare",
                        record_key={"indicator_code": "macro_china_pmi", "period": "2026-04"},
                        key_hash="sha256:pmi-key",
                        values={"value": 50.4},
                        lineage={"provider_api": "macro_china_pmi"},
                        source_hash="sha256:pmi-source",
                        observed_at=datetime(2026, 5, 31, 10, 0, tzinfo=UTC),
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/data/items/cn_macro_indicators/records",
            params={
                "provider_code": "akshare",
                "key": "indicator_code=macro_china_pmi",
            },
            headers=auth_headers(tokens),
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["limit"] == 100
    assert payload["offset"] == 0
    assert payload["items"][0]["data_item_code"] == "cn_macro_indicators"
    assert payload["items"][0]["provider_code"] == "akshare"
    assert payload["items"][0]["record_key"] == {
        "indicator_code": "macro_china_pmi",
        "period": "2026-04",
    }
    assert payload["items"][0]["values"] == {"value": 50.4}
    assert payload["items"][0]["lineage"]["provider_api"] == "macro_china_pmi"


def test_list_data_item_records_rejects_invalid_key_filter() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "data-item-records-key@example.com")

        response = client.get(
            "/api/v1/data/items/cn_macro_indicators/records",
            params={"key": "indicator_code"},
            headers=auth_headers(tokens),
        )

    assert response.status_code == 422
    assert response.json()["detail"] == "key 参数格式应为 field=value。"
