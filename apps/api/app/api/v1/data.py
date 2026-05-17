from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
    AshareDatasetJobRequest,
    AshareDatasetJobResult,
    run_ashare_dataset_job,
)
from app.datahub.jobs.daily_bars import (
    DailyBarDataJobRequest,
    DailyBarDataJobResult,
    DailyBarFetcher,
    run_daily_bar_data_job,
)
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import run_provider_health_check
from app.db.session import get_db
from app.models import (
    DataJob,
    DataLineageEvent,
    DataProviderHealth,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    User,
)
from app.schemas.datahub import (
    AshareBootstrapRunRead,
    AshareBootstrapRunRequest,
    AshareBootstrapStatusRead,
    AshareBootstrapStepRead,
    DataDatasetCatalogItemRead,
    DataJobRead,
    DataJobRunRequest,
    DataLineageEventRead,
    DataOverviewDatasetRead,
    DataOverviewRead,
    DataOverviewSummaryRead,
    DataProviderCatalogFieldRead,
    DataProviderCatalogItemRead,
    DataProviderCatalogRead,
    DataProviderConfigUpdate,
    DataProviderHealthRead,
    DataProviderWithHealthRead,
    DataQualityIssueRead,
    DataSourceSelectionBulkRead,
    DataSourceSelectionBulkUpdate,
    DataSourceSelectionRead,
)

router = APIRouter(prefix="/data", tags=["data"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=500)]


@dataclass(frozen=True)
class TushareRuntimeConfig:
    token_configured: bool
    base_url: str


BOOTSTRAP_STEPS = [
    ("provider_check", "Provider 检查", None),
    ("cn_a_instruments", "A 股证券主数据", "cn_a_instruments"),
    ("cn_a_trade_calendar", "A 股交易日历", "cn_a_trade_calendar"),
    ("cn_a_daily_bars", "A 股日 K", "cn_a_daily_bars"),
    ("cn_a_adj_factors", "A 股复权因子", "cn_a_adj_factors"),
    ("cn_a_finance_basic", "A 股基础财务", "cn_a_finance_basic"),
]

DATASET_CATALOG = [
    DataDatasetCatalogItemRead(
        code="cn_a_instruments",
        name="A 股证券信息",
        market="CN_A",
        category="基础资料",
        description="A 股股票、上市状态、交易所和交易单位等主数据。",
        recommended_providers=["tushare", "akshare", "baostock"],
    ),
    DataDatasetCatalogItemRead(
        code="cn_a_trade_calendar",
        name="A 股交易日历",
        market="CN_A",
        category="基础资料",
        description="沪深北交易日、休市日和前后交易日信息。",
        recommended_providers=["tushare", "akshare"],
    ),
    DataDatasetCatalogItemRead(
        code="cn_a_daily_bars",
        name="A 股日 K 数据",
        market="CN_A",
        category="行情",
        description="A 股前复权/不复权日线行情，用于中低频策略和复盘。",
        recommended_providers=["tushare", "akshare", "baostock", "eastmoney", "sina_finance"],
    ),
    DataDatasetCatalogItemRead(
        code="cn_a_adj_factors",
        name="A 股复权因子",
        market="CN_A",
        category="行情",
        description="A 股复权因子和价格校正数据。",
        recommended_providers=["tushare", "akshare"],
    ),
    DataDatasetCatalogItemRead(
        code="cn_a_finance_basic",
        name="A 股基础财务",
        market="CN_A",
        category="财务",
        description="每股收益、净资产收益率、利润率和资产负债率等基础财务指标。",
        recommended_providers=["tushare", "akshare"],
    ),
    DataDatasetCatalogItemRead(
        code="cn_fund_nav",
        name="国内基金净值",
        market="CN",
        category="基金",
        description="公募基金净值、份额和基础信息。",
        recommended_providers=["akshare", "eastmoney", "tushare"],
    ),
    DataDatasetCatalogItemRead(
        code="cn_bond_rates",
        name="国内利率与债券",
        market="CN",
        category="利率",
        description="国债收益率、Shibor、LPR 和债券行情。",
        recommended_providers=["tushare", "akshare"],
    ),
    DataDatasetCatalogItemRead(
        code="hk_daily_bars",
        name="港股日 K 数据",
        market="HK",
        category="行情",
        description="港股股票和指数日线行情。",
        recommended_providers=["tushare", "akshare", "yahoo_finance", "eodhd"],
    ),
    DataDatasetCatalogItemRead(
        code="us_daily_bars",
        name="美股日 K 数据",
        market="US",
        category="行情",
        description="美股股票、ETF 和指数日线行情。",
        recommended_providers=["yahoo_finance", "alpha_vantage", "eodhd", "stooq", "polygon"],
    ),
    DataDatasetCatalogItemRead(
        code="global_fx_rates",
        name="外汇行情",
        market=None,
        category="外汇",
        description="主要汇率和跨市场折算数据。",
        recommended_providers=["alpha_vantage", "eodhd", "stooq", "yahoo_finance"],
    ),
    DataDatasetCatalogItemRead(
        code="global_macro",
        name="国际宏观",
        market=None,
        category="宏观",
        description="海外利率、通胀、就业和经济指标。",
        recommended_providers=["fred", "alpha_vantage", "tushare"],
    ),
    DataDatasetCatalogItemRead(
        code="announcements",
        name="公告与披露",
        market=None,
        category="资讯",
        description="上市公司公告、定期报告和监管披露。",
        recommended_providers=["cninfo", "eastmoney", "tushare", "eodhd"],
    ),
]


