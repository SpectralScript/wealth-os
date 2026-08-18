"""WealthQuant 兼容预检 HTTP DTO。"""

from pydantic import BaseModel, ConfigDict


class WealthQuantCompatibilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package_version: str
    public_api_version: str
    capabilities: list[str]
    schema_versions: dict[str, str]
    optional_dependencies: dict[str, bool]
    compatible: bool
    missing_capabilities: list[str]
    broker_write_capability: bool
    automatic_model_adoption: bool
