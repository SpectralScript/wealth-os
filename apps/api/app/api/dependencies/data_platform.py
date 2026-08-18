"""数据平台 API 的认证映射与基础设施组合根。"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, cast

from fastapi import Depends, Request

from app.api.v1.auth import get_current_user
from app.application.data import (
    CatalogPrincipal,
    DataCatalogService,
    DataDashboardReader,
    DataPlatformUnitOfWorkFactory,
    SourceHealthService,
    SourceProbeGateway,
)
from app.application.data.materialized_standard_data import MaterializedStandardDataService
from app.application.data.standard_data import StandardDataApplicationService
from app.application.data.standard_data_catalog import StandardDataCatalog
from app.application.data.standard_data_runtime import LiveStandardDataService
from app.core.config import get_settings
from app.db.session import engine
from app.infrastructure.data import (
    ConnectorSourceProbeGateway,
    S3ImmutableObjectBackend,
    SqlAlchemyDataPlatformUnitOfWork,
    build_data_object_backend,
    create_data_platform_session_factory,
)
from app.infrastructure.data.builtin_source_catalog import (
    ensure_supported_source_definitions,
    supported_source_connector_presentations,
)
from app.infrastructure.data.production_runtime import (
    build_local_source_probe_gateway,
    build_production_source_probe_gateway,
    build_s3_data_object_backend,
    build_source_credential_resolver,
    build_source_credential_store,
)
from app.infrastructure.data.standard_data_composition import (
    build_live_standard_data_service,
    build_materialized_standard_data_service,
)
from app.models.auth import User


@lru_cache
def get_data_platform_unit_of_work_factory() -> DataPlatformUnitOfWorkFactory:
    session_factory = create_data_platform_session_factory(
        engine,
        test_mode=engine.dialect.name == "sqlite",
    )

    return cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(session_factory),
    )


def get_data_platform_principal(
    current_user: Annotated[User, Depends(get_current_user)],
) -> CatalogPrincipal:
    return CatalogPrincipal(
        subject=f"user:{current_user.id}",
        roles=frozenset(role.code for role in current_user.roles),
    )


def get_data_platform_catalog_service(
    request: Request,
    unit_of_work_factory: Annotated[
        DataPlatformUnitOfWorkFactory,
        Depends(get_data_platform_unit_of_work_factory),
    ],
) -> DataCatalogService:
    ensure_supported_source_definitions(unit_of_work_factory)
    candidate = getattr(request.app.state, "data_source_probe_gateway", None)
    if not isinstance(candidate, SourceProbeGateway):
        settings = get_settings()
        if settings.environment == "production" or settings.artifact_storage_backend == "s3":
            candidate = get_production_source_probe_gateway()
        else:
            candidate = build_local_source_probe_gateway(
                settings=settings,
                unit_of_work_factory=unit_of_work_factory,
            )
    health_service = (
        SourceHealthService(unit_of_work_factory, candidate)
        if isinstance(candidate, SourceProbeGateway)
        else None
    )
    return DataCatalogService(
        unit_of_work_factory,
        source_credential_protector=build_source_credential_store(get_settings()),
        source_health_service=health_service,
        source_connector_presentations=supported_source_connector_presentations(),
    )


@lru_cache
def get_s3_data_object_backend() -> S3ImmutableObjectBackend:
    return build_s3_data_object_backend(get_settings())


@lru_cache
def get_production_source_probe_gateway() -> ConnectorSourceProbeGateway:
    return build_production_source_probe_gateway(
        settings=get_settings(),
        unit_of_work_factory=get_data_platform_unit_of_work_factory(),
        backend=get_s3_data_object_backend(),
    )


def get_data_dashboard_reader(
    unit_of_work_factory: Annotated[
        DataPlatformUnitOfWorkFactory,
        Depends(get_data_platform_unit_of_work_factory),
    ],
) -> DataDashboardReader:
    return DataDashboardReader(unit_of_work_factory)


DataDashboardReaderDependency = Annotated[
    DataDashboardReader,
    Depends(get_data_dashboard_reader),
]


def get_live_standard_data_service(
    unit_of_work_factory: Annotated[
        DataPlatformUnitOfWorkFactory,
        Depends(get_data_platform_unit_of_work_factory),
    ],
) -> LiveStandardDataService:
    settings = get_settings()
    return build_live_standard_data_service(
        unit_of_work_factory=unit_of_work_factory,
        credential_resolver=build_source_credential_resolver(settings),
    )


@lru_cache
def get_standard_data_catalog() -> StandardDataCatalog:
    """返回不依赖数据库或对象存储的只读标准数据目录。"""

    return StandardDataCatalog()


@lru_cache
def get_materialized_standard_data_service() -> MaterializedStandardDataService:
    settings = get_settings()
    unit_of_work_factory = get_data_platform_unit_of_work_factory()
    sessions = create_data_platform_session_factory(
        engine,
        test_mode=engine.dialect.name == "sqlite",
    )
    return build_materialized_standard_data_service(
        unit_of_work_factory=unit_of_work_factory,
        sessions=sessions,
        object_backend=build_data_object_backend(settings),
        credential_resolver=build_source_credential_resolver(settings),
        max_object_bytes=settings.artifact_download_limit_bytes,
    )


def get_standard_data_application_service(
    materialized: Annotated[
        MaterializedStandardDataService,
        Depends(get_materialized_standard_data_service),
    ],
    live: Annotated[LiveStandardDataService, Depends(get_live_standard_data_service)],
) -> StandardDataApplicationService:
    """组合标准数据内部入口；HTTP 层只负责请求与响应适配。"""

    return StandardDataApplicationService(materialized=materialized, live=live)