def config_field(
    key: str,
    label: str,
    field_type: str,
    *,
    required: bool = False,
    secret: bool = False,
    default: object | None = None,
    description: str | None = None,
) -> DataProviderCatalogFieldRead:
    return DataProviderCatalogFieldRead(
        key=key,
        label=label,
        field_type=field_type,
        required=required,
        secret=secret,
        default=default,
        description=description,
    )


PROVIDER_CATALOG = [
    DataProviderCatalogItemRead(
        code="tushare",
        name="TuShare Pro",
        provider_type="primary",
        region="CN",
        homepage="https://tushare.pro",
        auth_type="token",
        description=(
            "国内量化常用数据平台，通过 tushare Python SDK 接入 A 股、基金、"
            "债券和宏观数据。"
        ),
        supported_datasets=[
            "cn_a_instruments",
            "cn_a_trade_calendar",
            "cn_a_daily_bars",
            "cn_a_adj_factors",
            "cn_a_finance_basic",
            "cn_fund_nav",
            "cn_bond_rates",
            "hk_daily_bars",
            "global_macro",
            "announcements",
        ],
        config_schema=[
            config_field(
                "api_token_env",
                "Token 环境变量",
                "env",
                required=True,
                secret=True,
                default="TUSHARE_TOKEN",
            ),
            config_field("python_package", "Python SDK 包名", "text", default="tushare"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=30),
            config_field("markets", "启用市场", "string_list", default=["CN_A"]),
        ],
    ),
    DataProviderCatalogItemRead(
        code="akshare",
        name="AKShare",
        provider_type="public",
        region="CN",
        homepage="https://akshare.akfamily.xyz",
        auth_type="none",
        description="开源财经数据接口库，整合公开数据源，适合作为国内数据补充与交叉校验来源。",
        supported_datasets=[
            "cn_a_instruments",
            "cn_a_trade_calendar",
            "cn_a_daily_bars",
            "cn_a_adj_factors",
            "cn_a_finance_basic",
            "cn_fund_nav",
            "cn_bond_rates",
            "hk_daily_bars",
        ],
        config_schema=[
            config_field("python_package", "Python 包名", "text", default="akshare"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=30),
            config_field("rate_limit_per_minute", "每分钟请求上限", "number", default=60),
        ],
        notes="公开源接口可能随上游网页变化，建议作为补充或备用源。",
    ),
    DataProviderCatalogItemRead(
        code="baostock",
        name="BaoStock",
        provider_type="public",
        region="CN",
        homepage="http://baostock.com",
        auth_type="none",
        description="A 股历史行情、指数、财务和复权数据源，适合本地研究和交叉校验。",
        supported_datasets=["cn_a_instruments", "cn_a_daily_bars"],
        config_schema=[
            config_field("timeout_seconds", "请求超时秒数", "number", default=30),
            config_field("adjust_flag", "复权方式", "text", default="前复权"),
        ],
    ),
    DataProviderCatalogItemRead(
        code="eastmoney",
        name="东方财富",
        provider_type="public",
        region="CN",
        homepage="https://www.eastmoney.com",
        auth_type="none",
        description="国内主流行情、基金、公告和板块数据来源，适合实时观察和补充校验。",
        supported_datasets=["cn_a_daily_bars", "cn_fund_nav", "announcements"],
        config_schema=[
            config_field("base_url", "接口地址", "url", default="https://push2.eastmoney.com"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=20),
        ],
    ),
    DataProviderCatalogItemRead(
        code="sina_finance",
        name="新浪财经",
        provider_type="public",
        region="CN",
        homepage="https://finance.sina.com.cn",
        auth_type="none",
        description="公开行情和分钟数据来源，适合首页公开市场概览和轻量实时观察。",
        supported_datasets=["cn_a_daily_bars", "global_fx_rates"],
        config_schema=[
            config_field("referer", "Referer", "url", default="https://finance.sina.com.cn"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=15),
        ],
    ),
    DataProviderCatalogItemRead(
        code="cninfo",
        name="巨潮资讯",
        provider_type="announcement",
        region="CN",
        homepage="https://www.cninfo.com.cn",
        auth_type="none",
        description="A 股公告、定期报告和监管披露来源。",
        supported_datasets=["announcements"],
        config_schema=[
            config_field("base_url", "接口地址", "url", default="https://www.cninfo.com.cn"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=30),
        ],
    ),
    DataProviderCatalogItemRead(
        code="yahoo_finance",
        name="Yahoo Finance",
        provider_type="global",
        region="GLOBAL",
        homepage="https://finance.yahoo.com",
        auth_type="none",
        description="国际股票、ETF、指数、外汇和加密行情的常见研究数据源。",
        supported_datasets=["hk_daily_bars", "us_daily_bars", "global_fx_rates"],
        config_schema=[
            config_field("base_url", "接口地址", "url", default="https://query1.finance.yahoo.com"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=20),
        ],
        notes="非正式稳定 API，生产使用需注意限流和服务条款。",
    ),
    DataProviderCatalogItemRead(
        code="alpha_vantage",
        name="Alpha Vantage",
        provider_type="global",
        region="GLOBAL",
        homepage="https://www.alphavantage.co",
        auth_type="api_key",
        description="国际股票、指数、外汇、商品、宏观和技术指标 API。",
        supported_datasets=["us_daily_bars", "global_fx_rates", "global_macro"],
        config_schema=[
            config_field(
                "api_key_env",
                "API Key 环境变量",
                "env",
                required=True,
                secret=True,
                default="ALPHA_VANTAGE_API_KEY",
            ),
            config_field("base_url", "接口地址", "url", default="https://www.alphavantage.co/query"),
            config_field("rate_limit_per_minute", "每分钟请求上限", "number", default=5),
        ],
    ),
    DataProviderCatalogItemRead(
        code="eodhd",
        name="EODHD",
        provider_type="global",
        region="GLOBAL",
        homepage="https://eodhd.com",
        auth_type="api_key",
        description="覆盖全球交易所的历史、实时、基本面、外汇、加密和新闻数据 API。",
        supported_datasets=["hk_daily_bars", "us_daily_bars", "global_fx_rates", "announcements"],
        config_schema=[
            config_field(
                "api_key_env",
                "API Key 环境变量",
                "env",
                required=True,
                secret=True,
                default="EODHD_API_KEY",
            ),
            config_field("base_url", "接口地址", "url", default="https://eodhd.com/api"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=30),
        ],
    ),
    DataProviderCatalogItemRead(
        code="stooq",
        name="Stooq",
        provider_type="global",
        region="GLOBAL",
        homepage="https://stooq.com",
        auth_type="none",
        description="国际股票、指数、外汇和宏观 CSV 数据源，适合作为轻量备用源。",
        supported_datasets=["us_daily_bars", "global_fx_rates"],
        config_schema=[
            config_field("base_url", "接口地址", "url", default="https://stooq.com/q/d/l/"),
            config_field("timeout_seconds", "请求超时秒数", "number", default=20),
        ],
    ),
    DataProviderCatalogItemRead(
        code="fred",
        name="FRED",
        provider_type="macro",
        region="US",
        homepage="https://fred.stlouisfed.org",
        auth_type="api_key",
        description="美联储经济数据库，适合利率、通胀、就业和宏观序列。",
        supported_datasets=["global_macro"],
        config_schema=[
            config_field(
                "api_key_env",
                "API Key 环境变量",
                "env",
                secret=True,
                default="FRED_API_KEY",
            ),
            config_field("base_url", "接口地址", "url", default="https://api.stlouisfed.org/fred"),
        ],
    ),
    DataProviderCatalogItemRead(
        code="polygon",
        name="Polygon.io",
        provider_type="global",
        region="US",
        homepage="https://polygon.io",
        auth_type="api_key",
        description="美股、期权、外汇和加密行情 API，适合需要更高实时性的数据链路。",
        supported_datasets=["us_daily_bars"],
        config_schema=[
            config_field(
                "api_key_env",
                "API Key 环境变量",
                "env",
                required=True,
                secret=True,
                default="POLYGON_API_KEY",
            ),
            config_field("base_url", "接口地址", "url", default="https://api.polygon.io"),
        ],
    ),
]

