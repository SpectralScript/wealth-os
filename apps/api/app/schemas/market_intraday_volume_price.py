from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat
from wealth_quant.features.chart_intraday_activity import (
    Participation,
    PricePath,
    VolumeComparison,
    VwapLocation,
)
from wealth_quant.features.chart_intraday_volume_price import (
    IntradayDirection,
    IntradayVolume,
    MinutePhase,
    MinuteSignalCode,
    MinuteSignalStatus,
)


class MinuteVolumePriceSignalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: MinuteSignalCode
    label: str
    direction: Literal["up", "down"]
    status: MinuteSignalStatus
    observed_at: datetime
    resolved_at: datetime | None
    confirmation_price: FiniteFloat
    invalidation_price: FiniteFloat
    parent_observed_at: datetime | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    parent_confirmed_at: datetime | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    pulse_confirmation: bool = Field(default=False, exclude_if=lambda value: not value)
    observed_volume_ratio: FiniteFloat | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    confirmed_volume_ratio: FiniteFloat | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    origin_local_volume_ratio_5: FiniteFloat | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class MinuteMicrostructureRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    participation: Participation | None
    elevated_minutes: int | None
    peak_volume_share: FiniteFloat | None
    efficiency: FiniteFloat | None
    price_path: PricePath | None
    vwap_location: VwapLocation | None


class MinuteLocalComparisonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    relative_volume_1: FiniteFloat | None
    relative_volume_5: FiniteFloat | None
    relative_amount_5: FiniteFloat | None
    typical_return_5: FiniteFloat | None
    volume_state: IntradayVolume | None
    direction: IntradayDirection | None
    agreement: VolumeComparison | None


class MinuteVolumePricePointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    phase: MinutePhase
    complete: bool
    samples_1: int
    samples_5: int
    volume_percentile_samples_5: int
    relative_volume_1: FiniteFloat | None
    relative_volume_5: FiniteFloat | None
    relative_amount_5: FiniteFloat | None
    volume_percentile_5: FiniteFloat | None
    return_5: FiniteFloat | None
    typical_return_5: FiniteFloat | None
    volume_state: IntradayVolume | None
    direction: IntradayDirection | None
    vwap: FiniteFloat | None
    vwap_deviation: FiniteFloat | None
    range_low: FiniteFloat | None
    range_high: FiniteFloat | None
    signals: tuple[MinuteVolumePriceSignalRead, ...]
    microstructure: MinuteMicrostructureRead | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    local_comparison: MinuteLocalComparisonRead | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class MinuteVolumePriceRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: MinuteSignalCode
    label: str
    rule: str
    confirmation: str | None = Field(default=None, exclude_if=lambda value: value is None)


class MinuteVolumePriceRulesRead(BaseModel):
    basis: str
    classification: str
    confirmation: str
    vwap: str
    microstructure: str
    retest: str
    local_basis: str
    dual_basis: str
    signals: tuple[MinuteVolumePriceRuleRead, ...]
