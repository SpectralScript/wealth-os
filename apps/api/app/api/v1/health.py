from datetime import UTC, datetime

from fastapi import APIRouter

from app.core.config import Settings, get_settings
from app.schemas.health import ComponentHealth, HealthResponse, HealthStatus

router = APIRouter(tags=["health"])


def build_health_response(settings: Settings) -> HealthResponse:
    """Build a stable health response for local checks and future monitoring."""
    now = datetime.now(UTC)
    components = [
        ComponentHealth(
            name="api",
            status=HealthStatus.OK,
            message="FastAPI application is serving requests.",
        ),
        ComponentHealth(
            name="database",
            status=HealthStatus.DEGRADED,
            message="PostgreSQL connectivity check is reserved for the data milestone.",
        ),
        ComponentHealth(
            name="cache",
            status=HealthStatus.DEGRADED,
            message="Redis connectivity check is reserved for the task-state milestone.",
        ),
        ComponentHealth(
            name="object_storage",
            status=HealthStatus.DEGRADED,
            message="MinIO connectivity check is reserved for the storage milestone.",
        ),
    ]

    return HealthResponse(
        service=settings.app_name,
        environment=settings.environment,
        status=HealthStatus.OK,
        version=settings.app_version,
        checked_at=now,
        components=components,
    )


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return build_health_response(get_settings())