PROVIDER_CATALOG_BY_CODE = {provider.code: provider for provider in PROVIDER_CATALOG}
DATASET_CATALOG_BY_CODE = {dataset.code: dataset for dataset in DATASET_CATALOG}


def get_tushare_runtime_config() -> TushareRuntimeConfig:
    settings = get_settings()
    return TushareRuntimeConfig(
        token_configured=bool(settings.tushare_token),
        base_url=settings.tushare_base_url,
    )


def get_daily_bar_provider() -> DailyBarFetcher:
    return TushareProvider.from_settings(get_settings())


def get_ashare_dataset_provider() -> AshareDatasetFetcher:
    return TushareProvider.from_settings(get_settings())


def ensure_tushare_provider_record(db: Session) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    if provider is None:
        provider = DataProviderRecord(
            code="tushare",
            name="TuShare Pro",
            provider_type="primary",
            config={"markets": ["CN_A"]},
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider

    provider.name = "TuShare Pro"
    provider.provider_type = provider.provider_type or "primary"
    provider.config = {**(provider.config or {}), "markets": ["CN_A"]}
    provider.is_active = True
    db.flush()
    return provider


def upsert_tushare_health(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
) -> DataProviderHealth:
    now = datetime.now(UTC)
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    status_value = "OK" if runtime_config.token_configured else "DEGRADED"
    message = (
        "TuShare token 已配置。"
        if runtime_config.token_configured
        else "TUSHARE_TOKEN 未配置，无法执行真实 TuShare 同步。"
    )
    details = {
        "provider_type": "primary",
        "token_configured": runtime_config.token_configured,
        "base_url": runtime_config.base_url,
    }
    if health is None:
        health = DataProviderHealth(
            provider_code="tushare",
            status=status_value,
            message=message,
            checked_at=now,
            last_success_at=now if runtime_config.token_configured else None,
            last_failure_at=None if runtime_config.token_configured else now,
            failure_reason=None if runtime_config.token_configured else message,
            latency_ms=0,
            details=details,
        )
        db.add(health)
        db.flush()
        return health

    health.status = status_value
    health.message = message
    health.checked_at = now
    health.last_success_at = now if runtime_config.token_configured else health.last_success_at
    health.last_failure_at = None if runtime_config.token_configured else now
    health.failure_reason = None if runtime_config.token_configured else message
    health.latency_ms = 0
    health.details = details
    db.flush()
    return health


def default_config_from_catalog(code: str) -> dict[str, object]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return {}
    return {
        field.key: field.default
        for field in catalog_item.config_schema
        if field.default is not None
    }


def get_provider_display_defaults(code: str) -> tuple[str, str]:
    catalog_item = PROVIDER_CATALOG_BY_CODE.get(code)
    if catalog_item is None:
        return code, "custom"
    return catalog_item.name, catalog_item.provider_type


def ensure_provider_record_from_catalog(db: Session, code: str) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is not None:
        return provider

    name, provider_type = get_provider_display_defaults(code)
    provider = DataProviderRecord(
        code=code,
        name=name,
        provider_type=provider_type,
        config=default_config_from_catalog(code),
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def build_selection_read(
    selection: DataSourceSelection,
    provider_by_code: dict[str, DataProviderRecord],
) -> DataSourceSelectionRead:
    provider = provider_by_code.get(selection.provider_code)
    return DataSourceSelectionRead(
        id=selection.id,
        dataset=selection.dataset,
        market=selection.market,
        provider_code=selection.provider_code,
        provider_name=provider.name if provider else selection.provider_code,
        priority=selection.priority,
        is_enabled=selection.is_enabled,
        purpose=selection.purpose,
        config=selection.config,
        notes=selection.notes,
        updated_at=selection.updated_at,
    )


@router.get(
    "/provider-catalog",
    response_model=DataProviderCatalogRead,
    summary="查看可配置数据源目录",
    description="返回系统内置的数据源候选、配置字段和数据集目录。",
)
def get_provider_catalog(current_user: CurrentUser) -> DataProviderCatalogRead:
    return DataProviderCatalogRead(providers=PROVIDER_CATALOG, datasets=DATASET_CATALOG)


@router.get(
    "/overview",
    response_model=DataOverviewRead,
    summary="查看 DataHub 控制面概览",
    description="按数据集聚合数据源选择、最近任务、质量问题和当前状态。",
)
def get_data_overview(current_user: CurrentUser, db: DbSession) -> DataOverviewRead:
    providers = list(db.scalars(select(DataProviderRecord)).all())
    provider_by_code = {provider.code: provider for provider in providers}
    health_by_provider = {
        health.provider_code: health
        for health in db.scalars(select(DataProviderHealth)).all()
    }
    selections = list(
        db.scalars(
            select(DataSourceSelection).order_by(
                DataSourceSelection.dataset,
                DataSourceSelection.market,
                DataSourceSelection.priority,
            )
        )
    )
    jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at.desc())).all())
    open_issues = list(
        db.scalars(
            select(DataQualityIssue)
            .where(DataQualityIssue.status == "OPEN")
            .order_by(DataQualityIssue.created_at.desc())
        )
    )

    datasets = [
        build_overview_dataset(
            dataset,
            provider_by_code=provider_by_code,
            health_by_provider=health_by_provider,
            selections=selections,
            jobs=jobs,
            open_issues=open_issues,
        )
        for dataset in DATASET_CATALOG
    ]
    summary = DataOverviewSummaryRead(
        dataset_count=len(datasets),
        ready_dataset_count=sum(1 for dataset in datasets if dataset.status == "ready"),
        degraded_dataset_count=sum(1 for dataset in datasets if dataset.status == "degraded"),
        failed_dataset_count=sum(1 for dataset in datasets if dataset.status == "failed"),
        open_quality_issue_count=len(open_issues),
        running_job_count=sum(1 for job in jobs if job.status == "running"),
    )
    return DataOverviewRead(summary=summary, datasets=datasets)


