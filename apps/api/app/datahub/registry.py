import asyncio
import os
from time import perf_counter
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.providers import (
    AKShareProvider,
    LicensedGicsProvider,
    OfficialEtfDisclosureProvider,
    TushareProvider,
)
from app.datahub.providers.common import ProviderHealth
from app.models import DataProviderHealth, DataProviderRecord


class HealthCheckProvider(Protocol):
    async def health_check(self) -> ProviderHealth: ...


def run_provider_health_check(
    db: Session,
    *,
    provider: DataProviderRecord,
) -> DataProviderHealth:
    now = now_china()
    started_at = perf_counter()
    probe_result = run_provider_probe(provider)
    latency_ms = int((perf_counter() - started_at) * 1000)
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == provider.code)
    )
    if health is None:
        health = DataProviderHealth(
            provider_code=provider.code,
            status=probe_result.status,
            message=probe_result.message,
            checked_at=probe_result.checked_at,
            last_success_at=now if probe_result.status.upper() == "OK" else None,
            last_failure_at=now if probe_result.status.upper() != "OK" else None,
            failure_reason=None if probe_result.status.upper() == "OK" else probe_result.message,
            latency_ms=latency_ms,
            details=probe_result.details,
        )
        db.add(health)
        return health

    health.status = probe_result.status
    health.message = probe_result.message
    health.checked_at = probe_result.checked_at
    if probe_result.status.upper() == "OK":
        health.last_success_at = now
        health.last_failure_at = None
        health.failure_reason = None
    else:
        health.last_failure_at = now
        health.failure_reason = probe_result.message
    health.latency_ms = latency_ms
    health.details = probe_result.details
    return health


def run_provider_probe(provider: DataProviderRecord) -> ProviderHealth:
    provider_client = build_provider_client(provider)
    if provider_client is None:
        return ProviderHealth(
            provider_code=provider.code,
            status="DEGRADED",
            message="该数据源暂无可执行探活适配器。",
            checked_at=now_china(),
            details={"provider_type": provider.provider_type},
        )
    return asyncio.run(provider_client.health_check())


def build_provider_client(provider: DataProviderRecord) -> HealthCheckProvider | None:
    if provider.code == "tushare":
        settings = get_settings()
        config = initialize_dynamic_provider_config(provider.code, provider.config or {})
        provider.config = config
        token = config_text(config.get("api_token"))
        return TushareProvider(
            token=token,
            base_url=str(config.get("base_url") or settings.tushare_base_url),
        )
    if provider.code == "akshare":
        return AKShareProvider()
    if provider.code == "sp_global_gics":
        config = provider.config or {}
        return LicensedGicsProvider(
            license_reference=config_text(config.get("license_reference")),
            delivery_channel=config_text(config.get("delivery_channel")),
        )
    if provider.code == "official_etf_disclosure":
        return OfficialEtfDisclosureProvider()
    return None


def initialize_dynamic_provider_config(
    code: str,
    config: dict[str, object],
) -> dict[str, object]:
    if code != "tushare":
        return dict(config)

    settings = get_settings()
    next_config = dict(config)
    dynamic_token = config_text(next_config.get("api_token"))
    if not dynamic_token:
        token_env = config_text(next_config.get("api_token_env")) or "TUSHARE_TOKEN"
        initial_token = os.getenv(token_env)
        if token_env == "TUSHARE_TOKEN":
            initial_token = initial_token or settings.tushare_token
        if initial_token:
            next_config["api_token"] = initial_token
        else:
            next_config.pop("api_token", None)
    next_config.pop("api_token_env", None)
    return next_config


def config_text(value: object | None) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None
