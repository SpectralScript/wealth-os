from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.error_handlers import register_api_error_handlers
from app.api.v1.adjustment_proposals import router as adjustment_proposals_router
from app.api.v1.auth import router as auth_router
from app.api.v1.automation_plans import router as automation_plans_router
from app.api.v1.broker_statement_imports import router as broker_statement_imports_router
from app.api.v1.corporate_actions import router as corporate_actions_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.data_platform import router as data_platform_router
from app.api.v1.decision_outcomes import router as decision_outcomes_router
from app.api.v1.dev_seed import router as dev_seed_router
from app.api.v1.external_facts import router as external_facts_router
from app.api.v1.factor_comparisons import router as factor_comparisons_router
from app.api.v1.fx_conversions import router as fx_conversions_router
from app.api.v1.health import router as health_router
from app.api.v1.investment_decisions import router as investment_decisions_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.market_monitor import router as market_monitor_router
from app.api.v1.markets import router as markets_router
from app.api.v1.model_comparisons import router as model_comparisons_router
from app.api.v1.model_experiments import router as model_experiments_router
from app.api.v1.news import router as news_router
from app.api.v1.orders import router as orders_router
from app.api.v1.policies import router as policies_router
from app.api.v1.policy_capital import router as policy_capital_router
from app.api.v1.portfolio_performance import router as portfolio_performance_router
from app.api.v1.portfolio_risks import router as portfolio_risks_router
from app.api.v1.portfolio_valuations import router as portfolio_valuations_router
from app.api.v1.portfolios import router as portfolios_router
from app.api.v1.program_runs import router as program_runs_router
from app.api.v1.quant_runtime import router as quant_runtime_router
from app.api.v1.rebalance import router as rebalance_router
from app.api.v1.research_opportunities import router as research_opportunities_router
from app.api.v1.research_overview import router as research_overview_router
from app.api.v1.research_projects import router as research_projects_router
from app.api.v1.research_training import router as research_training_router
from app.api.v1.resonance import router as resonance_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.risk import router as risk_router
from app.api.v1.risk_budgets import router as risk_budgets_router
from app.api.v1.settings import router as settings_router
from app.api.v1.strategy_applications import router as strategy_applications_router
from app.api.v1.strategy_center import router as strategy_center_router
from app.api.v1.strategy_versions import router as strategy_versions_router
from app.api.v1.system import router as system_router
from app.api.v1.trading import router as trading_router
from app.api.v1.watchlists import router as watchlists_router
from app.core.config import get_settings
from app.observability import configure_structured_logging, metrics_payload


