from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

MarketSentimentStatus = Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]


class CohortReturnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    formed: int
    eligible: int
    locked: int
    mean: FiniteFloat | None
    median: FiniteFloat | None
    positive_ratio: FiniteFloat | None
    opening_mean: FiniteFloat | None
    severe_loss_ratio: FiniteFloat | None
    mean_excluding_locked: FiniteFloat | None


class SentimentCountsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    eligible: int
    sealed: int
    limit_down: int
    touched: int
    failed: int
    touch_ratio: FiniteFloat | None
    failure_ratio: FiniteFloat | None
    promotion_count: int
    promotion_eligible: int
    promotion_unavailable: int
    promotion_ratio: FiniteFloat | None
    max_streak: int
    streak_lower_bound: bool
    sealed_return: CohortReturnRead | None
    broken_return: CohortReturnRead | None
    strong_return: CohortReturnRead | None


class SentimentPhaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    state: Literal["ice", "repair", "ferment", "climax", "divergence", "retreat", "mixed"]
    evidence: tuple[str, ...]


class MarketSentimentPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    groups: dict[str, SentimentCountsRead]
    phase: SentimentPhaseRead | None
    suspended: int
    missing_limit: int
    atypical_limit: int
    unusable_quote: int


class MarketSentimentRead(BaseModel):
    status: MarketSentimentStatus
    target_date: date | None = None
    trading_days: list[date]
    rows: list[MarketSentimentPointRead]
