from datetime import date
from typing import Literal

from pydantic import BaseModel, FiniteFloat

from app.domain.market_recovery import RecoveryMeasurementRead, RecoveryPhasePointRead


class MarketEventRulesRead(BaseModel):
    maximum_origin_gap: int
    correlation_window: int
    minimum_pairs: int
    minimum_correlation: FiniteFloat


class MarketEventIndexRead(BaseModel):
    symbol: str
    name: str
    status: Literal["ok", "partial", "unconfigured", "unavailable"]
    observed_on: date | None
    price_available: bool


class MarketEventLinkRead(BaseModel):
    first: str
    second: str
    known_on: date
    paired_sessions: int
    correlation: FiniteFloat


class MarketEventPriceRead(BaseModel):
    day: date
    rebased_close: FiniteFloat | None


class MarketEventMemberRead(BaseModel):
    symbol: str
    name: str
    origin: date
    ended_on: date | None
    confirmation_on: date | None
    phase: RecoveryPhasePointRead
    basis: RecoveryMeasurementRead | None
    timeline: tuple[RecoveryPhasePointRead, ...]
    phase_measurements: tuple[RecoveryMeasurementRead, ...]
    prices: tuple[MarketEventPriceRead, ...]


class MarketRecoveryEventRead(BaseModel):
    event_id: str
    origin: date
    ended_on: date | None
    confirmation_on: date | None
    phase: Literal["PH0", "PH1", "PH2", "PH3", "FAIL", "END"]
    members: tuple[MarketEventMemberRead, ...]
    links: tuple[MarketEventLinkRead, ...]
    pending_correlation: bool


class MarketRecoveryEventsRead(BaseModel):
    status: Literal["ok", "partial", "unconfigured", "unavailable"]
    start: date | None = None
    as_of: date | None = None
    policy: MarketEventRulesRead
    indexes: tuple[MarketEventIndexRead, ...]
    events: tuple[MarketRecoveryEventRead, ...] = ()
    active_events: int = 0
    confirmed_events: int = 0
    multi_index_events: int = 0
