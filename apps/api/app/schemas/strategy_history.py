from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat

from app.domain.market_recovery import RecoveryTimelinePhase
from app.schemas.strategy_observations import CompanyAnnouncementRead, ObservationStatus

StrategyHistoryScope = Literal[
    "price",
    "quotes",
    "reports",
    "residual",
    "quarterly",
    "annual",
    "peers",
    "events",
    "market",
    "rotation",
    "sector",
    "theme",
    "style",
    "sentiment",
    "recovery",
]
RecoveryHistoryPhase = RecoveryTimelinePhase | Literal["none", "unknown"]


class StrategyHistoryPoint(BaseModel):
    date: date
    values: dict[str, FiniteFloat | None]
    detail: str | None = None
    recovery_phase: RecoveryHistoryPhase | None = None


class StrategyHistoryRead(BaseModel):
    scope: StrategyHistoryScope
    status: ObservationStatus
    start: date
    end: date
    next_before: date | None = None
    points: list[StrategyHistoryPoint] = Field(default_factory=list)
    events: list[CompanyAnnouncementRead] = Field(default_factory=list)
