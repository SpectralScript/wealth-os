from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class HealthStatus(StrEnum):
    OK = "OK"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"


class ComponentHealth(BaseModel):
    name: str = Field(description="Component identifier.")
    display_name: str = Field(description="Localized component name for frontend display.")
    status: HealthStatus = Field(description="Component health status code.")
    status_text: str = Field(description="Localized status text for frontend display.")
    message: str = Field(description="Localized health message for frontend display.")


class HealthResponse(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    service: str = Field(description="Service name.")
    environment: str = Field(description="Runtime environment.")
    status: HealthStatus = Field(description="Overall health status code.")
    status_text: str = Field(description="Localized overall status text for frontend display.")
    version: str = Field(description="Service version.")
    checked_at: datetime = Field(description="Health check timestamp.")
    components: list[ComponentHealth] = Field(description="Key component health states.")
