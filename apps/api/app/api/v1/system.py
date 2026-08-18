from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.quant_gateway import QuantGateway
from app.core.config import get_settings
from app.db.session import get_db
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.models import User
from app.schemas.quant_gateway import WealthQuantCompatibilityResponse
from app.schemas.system import SystemStatusResponse
from app.services.system_status import build_system_status

router = APIRouter(prefix="/system", tags=["system"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
QuantGatewayDependency = Annotated[QuantGateway, Depends(get_quant_gateway)]

@router.get(
    "/status",
    response_model=SystemStatusResponse,
    summary="获取系统状态",
    description="返回当前部署环境、数据库、备份和部署状态，需要认证。",
)
def get_system_status(
    _current_user: CurrentUser,
    db: DbSession,
) -> SystemStatusResponse:
    return build_system_status(get_settings(), db)


@router.get(
    "/wealth-quant",
    response_model=WealthQuantCompatibilityResponse,
    summary="检查 WealthQuant 兼容性",
    description="返回当前 WealthQuant 包、公共 API、Schema、能力及永久安全边界。",
)
def get_wealth_quant_compatibility(
    _current_user: CurrentUser,
    gateway: QuantGatewayDependency,
) -> WealthQuantCompatibilityResponse:
    report = gateway.compatibility()
    return WealthQuantCompatibilityResponse(
        package_version=report.package_version,
        public_api_version=report.public_api_version,
        capabilities=list(report.capabilities),
        schema_versions=dict(report.schema_versions),
        optional_dependencies=dict(report.optional_dependencies),
        compatible=report.compatible,
        missing_capabilities=list(report.missing_capabilities),
        broker_write_capability=report.broker_write_capability,
        automatic_model_adoption=report.automatic_model_adoption,
    )
