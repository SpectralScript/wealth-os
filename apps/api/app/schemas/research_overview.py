from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.market import InstrumentListResponse, MarketRead
from app.schemas.news import NewsArticleRead
from app.schemas.watchlist import WatchlistRead


class ResearchOverviewRead(BaseModel):
    projection_version: Literal["v2"] = "v2"
    cache_key: str
    as_of: datetime
    markets: list[MarketRead] = Field(default_factory=list)
    instruments: InstrumentListResponse
    watchlists: list[WatchlistRead] = Field(default_factory=list)
    news_articles: list[NewsArticleRead] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
