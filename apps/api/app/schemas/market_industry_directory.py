from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IndustryLevelTwoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    parent_code: str
    index_published: bool


class StockIndustryDirectoryRow(BaseModel):
    name: str
    level_one: str | None = None
    level_two: str | None = None


class StockIndustryRead(BaseModel):
    as_of: date | None = None
    status: Literal["ok", "partial", "loading", "unclassified"]
    level_one: str | None = None
    level_two: str | None = None
    level_one_name: str | None = None
    level_two_name: str | None = None


class MarketIndustryDirectoryRead(BaseModel):
    status: Literal["ok", "partial", "loading", "unconfigured", "unavailable", "permission"]
    as_of: date | None = None
    source: Literal["TuShare"] = "TuShare"
    level_one: dict[str, str] = Field(default_factory=dict)
    level_two: dict[str, IndustryLevelTwoRead] = Field(default_factory=dict)
    stocks: dict[str, StockIndustryDirectoryRow] = Field(default_factory=dict)
