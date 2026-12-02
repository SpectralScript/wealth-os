from datetime import date

from pydantic import BaseModel, ConfigDict
from wealth_quant.features.moving_average_patterns import (
    MovingAveragePattern,
    MovingAveragePatternStatus,
)


class MovingAveragePatternRead(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    code: MovingAveragePattern
    label: str
    windows: tuple[int, ...]
    status: MovingAveragePatternStatus
    confirmed_on: date | None


class MovingAveragePatternRuleRead(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    code: MovingAveragePattern
    label: str
    description: str
    rule: str
    confirmation_rule: str | None
