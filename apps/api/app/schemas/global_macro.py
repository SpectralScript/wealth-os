"""全球市场页的行情、收益率和资产负债表投影。"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

GlobalMacroSection = Literal["assets", "rates", "futures", "balance"]


class GlobalMacroModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MacroPointRead(GlobalMacroModel):
    date: date
    value: FiniteFloat


class MacroSeriesRead(GlobalMacroModel):
    code: str
    name: str
    unit: str
    frequency: str
    source: str
    source_url: str
    points: list[MacroPointRead]


class GlobalQuoteRead(GlobalMacroModel):
    code: str
    name: str
    asset: str
    unit: str
    price: FiniteFloat | None
    change_pct: FiniteFloat | None
    observed_at: str | None


class YieldPointRead(GlobalMacroModel):
    months: int
    value: FiniteFloat


class YieldFrameRead(GlobalMacroModel):
    date: date
    points: list[YieldPointRead]


class SovereignCurveRead(GlobalMacroModel):
    market: Literal["CN", "US", "JP", "US_REAL"]
    name: str
    source: str
    source_url: str
    frames: list[YieldFrameRead]


class TreasuryContractRead(GlobalMacroModel):
    symbol: str
    tenor_years: int
    delivery: str
    settlement: FiniteFloat
    open_interest: FiniteFloat | None


class TreasuryStructureRowRead(GlobalMacroModel):
    tenor_years: int
    cash_yield: FiniteFloat | None
    near: TreasuryContractRead | None
    next: TreasuryContractRead | None
    calendar_spread: FiniteFloat | None


class TreasuryStructureRead(GlobalMacroModel):
    date: date
    rows: list[TreasuryStructureRowRead]
    contracts: list[TreasuryContractRead]


class GlobalMacroIssueRead(BaseModel):
    source: str
    status: Literal["unavailable", "delayed", "unconfigured"]


class GlobalMacroRead(BaseModel):
    status: Literal["ok", "partial", "unavailable"]
    section: GlobalMacroSection
    quotes: list[GlobalQuoteRead] = Field(default_factory=list)
    series: list[MacroSeriesRead] = Field(default_factory=list)
    curves: list[SovereignCurveRead] = Field(default_factory=list)
    treasury: TreasuryStructureRead | None = None
    issues: list[GlobalMacroIssueRead] = Field(default_factory=list)
