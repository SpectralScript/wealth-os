"""WealthOS 外部数据源控制面 Worker 的组合根。"""

from __future__ import annotations

from app.application.source_control import SourceControlService
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.infrastructure.managed_futu import normalize_futu_credentials, probe_futu_source
from app.infrastructure.source_control_composition import (
    build_source_credential_resolver,
    build_source_credential_store,
)
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway


def source_health_service() -> SourceControlService:
    settings = get_settings()
    return SourceControlService(
        SessionLocal,
        quant_gateway=get_quant_gateway(),
        credential_protector=build_source_credential_store(settings),
        credential_resolver=build_source_credential_resolver(settings),
        futu_probe=probe_futu_source,
        futu_credentials=normalize_futu_credentials,
    )

__all__ = (
    "source_health_service",
)
