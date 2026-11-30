"""策略看板专用只读数据，独立于研究项目与认证。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.market_structure import SectorStructureRead

ObservationStatus = Literal["ok", "partial", "empty", "unconfigured", "permission", "unavailable"]


class QuarterlyEPSRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    period: date
    published_on: date
    actual_eps: Decimal | None
    sue: Decimal | None
    sue_samples: int


class AnnualEPSRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    period: date
    published_on: date
    first_information_on: date | None
    actual_eps: Decimal | None
    expected_eps: Decimal | None
    institutions: int
    surprise: Decimal | None


class EarningsBoardRead(BaseModel):
    quarterly_status: ObservationStatus
    annual_status: ObservationStatus
    forecast_status: ObservationStatus
    quarterly: QuarterlyEPSRead | None = None
    annual: AnnualEPSRead | None = None


class PeerRankRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    score: FiniteFloat
    rank: int
    sample_size: int


class PeerBoardRead(BaseModel):
    status: ObservationStatus
    trade_date: date | None = None
    industry_symbol: str | None = None
    industry_name: str | None = None
    member_count: int | None = None
    eligible_members: int | None = None
    verified_sessions: int = 0
    required_sessions: int = 140
    momentum: PeerRankRead | None = None
    reversal: PeerRankRead | None = None


class CompanyAnnouncementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    published_at: datetime
    source_url: str | None
    date_only: bool


class ThemeExpansionRead(BaseModel):
    theme: SectorStructureRead
    member_count: int


class EventBoardRead(BaseModel):
    announcement_status: ObservationStatus
    theme_status: ObservationStatus
    announcements: list[CompanyAnnouncementRead] = Field(default_factory=list)
    themes: list[ThemeExpansionRead] = Field(default_factory=list)
    theme_date: date | None = None
    scanned_themes: int = 0
    configured_themes: int = 0


class StrategyBoardDataRead(BaseModel):
    earnings: EarningsBoardRead | None = None
    peers: PeerBoardRead | None = None
    events: EventBoardRead | None = None
