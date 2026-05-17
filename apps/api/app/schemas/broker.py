from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BrokerConnectionRead(BaseModel):
    id: str
    broker_type: str
    environment: str
    display_name: str
    status: str
    capabilities: dict[str, object]
    last_synced_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerSafetySwitchUpsert(BaseModel):
    scope_type: str
    scope_id: str
    portfolio_id: str | None = None
    broker_type: str = "*"
    environment: str = "*"
    switch_code: str
    is_active: bool
    reason: str | None = None


class BrokerSafetySwitchRead(BaseModel):
    id: str
    portfolio_id: str | None
    scope_type: str
    scope_id: str
    broker_type: str
    environment: str
    switch_code: str
    is_active: bool
    reason: str | None
    activated_at: datetime | None
    deactivated_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerStatusRead(BaseModel):
    live_trading_enabled: bool
    emergency_stop_active: bool
    connections: list[BrokerConnectionRead]
    safety_switches: list[BrokerSafetySwitchRead]
