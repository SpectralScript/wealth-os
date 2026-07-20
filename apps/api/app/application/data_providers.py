from collections.abc import Mapping, Sequence
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datahub.registry import initialize_dynamic_provider_config
from app.models import DataProviderHealth, DataProviderRecord
from app.schemas.datahub import (
    DataProviderCatalogItemRead,
    DataProviderConfigUpdate,
    DataProviderHealthRead,
    DataProviderWithHealthRead,
)


class DataProviderNotFoundError(LookupError):
    """数据源不在受支持目录中。"""


class ProviderHealthChecker(Protocol):
    def __call__(
        self,
        db: Session,
        *,
        provider: DataProviderRecord,
    ) -> DataProviderHealth: ...


def query_data_providers(
    db: Session,
    *,
    supported_provider_codes: Sequence[str],
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
    enabled: bool | None,
) -> list[DataProviderWithHealthRead]:
    statement = (
        select(DataProviderRecord)
        .where(DataProviderRecord.code.in_(supported_provider_codes))
        .order_by(DataProviderRecord.code)
    )
    if enabled is not None:
        statement = statement.where(DataProviderRecord.is_active.is_(enabled))
    providers = list(db.scalars(statement))
    health_by_provider = {
        health.provider_code: health for health in db.scalars(select(DataProviderHealth)).all()
    }
    return [
        build_provider_read(
            provider,
            health_by_provider.get(provider.code),
            catalog_by_code=catalog_by_code,
        )
        for provider in providers
    ]


def save_data_provider_config(
    db: Session,
    *,
    code: str,
    payload: DataProviderConfigUpdate,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
    health_checker: ProviderHealthChecker,
) -> DataProviderWithHealthRead:
    if code not in catalog_by_code:
        raise DataProviderNotFoundError(code)
    provider = ensure_provider_record_from_catalog(
        db,
        code=code,
        catalog_by_code=catalog_by_code,
    )
    default_name, default_type = get_provider_display_defaults(
        code,
        catalog_by_code=catalog_by_code,
    )
    provider.name = payload.name or provider.name or default_name
    provider.provider_type = payload.provider_type or provider.provider_type or default_type
    provider.is_active = payload.is_active
    provider.config = build_provider_config(
        code,
        provider.config,
        payload.config,
        catalog_by_code=catalog_by_code,
    )
    health = health_checker(db, provider=provider)
    db.commit()
    db.refresh(provider)
    db.refresh(health)
    return build_provider_read(provider, health, catalog_by_code=catalog_by_code)


def check_all_data_provider_health(
    db: Session,
    *,
    provider_catalog: Sequence[DataProviderCatalogItemRead],
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
    health_checker: ProviderHealthChecker,
) -> list[DataProviderHealthRead]:
    health_checks: list[DataProviderHealth] = []
    for catalog_provider in provider_catalog:
        provider = ensure_provider_record_from_catalog(
            db,
            code=catalog_provider.code,
            catalog_by_code=catalog_by_code,
        )
        health_checks.append(health_checker(db, provider=provider))

    db.commit()
    for health in health_checks:
        db.refresh(health)
    return [DataProviderHealthRead.model_validate(health) for health in health_checks]


def check_data_provider_health(
    db: Session,
    *,
    code: str,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
    health_checker: ProviderHealthChecker,
) -> DataProviderHealthRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is None:
        if code not in catalog_by_code:
            raise DataProviderNotFoundError(code)
        provider = ensure_provider_record_from_catalog(
            db,
            code=code,
            catalog_by_code=catalog_by_code,
        )

    health = health_checker(db, provider=provider)
    db.commit()
    db.refresh(health)
    return DataProviderHealthRead.model_validate(health)


