from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.dev_seed import router as dev_seed_router
from app.api.v1.health import router as health_router
from app.api.v1.market_data import router as market_data_router
from app.api.v1.markets import router as markets_router
from app.api.v1.watchlists import router as watchlists_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "Backend API for the WealthQuant personal quantitative trading system, covering "
            "authentication, sessions, health checks, market master data, strategy, risk, "
            "and trading workflow entry points."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_tags=[
            {
                "name": "health",
                "description": (
                    "Service health endpoints for local development, deployment checks, "
                    "and monitoring."
                ),
            },
            {
                "name": "auth",
                "description": (
                    "User registration, login, token refresh, logout, and device session "
                    "endpoints."
                ),
            },
            {
                "name": "markets",
                "description": "Market, exchange, calendar, session, and rule master data.",
            },
            {
                "name": "instruments",
                "description": "Security master data lookup endpoints.",
            },
            {
                "name": "market-data",
                "description": "Market data ingestion jobs, daily bars, and quality results.",
            },
            {
                "name": "watchlists",
                "description": "Authenticated watchlist and instrument tracking endpoints.",
            },
            {
                "name": "dev",
                "description": "Development-only helper endpoints.",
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
    app.include_router(dev_seed_router, prefix=settings.api_v1_prefix)

    @app.get(
        "/",
        summary="Service metadata",
        description="Return service name, version, and basic status.",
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
