from datetime import date

from pydantic import BaseModel, ConfigDict
from wealth_quant.features.candle_patterns import CandlePattern, CandlePatternStatus


class _CandlePatternRead(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)

    code: CandlePattern
    label: str


class CandlePatternTagRead(_CandlePatternRead):
    status: CandlePatternStatus
    confirmed_on: date | None


class CandlePatternRuleRead(_CandlePatternRead):
    rule: str
    description: str
    confirmation_rule: str | None = None
