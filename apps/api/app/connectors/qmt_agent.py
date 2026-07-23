from functools import lru_cache

from app.connectors.domestic_agent import (
    DomesticConnectorSettings,
    DomesticSnapshotProvider,
    UnavailableDomesticSnapshotProvider,
    create_domestic_connector_app,
)


@lru_cache
def get_connector_settings() -> DomesticConnectorSettings:
    return DomesticConnectorSettings.from_env("qmt")


@lru_cache
def get_snapshot_provider() -> DomesticSnapshotProvider:
    return UnavailableDomesticSnapshotProvider("qmt")


app = create_domestic_connector_app(
    provider_code="qmt",
    settings_factory=get_connector_settings,
    provider_factory=get_snapshot_provider,
)
