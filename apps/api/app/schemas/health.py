from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class HealthStatus(StrEnum):
    OK = "OK"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"


class ComponentHealth(BaseModel):
    name: str = Field(description="组件标识。")
    display_name: str = Field(description="前端展示用的本地化组件名称。")
    status: HealthStatus = Field(description="组件健康状态代码。")
    status_text: str = Field(description="前端展示用的本地化状态文本。")
    message: str = Field(description="前端展示用的本地化健康消息。")


class HealthResponse(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    service: str = Field(description="服务名称。")
    environment: str = Field(description="运行环境。")
    status: HealthStatus = Field(description="整体健康状态代码。")
    status_text: str = Field(description="前端展示用的本地化整体状态文本。")
    version: str = Field(description="服务版本。")
    checked_at: datetime = Field(description="健康检查时间戳。")
    components: list[ComponentHealth] = Field(description="关键组件健康状态。")