def create_app() -> FastAPI:
    configure_structured_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "WealthOS 是 WealthAtlas 的核心数字运行平台，覆盖认证、数据、研究、"
            "量化分析、组合、风险、决策、任务与复盘。"
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_tags=[
            {
                "name": "health",
                "description": ("服务健康检查端点，用于本地开发、部署检查和监控。"),
            },
            {
                "name": "auth",
                "description": ("用户注册、登录、令牌刷新、退出登录和设备会话端点。"),
            },
            {
                "name": "markets",
                "description": "市场、交易所、交易日历、交易时段和规则主数据。",
            },
            {
                "name": "instruments",
                "description": "证券主数据查询端点。",
            },
            {
                "name": "watchlists",
                "description": "需要认证的自选股列表和证券跟踪端点。",
            },
            {
                "name": "news",
                "description": "需要认证的新闻公告雷达查询端点。",
            },
            {
                "name": "jobs",
                "description": "需要认证的异步任务状态、进度、结果和取消端点。",
            },
            {
                "name": "research",
                "description": "研究中心聚合读模型、正式研究运行、复现哈希和研究验收状态端点。",
            },
            {
                "name": "dashboard",
                "description": "今日决策工作流、优先事项和跨域状态的权威只读投影。",
            },
            {
                "name": "portfolios",
                "description": "需要认证的组合、账户、持仓和汇总查询端点。",
            },
            {
                "name": "fx-conversions",
                "description": "需要认证的显式换汇计划、审批和模拟账户原子结算端点。",
            },
            {
                "name": "corporate-actions",
                "description": "需要认证的公司行动权益、应收、派付和持仓调整端点。",
            },
            {
                "name": "investment-policies",
                "description": "需要认证的版本化投资政策和组合级约束端点。",
            },
            {
                "name": "risk",
                "description": "需要认证的风控检查与组合风险快照端点。",
            },
            {
                "name": "rebalance",
                "description": "需要认证的目标组合、再平衡建议、证据审阅和内部审批端点。",
            },
            {
                "name": "quant-runtime",
                "description": "development 环境下由 WealthQuant 权威执行的量化能力端点。",
            },
            {
                "name": "orders",
                "description": "需要认证的遗留订单事实、内部预检查和 simulated/sandbox 模拟端点。",
            },
            {
                "name": "trading",
                "description": "需要认证的交易控制面聚合端点。",
            },
            {
                "name": "broker-statement-imports",
                "description": "需要认证的历史券商账单解析、审查和不可变账本导入端点。",
            },
            {
                "name": "reviews",
                "description": "需要认证的每日复盘、单笔复盘和收益归因端点。",
            },
            {
                "name": "system",
                "description": "需要认证的系统状态、部署和备份状态端点。",
            },
            {
                "name": "settings",
                "description": "需要认证的设置中心聚合、账户、安全和运行状态端点。",
            },
            {
                "name": "data",
                "description": (
                    "需要认证的数据资产目录、契约、物化定义、来源连接器与来源控制面端点。"
                ),
            },
            {
                "name": "dev",
                "description": "仅限开发环境使用的辅助端点。",
            },
        ],
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_origin_regex=settings.allowed_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_api_error_handlers(app)

    app.include_router(portfolio_performance_router, prefix=settings.api_v1_prefix)
    app.include_router(adjustment_proposals_router, prefix=settings.api_v1_prefix)
    app.include_router(investment_decisions_router, prefix=settings.api_v1_prefix)
    app.include_router(decision_outcomes_router, prefix=settings.api_v1_prefix)
    app.include_router(portfolio_risks_router, prefix=settings.api_v1_prefix)
    app.include_router(portfolio_valuations_router, prefix=settings.api_v1_prefix)
    app.include_router(external_facts_router, prefix=settings.api_v1_prefix)
    app.include_router(health_router)
    app.include_router(health_router, prefix=settings.api_v1_prefix)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(markets_router, prefix=settings.api_v1_prefix)
    app.include_router(market_monitor_router, prefix=settings.api_v1_prefix)
    app.include_router(policy_capital_router, prefix=settings.api_v1_prefix)
    app.include_router(watchlists_router, prefix=settings.api_v1_prefix)
    app.include_router(news_router, prefix=settings.api_v1_prefix)
    app.include_router(jobs_router, prefix=settings.api_v1_prefix)
    app.include_router(research_opportunities_router, prefix=settings.api_v1_prefix)
    app.include_router(research_overview_router, prefix=settings.api_v1_prefix)
    app.include_router(research_projects_router, prefix=settings.api_v1_prefix)
    app.include_router(research_training_router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard_router, prefix=settings.api_v1_prefix)
    app.include_router(portfolios_router, prefix=settings.api_v1_prefix)
    app.include_router(corporate_actions_router, prefix=settings.api_v1_prefix)
    app.include_router(fx_conversions_router, prefix=settings.api_v1_prefix)
    app.include_router(policies_router, prefix=settings.api_v1_prefix)
    app.include_router(risk_router, prefix=settings.api_v1_prefix)
    app.include_router(risk_budgets_router, prefix=settings.api_v1_prefix)
    app.include_router(rebalance_router, prefix=settings.api_v1_prefix)
    app.include_router(quant_runtime_router, prefix=settings.api_v1_prefix)
    app.include_router(factor_comparisons_router, prefix=settings.api_v1_prefix)
    app.include_router(model_comparisons_router, prefix=settings.api_v1_prefix)
    app.include_router(model_experiments_router, prefix=settings.api_v1_prefix)
    app.include_router(program_runs_router, prefix=settings.api_v1_prefix)
    app.include_router(orders_router, prefix=settings.api_v1_prefix)
    app.include_router(trading_router, prefix=settings.api_v1_prefix)
    app.include_router(resonance_router, prefix=settings.api_v1_prefix)
    app.include_router(strategy_center_router, prefix=settings.api_v1_prefix)
    app.include_router(broker_statement_imports_router, prefix=settings.api_v1_prefix)
    app.include_router(data_platform_router, prefix=settings.api_v1_prefix)
    app.include_router(reviews_router, prefix=settings.api_v1_prefix)
    app.include_router(settings_router, prefix=settings.api_v1_prefix)
    app.include_router(strategy_versions_router, prefix=settings.api_v1_prefix)
    app.include_router(strategy_applications_router, prefix=settings.api_v1_prefix)
    app.include_router(automation_plans_router, prefix=settings.api_v1_prefix)
    app.include_router(system_router, prefix=settings.api_v1_prefix)
    app.include_router(dev_seed_router, prefix=settings.api_v1_prefix)

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics() -> Response:
        return Response(
            content=metrics_payload(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @app.get(
        "/",
        summary="服务元数据",
        description="返回服务名称、版本和基础状态。",
    )
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "status": "ok",
            "status_text": "正常",
        }

    return app


app = create_app()
