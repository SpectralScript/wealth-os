from datetime import date

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.infrastructure.wealth_quant.contracts.market import (
    PriceEventCode,
    PriceEventStatus,
    SwingKind,
)


class _PriceStructureModel(BaseModel):
    model_config = ConfigDict(frozen=True, from_attributes=True)


class PriceLevelRead(_PriceStructureModel):
    price: FiniteFloat
    kind: SwingKind
    origin_on: date
    known_on: date
    role_changed_on: date | None = None


class CandleMidpointRead(_PriceStructureModel):
    origin_on: date
    body: FiniteFloat
    full_range: FiniteFloat


class PriceLevelEventRead(_PriceStructureModel):
    code: PriceEventCode
    level: PriceLevelRead
    status: PriceEventStatus
    confirmed_on: date | None
    buffer: FiniteFloat
    breakout_on: date | None


class PriceStructurePointRead(_PriceStructureModel):
    support: PriceLevelRead | None
    resistance: PriceLevelRead | None
    previous_high: PriceLevelRead | None
    previous_low: PriceLevelRead | None
    midpoint: CandleMidpointRead | None
    bullish_midpoint: CandleMidpointRead | None
    bias: dict[int, FiniteFloat | None]
    events: tuple[PriceLevelEventRead, ...]


class PriceStructureRuleRead(_PriceStructureModel):
    code: str
    label: str
    description: str
    rule: str
