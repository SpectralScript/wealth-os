from fastapi import APIRouter, Response, status

from app.core.config import Settings, get_settings
from app.core.time import now_china
from app.schemas.health import ComponentHealth, HealthResponse, HealthStatus
from app.services.health import probe_runtime_components

router = APIRouter(tags=["health"])

STATUS_TEXT = {
    HealthStatus.OK: "正常",
    HealthStatus.DEGRADED: "降级",
    HealthStatus.FAILED: "失败",
}


def build_health_response(
    settings: Settings,
    runtime_components: list[ComponentHealth] | None = None,
) -> HealthResponse:
    """构建健康检查响应。"""
    now = now_china()
    components = [
        ComponentHealth(
            name="api",
            display_name="API 服务",
            status=HealthStatus.OK,
            status_text=STATUS_TEXT[HealthStatus.OK],
            message="FastAPI 应用正在处理请求。",
        ),
        *(
            runtime_components
            if runtime_components is not None
            else probe_runtime_components(settings)
        ),
    ]
    overall_status = health_status_from_components(components)

    return HealthResponse(
        service=settings.app_name,
        environment=settings.environment,
        status=overall_status,
        status_text=STATUS_TEXT[overall_status],
        version=settings.app_version,
        checked_at=now,
        components=components,
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "数据库等核心组件不可用。",
            "model": HealthResponse,
        }
    },
    summary="获取健康状态",
    description="返回 API、数据库、缓存和对象存储组件的当前健康状态。",
)
def health(response: Response) -> HealthResponse:
    health_response = build_health_response(get_settings())
    if health_response.status == HealthStatus.FAILED:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return health_response


def health_status_from_components(
    components: list[ComponentHealth],
) -> HealthStatus:
    if any(component.status == HealthStatus.FAILED for component in components):
        return HealthStatus.FAILED
    if any(component.status == HealthStatus.DEGRADED for component in components):
        return HealthStatus.DEGRADED
    return HealthStatus.OK
