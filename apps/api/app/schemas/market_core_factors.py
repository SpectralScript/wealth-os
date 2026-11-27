from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

CoreFactorStatus = Literal["available", "missing", "invalid"]


class MarketCoreFactorDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    sessions: int
    priority: Literal["P0", "P1"]
    scope: Literal["market", "industry"]
    unit: Literal["return", "per_day", "ratio", "decimal", "points", "multiple"]
    source: str


class MarketCoreFactorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    definition: MarketCoreFactorDefinitionRead
    value: FiniteFloat | None
    status: CoreFactorStatus
    observed: int
    required: int


class MarketCoreValueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    value: FiniteFloat | None
    status: CoreFactorStatus


class IndustryCoreFactorsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    rs20: MarketCoreValueRead
    persistence10: MarketCoreValueRead


class MarketCoreFactorsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: str
    factors: tuple[MarketCoreFactorRead, ...]
    industries: tuple[IndustryCoreFactorsRead, ...]
    quality_passed: bool
    blocking_factors: tuple[str, ...]
