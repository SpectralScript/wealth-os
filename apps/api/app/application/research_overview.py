from sqlalchemy.orm import Session

from app.core.time import now_china
from app.schemas.market import InstrumentListResponse, InstrumentRead, MarketRead
from app.schemas.news import NewsArticleRead
from app.schemas.research_overview import ResearchOverviewRead
from app.schemas.watchlist import WatchlistRead
from app.services.market import count_instruments, list_instruments, list_markets
from app.services.news import list_news_articles
from app.services.watchlist import list_watchlists

OVERVIEW_INSTRUMENT_LIMIT = 8
OVERVIEW_NEWS_LIMIT = 8


def build_research_overview(
    db: Session,
    *,
    user_id: str,
) -> ResearchOverviewRead:
    instruments = list_instruments(
        db,
        limit=OVERVIEW_INSTRUMENT_LIMIT,
        offset=0,
        sort="market",
    )
    instrument_total = count_instruments(db)
    return ResearchOverviewRead(
        cache_key=f"research-overview:v2:{user_id}",
        as_of=now_china(),
        markets=[MarketRead.model_validate(market) for market in list_markets(db)],
        instruments=InstrumentListResponse(
            items=[InstrumentRead.model_validate(item) for item in instruments],
            total=instrument_total,
            limit=OVERVIEW_INSTRUMENT_LIMIT,
            offset=0,
            has_next=len(instruments) < instrument_total,
        ),
        watchlists=[
            WatchlistRead.model_validate(watchlist) for watchlist in list_watchlists(db, user_id)
        ],
        news_articles=[
            NewsArticleRead.model_validate(article)
            for article in list_news_articles(db, limit=OVERVIEW_NEWS_LIMIT)
        ],
    )
