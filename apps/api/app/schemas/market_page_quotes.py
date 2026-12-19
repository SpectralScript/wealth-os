from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.infrastructure.wealth_quant.contracts.quotes import MAX_SNAPSHOT_SYMBOLS
from app.schemas.market_equity_snapshot import MarketQuoteFields
from app.schemas.market_monitor import MarketKind

PageSymbol = Annotated[str, StringConstraints(pattern=r"^[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|CNI|WI|SI)$")]


class MarketPageQuoteTarget(BaseModel):
    symbol: PageSymbol
    kind: MarketKind


class MarketPageQuotesRequest(BaseModel):
    targets: list[MarketPageQuoteTarget] = Field(min_length=1, max_length=MAX_SNAPSHOT_SYMBOLS)


class MarketPageQuoteRead(MarketQuoteFields):
    source: Literal["Futu", "TuShare"]
    trade_date: date
    observed_at: datetime | None = None
    source_id: str | None = None
    source_revision: int | None = None


class MarketPageQuotesRead(BaseModel):
    items: dict[str, MarketPageQuoteRead] = Field(default_factory=dict)
    market_open: bool = False
    refresh_at: datetime | None = None
