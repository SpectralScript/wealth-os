from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SystemStatusCode = Literal["ok", "warning", "failed", "unknown"]


class SystemComponentStatus(BaseModel):
    status: SystemStatusCode = Field(description="组件状态代码。")
    status_text: str = Field(description="前端展示用的本地化状态文本。")
    message: str = Field(description="前端展示用的本地化状态说明。")


class SystemStatusResponse(BaseModel):
    service: str = Field(description="服务名称。")
    version: str = Field(description="应用版本。")
    environment: str = Field(description="部署环境。")
    checked_at: datetime = Field(description="状态检查时间。")
    database: SystemComponentStatus = Field(description="数据库状态。")
    backups: SystemComponentStatus = Field(description="备份状态。")
    deployment: SystemComponentStatus = Field(description="部署状态。")
    strategy_health_alerting: SystemComponentStatus = Field(
        description="策略健康外部告警状态。"
    )
    quant_runtime: SystemComponentStatus = Field(description="WealthQuant 运行时兼容状态。")