def build_overview_dataset(
    dataset: DataDatasetCatalogItemRead,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> DataOverviewDatasetRead:
    dataset_selections = [
        selection
        for selection in selections
        if selection.dataset == dataset.code
        and (dataset.market is None or selection.market == dataset.market)
        and selection.is_enabled
    ]
    dataset_selections.sort(key=lambda selection: selection.priority)
    primary_selection = dataset_selections[0] if dataset_selections else None
    fallback_selections = dataset_selections[1:]
    latest_job = next((job for job in jobs if job.dataset == dataset.code), None)
    latest_success_job = next(
        (job for job in jobs if job.dataset == dataset.code and job.status == "completed"),
        None,
    )
    dataset_issues = [issue for issue in open_issues if issue.dataset == dataset.code]
    status, status_reason = resolve_dataset_status(
        primary_selection=primary_selection,
        primary_provider=(
            provider_by_code.get(primary_selection.provider_code)
            if primary_selection is not None
            else None
        ),
        primary_health=(
            health_by_provider.get(primary_selection.provider_code)
            if primary_selection is not None
            else None
        ),
        latest_job=latest_job,
        open_issues=dataset_issues,
    )

    return DataOverviewDatasetRead(
        code=dataset.code,
        name=dataset.name,
        market=dataset.market,
        category=dataset.category,
        status=status,
        status_reason=status_reason,
        primary_provider_code=primary_selection.provider_code if primary_selection else None,
        primary_provider_name=provider_name(
            provider_by_code,
            primary_selection.provider_code if primary_selection else None,
        ),
        fallback_provider_codes=[selection.provider_code for selection in fallback_selections],
        fallback_provider_names=[
            provider_name(provider_by_code, selection.provider_code) or selection.provider_code
            for selection in fallback_selections
        ],
        latest_job=DataJobRead.model_validate(latest_job) if latest_job else None,
        latest_success_at=latest_success_job.finished_at if latest_success_job else None,
        latest_data_at=latest_data_marker(latest_success_job),
        open_quality_issue_count=len(dataset_issues),
        worst_quality_severity=worst_quality_severity(dataset_issues),
        quality_issue_types=sorted({issue.issue_type for issue in dataset_issues}),
    )


def provider_name(
    provider_by_code: dict[str, DataProviderRecord],
    provider_code: str | None,
) -> str | None:
    if provider_code is None:
        return None
    provider = provider_by_code.get(provider_code)
    if provider is not None:
        return provider.name
    catalog_provider = PROVIDER_CATALOG_BY_CODE.get(provider_code)
    return catalog_provider.name if catalog_provider else provider_code


def resolve_dataset_status(
    *,
    primary_selection: DataSourceSelection | None,
    primary_provider: DataProviderRecord | None,
    primary_health: DataProviderHealth | None,
    latest_job: DataJob | None,
    open_issues: list[DataQualityIssue],
) -> tuple[str, str]:
    if primary_selection is None:
        return "not_configured", "尚未选择主数据源。"
    if primary_provider is None:
        return "blocked", "主数据源尚未注册。"
    if not primary_provider.is_active:
        return "blocked", "主数据源已停用。"
    if primary_health and primary_health.status.upper() in {"FAILED", "ERROR", "DOWN"}:
        return (
            "failed",
            primary_health.failure_reason or primary_health.message or "主数据源不可用。",
        )
    if latest_job and latest_job.status == "running":
        return "syncing", "数据同步正在执行。"
    if latest_job and latest_job.status == "failed":
        return "failed", latest_job.error_message or "最近一次同步失败。"
    severities = {issue.severity.lower() for issue in open_issues}
    if "critical" in severities or "error" in severities:
        return "failed", "存在待处理严重质量问题。"
    if severities:
        return "degraded", "存在待处理质量问题。"
    if primary_health and primary_health.status.upper() in {"DEGRADED", "STALE", "WARNING"}:
        return (
            "degraded",
            primary_health.failure_reason or primary_health.message or "数据源需要关注。",
        )
    return "ready", "数据集已就绪。"


def worst_quality_severity(issues: list[DataQualityIssue]) -> str | None:
    priority = {"critical": 0, "error": 1, "warning": 2, "info": 3}
    severities = {issue.severity.lower() for issue in issues}
    if not severities:
        return None
    return min(severities, key=lambda severity: priority.get(severity, 99))


def latest_data_marker(job: DataJob | None) -> str | None:
    if job is None:
        return None
    for key in ("end", "trade_date", "date", "period_end"):
        value = job.params.get(key)
        if isinstance(value, str) and value:
            return value
    if job.finished_at is not None:
        return job.finished_at.date().isoformat()
    return None


@router.get(
    "/providers",
    response_model=list[DataProviderWithHealthRead],
    summary="列出数据源",
    description="返回数据源注册信息和最近一次健康检查结果。",
)
def list_data_providers(
    current_user: CurrentUser,
    db: DbSession,
    enabled: bool | None = None,
) -> list[DataProviderWithHealthRead]:
    statement = select(DataProviderRecord).order_by(DataProviderRecord.code)
    if enabled is not None:
        statement = statement.where(DataProviderRecord.is_active.is_(enabled))
    providers = list(db.scalars(statement))
    health_by_provider = {
        health.provider_code: health
        for health in db.scalars(select(DataProviderHealth)).all()
    }
    return [
        DataProviderWithHealthRead(
            id=provider.id,
            code=provider.code,
            name=provider.name,
            provider_type=provider.provider_type,
            config=provider.config,
            is_active=provider.is_active,
            health=(
                DataProviderHealthRead.model_validate(health_by_provider[provider.code])
                if provider.code in health_by_provider
                else None
            ),
        )
        for provider in providers
    ]


@router.put(
    "/providers/{code}/config",
    response_model=DataProviderWithHealthRead,
    summary="保存数据源字段配置",
    description="创建或更新数据源注册信息、启用状态和连接字段配置。",
)
def put_provider_config(
    code: str,
    payload: DataProviderConfigUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProviderWithHealthRead:
    provider = ensure_provider_record_from_catalog(db, code)
    default_name, default_type = get_provider_display_defaults(code)
    provider.name = payload.name or provider.name or default_name
    provider.provider_type = payload.provider_type or provider.provider_type or default_type
    provider.is_active = payload.is_active
    provider.config = {**default_config_from_catalog(code), **payload.config}
    db.commit()
    db.refresh(provider)

    health = db.scalar(select(DataProviderHealth).where(DataProviderHealth.provider_code == code))
    return DataProviderWithHealthRead(
        id=provider.id,
        code=provider.code,
        name=provider.name,
        provider_type=provider.provider_type,
        config=provider.config,
        is_active=provider.is_active,
        health=DataProviderHealthRead.model_validate(health) if health else None,
    )


@router.post(
    "/providers/{code}/health-check",
    response_model=DataProviderHealthRead,
    summary="执行数据源健康检查",
    description="对已注册数据源执行轻量健康检查并保存结果。",
)
def post_provider_health_check(
    code: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProviderHealthRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")

    health = run_provider_health_check(db, provider=provider)
    db.commit()
    db.refresh(health)
    return DataProviderHealthRead.model_validate(health)


@router.get(
    "/source-selections",
    response_model=list[DataSourceSelectionRead],
    summary="列出数据源选择",
    description="按数据集和市场返回已选择的数据源优先级，可同时启用多个来源。",
)
def list_source_selections(
    current_user: CurrentUser,
    db: DbSession,
    dataset: str | None = None,
    market: str | None = None,
) -> list[DataSourceSelectionRead]:
    statement = select(DataSourceSelection).order_by(
        DataSourceSelection.dataset,
        DataSourceSelection.market,
        DataSourceSelection.priority,
        DataSourceSelection.provider_code,
    )
    if dataset is not None:
        statement = statement.where(DataSourceSelection.dataset == dataset)
    if market is not None:
        statement = statement.where(DataSourceSelection.market == market)

    selections = list(db.scalars(statement))
    provider_by_code = {
        provider.code: provider
        for provider in db.scalars(select(DataProviderRecord)).all()
    }
    return [build_selection_read(selection, provider_by_code) for selection in selections]


@router.put(
    "/source-selections",
    response_model=DataSourceSelectionBulkRead,
    summary="保存数据源选择",
    description="为一个或多个数据集保存数据源优先级。允许同一数据集启用多个来源用于主备或交叉校验。",
)
def put_source_selections(
    payload: DataSourceSelectionBulkUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> DataSourceSelectionBulkRead:
    saved: list[DataSourceSelection] = []
    for item in payload.items:
        ensure_provider_record_from_catalog(db, item.provider_code)
        selection = db.scalar(
            select(DataSourceSelection).where(
                DataSourceSelection.dataset == item.dataset,
                DataSourceSelection.market == item.market,
                DataSourceSelection.provider_code == item.provider_code,
            )
        )
        if selection is None:
            selection = DataSourceSelection(
                dataset=item.dataset,
                market=item.market,
                provider_code=item.provider_code,
            )
            db.add(selection)
        selection.priority = item.priority
        selection.is_enabled = item.is_enabled
        selection.purpose = item.purpose
        selection.config = item.config
        selection.notes = item.notes
        saved.append(selection)

    db.commit()
    for selection in saved:
        db.refresh(selection)

    provider_by_code = {
        provider.code: provider
        for provider in db.scalars(select(DataProviderRecord)).all()
    }
    return DataSourceSelectionBulkRead(
        items=[build_selection_read(selection, provider_by_code) for selection in saved]
    )


@router.get(
    "/jobs",
    response_model=list[DataJobRead],
    summary="列出数据任务",
    description="返回 DataHub 任务，可按状态、数据集和数据源筛选。",
)
def list_data_jobs(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    limit: Limit = 100,
) -> list[DataJob]:
    statement = select(DataJob).order_by(DataJob.created_at.desc()).limit(limit)
    if provider_code is not None:
        statement = statement.where(DataJob.provider_code == provider_code)
    if dataset is not None:
        statement = statement.where(DataJob.dataset == dataset)
    if status_filter is not None:
        statement = statement.where(DataJob.status == status_filter)
    return list(db.scalars(statement))


@router.get(
    "/bootstrap/ashare",
    response_model=AshareBootstrapStatusRead,
    summary="查看 A 股启动数据引导状态",
    description="返回 TuShare 配置状态、provider 注册状态和 A 股基础数据同步步骤。",
)
def get_ashare_bootstrap_status(
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
) -> AshareBootstrapStatusRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    return build_ashare_bootstrap_status(
        db,
        runtime_config=runtime_config,
        provider=provider,
        health=health,
    )


@router.post(
    "/bootstrap/ashare/run",
    response_model=AshareBootstrapRunRead,
    summary="一键执行 A 股启动数据引导",
    description="按 provider 检查、证券主数据、交易日历、日 K、复权因子、基础财务顺序执行同步。",
)
def run_ashare_bootstrap(
    payload: AshareBootstrapRunRequest,
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
    daily_bar_provider: Annotated[DailyBarFetcher, Depends(get_daily_bar_provider)],
    ashare_dataset_provider: Annotated[
        AshareDatasetFetcher,
        Depends(get_ashare_dataset_provider),
    ],
) -> AshareBootstrapRunRead:
    provider = ensure_tushare_provider_record(db)
    health = upsert_tushare_health(db, runtime_config=runtime_config)
    provider_step = AshareBootstrapStepRead(
        step_code="provider_check",
        label="Provider 检查",
        dataset=None,
        status="completed" if runtime_config.token_configured else "blocked",
        message=health.message,
    )
    if not runtime_config.token_configured:
        db.commit()
        return AshareBootstrapRunRead(
            provider_code=provider.code,
            tushare_token_configured=False,
            provider_health=DataProviderHealthRead.model_validate(health),
            steps=[provider_step, *build_pending_bootstrap_steps()],
        )

    steps: list[AshareBootstrapStepRead] = [provider_step]
    for run_payload in build_bootstrap_job_payloads(payload):
        result = run_execute_now_job(
            db,
            payload=run_payload,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        steps.append(
            AshareBootstrapStepRead(
                step_code=run_payload.dataset,
                label=label_for_bootstrap_step(run_payload.dataset),
                dataset=run_payload.dataset,
                status="completed",
                job_id=result.job_id,
                records_fetched=result.records_fetched,
                records_inserted=result.records_inserted,
                records_updated=result.records_updated,
            )
        )
    db.commit()
    db.refresh(health)
    return AshareBootstrapRunRead(
        provider_code=provider.code,
        tushare_token_configured=True,
        provider_health=DataProviderHealthRead.model_validate(health),
        steps=steps,
    )


def build_ashare_bootstrap_status(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
    provider: DataProviderRecord | None,
    health: DataProviderHealth | None,
) -> AshareBootstrapStatusRead:
    return AshareBootstrapStatusRead(
        provider_code="tushare",
        provider_registered=provider is not None,
        provider_active=bool(provider and provider.is_active),
        provider_ready=bool(provider and provider.is_active and runtime_config.token_configured),
        tushare_token_configured=runtime_config.token_configured,
        tushare_base_url=runtime_config.base_url,
        provider_health=DataProviderHealthRead.model_validate(health) if health else None,
        steps=build_bootstrap_status_steps(
            db,
            provider=provider,
            runtime_config=runtime_config,
            health=health,
        ),
    )


def build_bootstrap_status_steps(
    db: Session,
    *,
    provider: DataProviderRecord | None,
    runtime_config: TushareRuntimeConfig,
    health: DataProviderHealth | None,
) -> list[AshareBootstrapStepRead]:
    steps: list[AshareBootstrapStepRead] = []
    for step_code, label, dataset in BOOTSTRAP_STEPS:
        if dataset is None:
            if provider is None or not provider.is_active:
                provider_status = "pending"
                message = "等待注册并启用 TuShare provider。"
            elif not runtime_config.token_configured:
                provider_status = "blocked"
                message = "TUSHARE_TOKEN 未配置。"
            else:
                provider_status = "completed"
                message = (
                    health.message if health and health.message else "TuShare provider 已就绪。"
                )
            steps.append(
                AshareBootstrapStepRead(
                    step_code=step_code,
                    label=label,
                    dataset=None,
                    status=provider_status,
                    message=message,
                )
            )
            continue
        latest_job = db.scalar(
            select(DataJob)
            .where(DataJob.provider_code == "tushare", DataJob.dataset == dataset)
            .order_by(DataJob.created_at.desc())
            .limit(1)
        )
        steps.append(step_from_latest_job(step_code=step_code, label=label, job=latest_job))
    return steps


def step_from_latest_job(
    *,
    step_code: str,
    label: str,
    job: DataJob | None,
) -> AshareBootstrapStepRead:
    if job is None:
        return AshareBootstrapStepRead(
            step_code=step_code,
            label=label,
            dataset=step_code,
            status="pending",
        )
    return AshareBootstrapStepRead(
        step_code=step_code,
        label=label,
        dataset=job.dataset,
        status=job.status,
        job_id=job.id,
        records_fetched=job.records_fetched,
        records_inserted=job.records_inserted,
        records_updated=job.records_updated,
        message=job.error_message,
    )


def build_pending_bootstrap_steps() -> list[AshareBootstrapStepRead]:
    return [
        AshareBootstrapStepRead(
            step_code=step_code,
            label=label,
            dataset=dataset,
            status="blocked",
            message="等待 TUSHARE_TOKEN 配置。",
        )
        for step_code, label, dataset in BOOTSTRAP_STEPS[1:]
    ]


def build_bootstrap_job_payloads(
    payload: AshareBootstrapRunRequest,
) -> list[DataJobRunRequest]:
    symbols = payload.symbols
    date_params: dict[str, object] = {
        "start": payload.start.isoformat(),
        "end": payload.end.isoformat(),
    }
    return [
        DataJobRunRequest(
            job_code="bootstrap_cn_a_instruments_sync",
            provider_code="tushare",
            dataset="cn_a_instruments",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_trade_calendar_sync",
            provider_code="tushare",
            dataset="cn_a_trade_calendar",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_daily_bars_sync",
            provider_code="tushare",
            dataset="cn_a_daily_bars",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_adj_factors_sync",
            provider_code="tushare",
            dataset="cn_a_adj_factors",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_finance_basic_sync",
            provider_code="tushare",
            dataset="cn_a_finance_basic",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
    ]


def label_for_bootstrap_step(dataset: str) -> str:
    for step_code, label, _dataset in BOOTSTRAP_STEPS:
        if step_code == dataset:
            return label
    return dataset


@router.post(
    "/jobs/run",
    response_model=DataJobRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="创建数据任务",
    description="创建一个等待执行的数据任务，后续由 worker 或 CLI 消费。",
)
def run_data_job(
    payload: DataJobRunRequest,
    current_user: CurrentUser,
    db: DbSession,
    daily_bar_provider: Annotated[DailyBarFetcher, Depends(get_daily_bar_provider)],
    ashare_dataset_provider: Annotated[
        AshareDatasetFetcher,
        Depends(get_ashare_dataset_provider),
    ],
) -> DataJobRead:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == payload.provider_code)
    )
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")
    if not provider.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="数据源未启用。")

    if payload.execute_now:
        if payload.provider_code != "tushare":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="当前只支持立即执行 tushare A 股数据任务。",
            )
        run_result = run_execute_now_job(
            db,
            payload=payload,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        return load_executed_job(db, run_result.job_id)

    job = DataJob(
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market,
        symbols=payload.symbols,
        job_type=payload.job_type,
        status="queued",
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params=payload.params,
        lineage={"created_by": current_user.id},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return DataJobRead.model_validate(job)


def parse_data_job_date_param(params: dict[str, object], key: str) -> date:
    value = params.get(key)
    if not isinstance(value, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
        )
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
        ) from exc


def run_async_daily_bar_job(
    db: Session,
    *,
    request: DailyBarDataJobRequest,
    provider: DailyBarFetcher,
) -> DailyBarDataJobResult:
    import asyncio

    return asyncio.run(run_daily_bar_data_job(db, request=request, provider=provider))


def run_execute_now_job(
    db: Session,
    *,
    payload: DataJobRunRequest,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> DailyBarDataJobResult | AshareDatasetJobResult:
    if payload.dataset == "cn_a_daily_bars":
        start = parse_data_job_date_param(payload.params, "start")
        end = parse_data_job_date_param(payload.params, "end")
        run_result = run_async_daily_bar_job(
            db,
            request=DailyBarDataJobRequest(
                job_code=payload.job_code,
                provider_code=payload.provider_code,
                market=payload.market or "CN_A",
                symbols=payload.symbols,
                start=start,
                end=end,
            ),
            provider=daily_bar_provider,
        )
        db.commit()
        return run_result

    supported_datasets = {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }
    if payload.dataset not in supported_datasets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前只支持立即执行 A 股 DataHub 数据任务。",
        )

    request = AshareDatasetJobRequest(
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market or "CN_A",
        symbols=payload.symbols,
        start=parse_optional_data_job_date_param(payload.params, "start"),
        end=parse_optional_data_job_date_param(payload.params, "end"),
    )
    try:
        import asyncio

        ashare_run_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=ashare_dataset_provider,
            )
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    db.commit()
    return ashare_run_result


def parse_optional_data_job_date_param(params: dict[str, object], key: str) -> date | None:
    if key not in params:
        return None
    return parse_data_job_date_param(params, key)


def load_executed_job(db: Session, job_id: str) -> DataJobRead:
    job = db.get(DataJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="数据任务执行后未找到任务记录。",
        )
    db.refresh(job)
    return DataJobRead.model_validate(job)


@router.get(
    "/quality/issues",
    response_model=list[DataQualityIssueRead],
    summary="列出数据质量问题",
    description="返回 DataHub 质量问题，可按状态、严重级别、数据集和证券筛选。",
)
def list_quality_issues(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: str | None = None,
    severity: str | None = None,
    dataset: str | None = None,
    symbol: str | None = None,
    limit: Limit = 100,
) -> list[DataQualityIssue]:
    statement = select(DataQualityIssue).order_by(DataQualityIssue.created_at.desc()).limit(limit)
    if status_filter is not None:
        statement = statement.where(DataQualityIssue.status == status_filter)
    if severity is not None:
        statement = statement.where(DataQualityIssue.severity == severity)
    if dataset is not None:
        statement = statement.where(DataQualityIssue.dataset == dataset)
    if symbol is not None:
        statement = statement.where(DataQualityIssue.symbol == symbol)
    return list(db.scalars(statement))


@router.post(
    "/quality/issues/{issue_id}/resolve",
    response_model=DataQualityIssueRead,
    summary="解决数据质量问题",
    description="将数据质量问题标记为已解决，并记录处理人和处理时间。",
)
def resolve_quality_issue(
    issue_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataQualityIssueRead:
    issue = db.get(DataQualityIssue, issue_id)
    if issue is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据质量问题。")
    issue.status = "RESOLVED"
    issue.resolved_by = current_user.id
    issue.resolved_at = datetime.now().astimezone()
    db.commit()
    db.refresh(issue)
    return DataQualityIssueRead.model_validate(issue)


@router.get(
    "/lineage",
    response_model=list[DataLineageEventRead],
    summary="列出数据血缘事件",
    description="返回 DataHub 数据血缘记录，可按数据集、数据源和目标表筛选。",
)
def list_lineage_events(
    current_user: CurrentUser,
    db: DbSession,
    dataset: str | None = None,
    source_provider: str | None = None,
    target_table: str | None = None,
    limit: Limit = 100,
) -> list[DataLineageEvent]:
    statement = select(DataLineageEvent).order_by(DataLineageEvent.created_at.desc()).limit(limit)
    if dataset is not None:
        statement = statement.where(DataLineageEvent.dataset == dataset)
    if source_provider is not None:
        statement = statement.where(DataLineageEvent.source_provider == source_provider)
    if target_table is not None:
        statement = statement.where(DataLineageEvent.target_table == target_table)
    return list(db.scalars(statement))
