from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class HealthStatus(StrEnum):
    OK = "OK"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"


class ComponentHealth(BaseModel):
    name: str
    status: HealthStatus
    message: str


class HealthResponse(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    service: str
    environment: str
    status: HealthStatus
    version: str
    checked_at: datetime
    components: list[ComponentHealth]
