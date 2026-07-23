from functools import lru_cache

from app.connectors.domestic_agent import (
    DomesticConnectorSettings,
    DomesticSnapshotProvider,
    UnavailableDomesticSnapshotProvider,
    create_domestic_connector_app,
)


@lru_cache
def get_connector_settings() -> DomesticConnectorSettings:
    return DomesticConnectorSettings.from_env("ptrade")


@lru_cache
def get_snapshot_provider() -> DomesticSnapshotProvider:
    return UnavailableDomesticSnapshotProvider("ptrade")


app = create_domestic_connector_app(
    provider_code="ptrade",
    settings_factory=get_connector_settings,
    provider_factory=get_snapshot_provider,
)
