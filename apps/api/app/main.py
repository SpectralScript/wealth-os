from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.error_handlers import register_api_error_handlers
from app.api.v1.auth import router as auth_router
from app.api.v1.backtests import router as backtests_router
from app.api.v1.broker_statement_imports import router as broker_statement_imports_router
from app.api.v1.brokers import router as brokers_router
from app.api.v1.corporate_actions import router as corporate_actions_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.data_platform import router as data_platform_router
from app.api.v1.dev_seed import router as dev_seed_router
from app.api.v1.fx_conversions import router as fx_conversions_router
from app.api.v1.health import router as health_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.markets import router as markets_router
from app.api.v1.news import router as news_router
from app.api.v1.orders import router as orders_router
from app.api.v1.policies import router as policies_router
from app.api.v1.portfolio_optimizations import router as portfolio_optimizations_router
from app.api.v1.portfolios import router as portfolios_router
from app.api.v1.rebalance import router as rebalance_router
from app.api.v1.research_overview import router as research_overview_router
from app.api.v1.research_runs import router as research_runs_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.risk import router as risk_router
from app.api.v1.risk_budgets import router as risk_budgets_router
from app.api.v1.settings import router as settings_router
from app.api.v1.strategies import router as strategies_router
from app.api.v1.system import router as system_router
from app.api.v1.trading import router as trading_router
from app.api.v1.watchlists import router as watchlists_router
from app.api.v1.workflows import router as workflows_router
from app.core.config import get_settings
from app.observability import configure_structured_logging, metrics_payload


def create_app() -> FastAPI:
    configure_structured_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "WealthOS 是 WealthAtlas 的核心数字运行平台，覆盖 WorkflowRun、认证、"
            "WealthData、研究、WealthQuant、组合、风险、决策与复盘。"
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
                "name": "strategies",
                "description": "需要认证的策略、策略版本、信号和运行记录查询端点。",
            },
            {
                "name": "backtests",
                "description": "需要认证的回测创建、运行记录、权益曲线、交易明细和报告端点。",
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
                "name": "workflows",
                "description": "十一条 WealthAtlas 工作流的运行、人工确认、结果回读与审计端点。",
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
                "description": "需要认证的目标组合、再平衡建议、审批和订单草稿转换端点。",
            },
            {
                "name": "portfolio-optimizations",
                "description": "需要认证的受约束组合优化候选、解释证据和人工采纳端点。",
            },
            {
                "name": "orders",
                "description": "需要认证的订单草稿、人工确认、订单提交和成交查询端点。",
            },
            {
                "name": "trading",
                "description": "需要认证的交易控制面聚合端点。",
            },
            {
                "name": "brokers",
                "description": "需要认证的券商连接状态、安全开关和实盘准备端点。",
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
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_api_error_handlers(app)

    app.include_router(health_router)
    app.include_router(health_router, prefix=settings.api_v1_prefix)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(markets_router, prefix=settings.api_v1_prefix)
    app.include_router(watchlists_router, prefix=settings.api_v1_prefix)
    app.include_router(news_router, prefix=settings.api_v1_prefix)
    app.include_router(strategies_router, prefix=settings.api_v1_prefix)
    app.include_router(backtests_router, prefix=settings.api_v1_prefix)
    app.include_router(jobs_router, prefix=settings.api_v1_prefix)
    app.include_router(research_runs_router, prefix=settings.api_v1_prefix)
    app.include_router(research_overview_router, prefix=settings.api_v1_prefix)
    app.include_router(workflows_router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard_router, prefix=settings.api_v1_prefix)
    app.include_router(portfolios_router, prefix=settings.api_v1_prefix)
    app.include_router(corporate_actions_router, prefix=settings.api_v1_prefix)
    app.include_router(fx_conversions_router, prefix=settings.api_v1_prefix)
    app.include_router(policies_router, prefix=settings.api_v1_prefix)
    app.include_router(risk_router, prefix=settings.api_v1_prefix)
    app.include_router(risk_budgets_router, prefix=settings.api_v1_prefix)
    app.include_router(rebalance_router, prefix=settings.api_v1_prefix)
    app.include_router(portfolio_optimizations_router, prefix=settings.api_v1_prefix)
    app.include_router(orders_router, prefix=settings.api_v1_prefix)
    app.include_router(trading_router, prefix=settings.api_v1_prefix)
    app.include_router(brokers_router, prefix=settings.api_v1_prefix)
    app.include_router(broker_statement_imports_router, prefix=settings.api_v1_prefix)
    app.include_router(data_platform_router, prefix=settings.api_v1_prefix)
    app.include_router(reviews_router, prefix=settings.api_v1_prefix)
    app.include_router(settings_router, prefix=settings.api_v1_prefix)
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
