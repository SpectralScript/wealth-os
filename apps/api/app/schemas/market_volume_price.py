from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat
from wealth_quant.features.chart_volume_context import (
    PriceRegion,
    PriceTrend,
    VolumeCombinationCode,
    VolumeSetupCode,
    VolumeSetupStatus,
)
from wealth_quant.features.chart_volume_price import VolumePriceCode

from app.schemas.market_regime_v5 import RegimeCode


class VolumePriceTagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: VolumePriceCode
    label: str


class VolumePriceRuleRead(VolumePriceTagRead):
    description: str
    rule: str


class VolumeCombinationRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: VolumeCombinationCode
    label: str
    low: str
    middle: str
    high: str


class VolumeSetupRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: VolumeSetupCode
    label: str
    rule: str
    confirmation: str


class VolumePriceContextRulesRead(BaseModel):
    classification: str
    position: str
    trend: str
    combinations: tuple[VolumeCombinationRuleRead, ...]
    setups: tuple[VolumeSetupRuleRead, ...]


class VolumeSetupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: VolumeSetupCode
    label: str
    status: VolumeSetupStatus
    invalidation_price: FiniteFloat
    resolved_after: int | None


class VolumeContextRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    combination: VolumeCombinationCode | None
    combination_label: str | None
    price_return: FiniteFloat | None
    return_basis: Literal["previous_close", "open"] | None
    movement_in_ranges: FiniteFloat | None
    region: PriceRegion | None
    location: FiniteFloat | None
    range_low: FiniteFloat | None
    range_high: FiniteFloat | None
    trend: PriceTrend | None
    efficiency: FiniteFloat | None
    amount_agrees: bool | None
    interpretation: str | None
    setups: tuple[VolumeSetupRead, ...]


class VolumePriceMarketBackgroundRead(BaseModel):
    trade_date: date
    market: RegimeCode
    risk: Literal["low", "normal", "high", "veto", "unknown"]
    breadth20: FiniteFloat | None


class VolumePricePointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    relative_volume: FiniteFloat | None
    relative_amount: FiniteFloat | None
    volume_percentile: FiniteFloat | None
    previous_relative_volume: FiniteFloat | None
    typical_range: FiniteFloat | None
    baseline_count: int
    percentile_count: int
    observing: bool
    tags: tuple[VolumePriceTagRead, ...]
    analysis: VolumeContextRead | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
