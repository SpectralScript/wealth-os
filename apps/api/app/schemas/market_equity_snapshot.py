from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat

from app.schemas.watchlist import StockSymbol

EquitySnapshotStatus = Literal["ok", "empty", "unavailable", "permission", "unconfigured"]


class MarketEquitySnapshotRequest(BaseModel):
    symbols: list[StockSymbol] = Field(min_length=1, max_length=8000)
    trade_date: date | None = None
    include: Literal["all", "quotes", "indicators"] = "all"


class MarketQuoteFields(BaseModel):
    close: FiniteFloat | None = None
    open: FiniteFloat | None = None
    high: FiniteFloat | None = None
    low: FiniteFloat | None = None
    previous_close: FiniteFloat | None = None
    change_cny: FiniteFloat | None = None
    return_ratio: FiniteFloat | None = None
    amplitude: FiniteFloat | None = None
    volume_shares: FiniteFloat | None = None
    amount_cny: FiniteFloat | None = None


class MarketEquitySnapshotRow(MarketQuoteFields):
    turnover_rate: FiniteFloat | None = None
    turnover_rate_f: FiniteFloat | None = None
    volume_ratio: FiniteFloat | None = None
    total_mv: FiniteFloat | None = None
    circ_mv: FiniteFloat | None = None
    total_share: FiniteFloat | None = None
    float_share: FiniteFloat | None = None
    free_share: FiniteFloat | None = None
    pe: FiniteFloat | None = None
    pe_ttm: FiniteFloat | None = None
    pb: FiniteFloat | None = None
    ps: FiniteFloat | None = None
    ps_ttm: FiniteFloat | None = None
    dv_ratio: FiniteFloat | None = None
    dv_ttm: FiniteFloat | None = None


class MarketEquitySnapshotRead(BaseModel):
    source: Literal["TuShare"] = "TuShare"
    trade_date: date | None = None
    quotes_status: EquitySnapshotStatus | None = None
    indicators_status: EquitySnapshotStatus | None = None
    items: dict[str, MarketEquitySnapshotRow] = Field(default_factory=dict)
