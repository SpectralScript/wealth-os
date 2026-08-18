from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import now_china
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.schemas.system import SystemComponentStatus, SystemStatusResponse


def check_database(db: Session) -> SystemComponentStatus:
    db.execute(text("SELECT 1"))
    return SystemComponentStatus(
        status="ok",
        status_text="正常",
        message="数据库连接正常。",
    )


def build_system_status(settings: Settings, db: Session) -> SystemStatusResponse:
    return SystemStatusResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        checked_at=now_china(),
        database=check_database(db),
        backups=SystemComponentStatus(
            status="unknown",
            status_text="待配置",
            message="尚未接入最近备份状态文件。",
        ),
        deployment=SystemComponentStatus(
            status="ok",
            status_text="正常",
            message="生产部署配置已加载。",
        ),
        strategy_health_alerting=build_strategy_health_alerting_status(settings),
        quant_runtime=build_quant_runtime_status(),
    )


def build_strategy_health_alerting_status(
    settings: Settings,
) -> SystemComponentStatus:
    return SystemComponentStatus(
        status="warning" if settings.strategy_health_alert_enabled else "unknown",
        status_text="已退役" if settings.strategy_health_alert_enabled else "未启用",
        message="旧策略健康告警链已随历史量化 ORM 退役；统一量化作业告警尚未接入。",
    )


def build_quant_runtime_status() -> SystemComponentStatus:
    try:
        report = get_quant_gateway().compatibility()
    except Exception as exc:  # pragma: no cover - deployment-specific dependency failure
        return SystemComponentStatus(
            status="failed",
            status_text="不可用",
            message=f"WealthQuant 运行时加载失败：{exc}",
        )
    if not report.compatible:
        missing = "、".join(report.missing_capabilities) or "公共 API 版本不匹配"
        return SystemComponentStatus(
            status="failed",
            status_text="不兼容",
            message=f"WealthQuant {report.package_version} 不满足平台契约：{missing}。",
        )
    return SystemComponentStatus(
        status="ok",
        status_text="正常",
        message=(
            f"WealthQuant {report.package_version} 已通过公共 API "
            f"{report.public_api_version} 兼容检查。"
        ),
    )
