"""数据平台 API 的认证映射与基础设施组合根。"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException

from app.api.v1.auth import get_current_user
from app.application.factor_lifecycle import FactorLifecycles
from app.application.fixed_data import FixedDataBrowser
from app.application.input_configuration import InputConfigurations
from app.application.source_control import SourceControlService
from app.application.source_control_contracts import CatalogPrincipal
from app.application.standard_data_catalog import StandardDataCatalog
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.infrastructure.managed_futu import normalize_futu_credentials, probe_futu_source
from app.infrastructure.source_control_composition import (
    build_source_credential_resolver,
    build_source_credential_store,
)
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models.auth import User


def get_data_platform_principal(
    current_user: Annotated[User, Depends(get_current_user)],
) -> CatalogPrincipal:
    return CatalogPrincipal(
        subject=f"user:{current_user.id}",
        roles=frozenset(role.code for role in current_user.roles),
    )


def require_market_viewer(
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> None:
    if not principal.roles & {"viewer", "researcher", "operator", "trader", "admin"}:
        raise HTTPException(status_code=403, detail="当前账号没有行情查看权限。")


def get_source_control_service() -> SourceControlService:
    """组合独立来源控制面；不得装配旧 DataPlatform UOW 或 Connector registry。"""

    settings = get_settings()
    return SourceControlService(
        SessionLocal,
        quant_gateway=get_quant_gateway(),
        credential_protector=build_source_credential_store(settings),
        credential_resolver=build_source_credential_resolver(settings),
        futu_probe=probe_futu_source,
        futu_credentials=normalize_futu_credentials,
    )


@lru_cache
def get_standard_data_catalog() -> StandardDataCatalog:
    """返回不依赖数据库或对象存储的只读标准数据目录。"""

    return StandardDataCatalog()


def get_fixed_data_browser() -> FixedDataBrowser:
    settings = get_settings()
    secret = (
        settings.data_query_receipt_signing_secret.get_secret_value()
        if settings.data_query_receipt_signing_secret
        else settings.jwt_secret_key
    )
    return FixedDataBrowser(SessionLocal, get_quant_gateway(), secret)


def get_input_configurations() -> InputConfigurations:
    from app.application.dataset_execution import DatasetExecutions
    from app.application.dataset_readiness import DatasetChecks
    from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
    from app.infrastructure.program_runs.repository import SqlExecutionRepository

    materializer = DatasetExecutions(
        SessionLocal,
        FixedEnvironmentCatalog(),
        get_settings().celery_research_queue,
        SqlExecutionRepository,
    )
    checker = DatasetChecks(
        SessionLocal,
        FixedEnvironmentCatalog(),
        get_settings().celery_research_queue,
        SqlExecutionRepository,
    )
    return InputConfigurations(
        SessionLocal, get_quant_gateway(), materializer.submit, checker.submit
    )


def get_factor_lifecycles() -> FactorLifecycles:
    from app.infrastructure.wealth_quant.factor_research import monitor_factor

    return FactorLifecycles(SessionLocal, monitor_factor)
