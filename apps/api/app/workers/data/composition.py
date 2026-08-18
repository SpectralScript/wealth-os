"""WealthOS 外部数据源健康 Worker 的基础设施组合根。"""

from __future__ import annotations

from functools import lru_cache
from typing import cast

from app.application.data import (
    DataPlatformUnitOfWorkFactory,
    SourceHealthService,
)
from app.core.config import get_settings
from app.db.session import engine
from app.infrastructure.data import (
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from app.infrastructure.data.builtin_source_catalog import ensure_supported_source_definitions
from app.infrastructure.data.production_runtime import (
    build_local_source_probe_gateway,
    build_production_source_probe_gateway,
    build_s3_data_object_backend,
)


@lru_cache
def data_platform_unit_of_work_factory() -> DataPlatformUnitOfWorkFactory:
    session_factory = create_data_platform_session_factory(
        engine,
        test_mode=engine.dialect.name == "sqlite",
    )
    return cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(session_factory),
    )


@lru_cache
def source_health_service() -> SourceHealthService:
    settings = get_settings()
    factory = data_platform_unit_of_work_factory()
    ensure_supported_source_definitions(factory)
    gateway = (
        build_production_source_probe_gateway(
            settings=settings,
            unit_of_work_factory=factory,
            backend=build_s3_data_object_backend(settings),
        )
        if settings.environment == "production" or settings.artifact_storage_backend == "s3"
        else build_local_source_probe_gateway(
            settings=settings,
            unit_of_work_factory=factory,
        )
    )
    return SourceHealthService(factory, gateway)

__all__ = (
    "data_platform_unit_of_work_factory",
    "source_health_service",
)
