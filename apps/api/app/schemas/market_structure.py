from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat


class SectorStrengthRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    absolute_return: FiniteFloat | None
    relative_return: FiniteFloat | None


class SectorPersistenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ranks: tuple[int | None, ...]
    ratio: FiniteFloat | None


class SectorInternalsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    advance_ratio: FiniteFloat | None
    advance_eligible: int
    above_ma20: FiniteFloat | None
    ma20_eligible: int
    above_ma20_change_5: FiniteFloat | None
    amount_cny: FiniteFloat | None


class SectorComparisonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    absolute: dict[int, tuple[FiniteFloat | None, ...]]
    relative: dict[int, tuple[FiniteFloat | None, ...]]
    ranks: tuple[int | None, ...]
    rank_change5: int | None


class SectorCoverageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    positive: int
    observed: int


class BoardIndexRead(BaseModel):
    kind: Literal["published", "calculated"]
    symbol: str
    name: str
    relationship: Literal[
        "measures_board", "defines_membership", "represents_board"
    ] = "measures_board"


class SectorStructureRead(BaseModel):
    symbol: str
    name: str
    trade_date: date | None
    strengths: dict[int, SectorStrengthRead]
    persistence: SectorPersistenceRead
    internals: SectorInternalsRead | None
    membership_date: date | None = None
    parent_code: str | None = None
    index_published: bool | None = None
    board_index: BoardIndexRead | None = None
    breadth_weakening: bool = False
    slope20: FiniteFloat | None = None
    comparison: SectorComparisonRead | None = None


class SectorGroupRead(BaseModel):
    top_k: int
    rows: list[SectorStructureRead]
    expected: int | None = None
    catalog_complete: bool | None = None
    coverage: dict[int, SectorCoverageRead] = Field(default_factory=dict)
    top_k_retention5: FiniteFloat | None = None


class StyleWindowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    first_return: FiniteFloat | None
    second_return: FiniteFloat | None
    spread: FiniteFloat | None


class MarketStyleRead(BaseModel):
    key: str
    name: str
    first_name: str
    second_name: str
    first_symbol: str
    second_symbol: str
    windows: dict[int, StyleWindowRead]


class MarketStructureRead(BaseModel):
    status: Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]
    trade_date: date | None = None
    reference_returns: dict[int, FiniteFloat | None]
    rank_dates: list[date]
    comparison_dates: list[date] = Field(default_factory=list)
    industries: SectorGroupRead
    industry_level_two: SectorGroupRead | None = None
    themes: SectorGroupRead
    styles: list[MarketStyleRead]
