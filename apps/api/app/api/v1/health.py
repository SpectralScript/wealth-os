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
    """构建稳定的健康检查响应，用于本地检查和后续监控。"""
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
    summary="获取健康状态",
    description="返回 API、数据库、缓存和对象存储组件的当前健康状态。",
)
async def health() -> HealthResponse:
    return build_health_response(get_settings())
