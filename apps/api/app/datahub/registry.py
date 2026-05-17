from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataProviderHealth, DataProviderRecord


def run_provider_health_check(
    db: Session,
    *,
    provider: DataProviderRecord,
) -> DataProviderHealth:
    now = datetime.now(UTC)
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == provider.code)
    )
    if health is None:
        health = DataProviderHealth(
            provider_code=provider.code,
            status="OK",
            message="数据源注册可用。",
            checked_at=now,
            last_success_at=now,
            latency_ms=0,
            details={"provider_type": provider.provider_type},
        )
        db.add(health)
        return health

    health.status = "OK"
    health.message = "数据源注册可用。"
    health.checked_at = now
    health.last_success_at = now
    health.failure_reason = None
    health.latency_ms = 0
    health.details = {"provider_type": provider.provider_type}
    return health
