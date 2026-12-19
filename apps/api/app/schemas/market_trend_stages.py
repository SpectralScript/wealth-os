from datetime import date

from pydantic import BaseModel, ConfigDict

from app.infrastructure.wealth_quant.contracts.market import (
    TrendStage,
    TrendStageCategory,
    TrendStageDirection,
    TrendStageScope,
    TrendStageStatus,
)


class TrendStageRuleRead(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    code: TrendStage
    category: TrendStageCategory
    scope: TrendStageScope
    label: str
    description: str
    rule: str


class TrendStageMarkRead(BaseModel):
    code: TrendStage
    label: str
    status: TrendStageStatus
    direction: TrendStageDirection
    scope: TrendStageScope
    started_on: date
    confirmed_on: date | None
