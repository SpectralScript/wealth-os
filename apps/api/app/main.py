from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.backtests import router as backtests_router
from app.api.v1.brokers import router as brokers_router
from app.api.v1.data import router as data_router
from app.api.v1.dev_seed import router as dev_seed_router
from app.api.v1.health import router as health_router
from app.api.v1.market_data import router as market_data_router
from app.api.v1.markets import router as markets_router
from app.api.v1.news import router as news_router
from app.api.v1.orders import router as orders_router
from app.api.v1.portfolios import router as portfolios_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.risk import router as risk_router
from app.api.v1.settings import router as settings_router
from app.api.v1.strategies import router as strategies_router
from app.api.v1.system import router as system_router
from app.api.v1.trading import router as trading_router
from app.api.v1.watchlists import router as watchlists_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "WealthQuant 个人量化交易系统后端 API，覆盖认证、会话、健康检查、"
            "市场主数据、策略、风控和交易工作流入口。"
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_tags=[
            {
                "name": "health",
                "description": (
                    "服务健康检查端点，用于本地开发、部署检查和监控。"
                ),
            },
            {
                "name": "auth",
                "description": (
                    "用户注册、登录、令牌刷新、退出登录和设备会话端点。"
                ),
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
                "name": "market-data",
                "description": "行情数据导入任务、日 K 数据和质量检查结果。",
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
                "name": "portfolios",
                "description": "需要认证的组合、账户、持仓和汇总查询端点。",
            },
            {
                "name": "risk",
                "description": "需要认证的风控检查执行和结果查询端点。",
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
                "description": "需要认证的数据源、任务、质量问题和数据血缘端点。",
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

    app.include_router(health_router)
    app.include_router(health_router, prefix=settings.api_v1_prefix)
    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(markets_router, prefix=settings.api_v1_prefix)
    app.include_router(market_data_router, prefix=settings.api_v1_prefix)
    app.include_router(watchlists_router, prefix=settings.api_v1_prefix)
    app.include_router(news_router, prefix=settings.api_v1_prefix)
    app.include_router(strategies_router, prefix=settings.api_v1_prefix)
    app.include_router(backtests_router, prefix=settings.api_v1_prefix)
    app.include_router(portfolios_router, prefix=settings.api_v1_prefix)
    app.include_router(risk_router, prefix=settings.api_v1_prefix)
    app.include_router(orders_router, prefix=settings.api_v1_prefix)
    app.include_router(trading_router, prefix=settings.api_v1_prefix)
    app.include_router(brokers_router, prefix=settings.api_v1_prefix)
    app.include_router(data_router, prefix=settings.api_v1_prefix)
    app.include_router(reviews_router, prefix=settings.api_v1_prefix)
    app.include_router(settings_router, prefix=settings.api_v1_prefix)
    app.include_router(system_router, prefix=settings.api_v1_prefix)
    app.include_router(dev_seed_router, prefix=settings.api_v1_prefix)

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