def default_config_from_catalog(
    code: str,
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> dict[str, object]:
    catalog_item = catalog_by_code.get(code)
    if catalog_item is None:
        return {}
    default_config = {
        field.key: field.default
        for field in catalog_item.config_schema
        if field.default is not None
    }
    return initialize_dynamic_provider_config(code, default_config)


def get_provider_display_defaults(
    code: str,
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> tuple[str, str]:
    catalog_item = catalog_by_code.get(code)
    if catalog_item is None:
        return code, "custom"
    return catalog_item.name, catalog_item.provider_type


def ensure_provider_record_from_catalog(
    db: Session,
    *,
    code: str,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is not None:
        return provider

    name, provider_type = get_provider_display_defaults(
        code,
        catalog_by_code=catalog_by_code,
    )
    provider = DataProviderRecord(
        code=code,
        name=name,
        provider_type=provider_type,
        config=default_config_from_catalog(code, catalog_by_code=catalog_by_code),
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def build_provider_config(
    code: str,
    current_config: dict[str, object] | None,
    payload_config: dict[str, object],
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> dict[str, object]:
    base_config = {
        **default_config_from_catalog(code, catalog_by_code=catalog_by_code),
        **filter_provider_config_fields(
            code,
            current_config or {},
            catalog_by_code=catalog_by_code,
        ),
    }
    incoming_config = filter_provider_config_fields(
        code,
        payload_config,
        catalog_by_code=catalog_by_code,
    )
    if (
        code == "tushare"
        and incoming_config.get("api_token") == ""
        and base_config.get("api_token")
    ):
        incoming_config.pop("api_token")
    return initialize_dynamic_provider_config(code, {**base_config, **incoming_config})


def filter_provider_config_fields(
    code: str,
    config: dict[str, object],
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> dict[str, object]:
    catalog_item = catalog_by_code.get(code)
    if catalog_item is None:
        return dict(config)
    allowed_keys = {field.key for field in catalog_item.config_schema}
    return {key: value for key, value in config.items() if key in allowed_keys}


def build_provider_read(
    provider: DataProviderRecord,
    health: DataProviderHealth | None,
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> DataProviderWithHealthRead:
    config = provider.config or {}
    operational_status, next_action = provider_operational_state(provider, health)
    return DataProviderWithHealthRead(
        id=provider.id,
        code=provider.code,
        name=provider.name,
        provider_type=provider.provider_type,
        config=safe_provider_config(
            provider.code,
            config,
            catalog_by_code=catalog_by_code,
        ),
        configured_secret_keys=configured_secret_keys(
            provider.code,
            config,
            catalog_by_code=catalog_by_code,
        ),
        is_active=provider.is_active,
        operational_status=operational_status,
        next_action=next_action,
        health=DataProviderHealthRead.model_validate(health) if health else None,
    )


def provider_secret_keys(
    code: str,
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> set[str]:
    catalog_item = catalog_by_code.get(code)
    if catalog_item is None:
        return set()
    return {field.key for field in catalog_item.config_schema if field.secret}


def configured_secret_keys(
    code: str,
    config: dict[str, object],
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> list[str]:
    secret_keys = provider_secret_keys(code, catalog_by_code=catalog_by_code)
    return sorted(key for key in secret_keys if secret_configured(config.get(key)))


def safe_provider_config(
    code: str,
    config: dict[str, object],
    *,
    catalog_by_code: Mapping[str, DataProviderCatalogItemRead],
) -> dict[str, object]:
    secret_keys = provider_secret_keys(code, catalog_by_code=catalog_by_code)
    filtered = filter_provider_config_fields(
        code,
        config,
        catalog_by_code=catalog_by_code,
    )
    return {key: value for key, value in filtered.items() if key not in secret_keys}


def secret_configured(value: object | None) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None


def provider_operational_state(
    provider: DataProviderRecord,
    health: DataProviderHealth | None,
) -> tuple[str, str]:
    if not provider.is_active:
        return "inactive", "该数据源已停用，请保存配置重新启用后再测试连接。"
    if health is None:
        return "untested", "配置已保存，请执行测试连接。"

    status_value = health.status.upper()
    suggested_action = health_suggested_action(health)
    if status_value in {"FAILED", "ERROR", "DOWN"}:
        return "failed", suggested_action or "查看失败原因，修正配置后重新测试。"
    if status_value in {"STALE", "DEGRADED", "WARNING"}:
        return "degraded", suggested_action or "数据源需要关注，建议重新测试或切换备用源。"
    if status_value in {"OK", "HEALTHY", "READY"}:
        return "ready", suggested_action or "可作为数据项主源或备用源。"
    return "unknown", suggested_action or "请查看探活证据后决定下一步处置。"


def health_suggested_action(health: DataProviderHealth) -> str | None:
    details = health.details if isinstance(health.details, dict) else {}
    action = details.get("suggested_action")
    if isinstance(action, str) and action.strip():
        return action.strip()
    return None
