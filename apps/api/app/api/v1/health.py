from datetime import UTC, datetime

from fastapi import APIRouter

from app.core.config import Settings, get_settings
from app.schemas.health import ComponentHealth, HealthResponse, HealthStatus

router = APIRouter(tags=["health"])

STATUS_TEXT = {
    HealthStatus.OK: "正常",
    HealthStatus.DEGRADED: "降级",
    HealthStatus.FAILED: "失败",
}


def build_health_response(settings: Settings) -> HealthResponse:
    """Build a stable health response for local checks and future monitoring."""
    now = datetime.now(UTC)
    components = [
        ComponentHealth(
            name="api",
            display_name="API 服务",
            status=HealthStatus.OK,
            status_text=STATUS_TEXT[HealthStatus.OK],
            message="FastAPI 应用正在处理请求。",
        ),
        ComponentHealth(
            name="database",
            display_name="数据库",
            status=HealthStatus.DEGRADED,
            status_text=STATUS_TEXT[HealthStatus.DEGRADED],
            message="PostgreSQL 连通性检查将在数据里程碑接入。",
        ),
        ComponentHealth(
            name="cache",
            display_name="缓存",
            status=HealthStatus.DEGRADED,
            status_text=STATUS_TEXT[HealthStatus.DEGRADED],
            message="Redis 连通性检查将在任务状态里程碑接入。",
        ),
        ComponentHealth(
            name="object_storage",
            display_name="对象存储",
            status=HealthStatus.DEGRADED,
            status_text=STATUS_TEXT[HealthStatus.DEGRADED],
            message="MinIO 连通性检查将在对象存储里程碑接入。",
        ),
    ]

    return HealthResponse(
        service=settings.app_name,
        environment=settings.environment,
        status=HealthStatus.OK,
        status_text=STATUS_TEXT[HealthStatus.OK],
        version=settings.app_version,
        checked_at=now,
        components=components,
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Get health status",
    description="Return current health for API, database, cache, and object storage components.",
)
async def health() -> HealthResponse:
    return build_health_response(get_settings())
