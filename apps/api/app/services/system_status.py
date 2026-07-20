from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import now_china
from app.models import StrategyHealthAlertDelivery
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
        strategy_health_alerting=build_strategy_health_alerting_status(settings, db),
    )


def build_strategy_health_alerting_status(
    settings: Settings,
    db: Session,
) -> SystemComponentStatus:
    if not settings.strategy_health_alert_enabled:
        return SystemComponentStatus(
            status="unknown",
            status_text="未启用",
            message="尚未启用连续策略健康失败的签名 webhook 告警。",
        )
    latest = db.scalar(
        select(StrategyHealthAlertDelivery).order_by(StrategyHealthAlertDelivery.created_at.desc())
    )
    if latest is None:
        return SystemComponentStatus(
            status="ok",
            status_text="已就绪",
            message="签名 webhook 已配置，尚无达到阈值的告警事件。",
        )
    if latest.status == "exhausted":
        return SystemComponentStatus(
            status="failed",
            status_text="投递失败",
            message=f"最近告警已耗尽 {latest.max_attempts} 次重试，需要检查接收端和网络。",
        )
    if latest.status in {"pending", "failed"}:
        return SystemComponentStatus(
            status="warning",
            status_text="等待重试",
            message=(
                f"最近告警已尝试 {latest.attempt_count}/{latest.max_attempts} 次，"
                "Data Worker 将按退避计划重试。"
            ),
        )
    return SystemComponentStatus(
        status="ok",
        status_text="投递正常",
        message=(
            f"最近一次连续失败或恢复事件已通过签名 webhook 投递，事件类型为 {latest.event_type}。"
        ),
    )
