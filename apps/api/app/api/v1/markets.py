from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Instrument, Market, MarketCalendar, MarketRule, MarketSession
from app.schemas.market import (
    InstrumentRead,
    MarketCalendarRead,
    MarketRead,
    MarketRuleRead,
    MarketSessionRead,
)
from app.services.market import (
    get_instrument_by_market_symbol,
    get_market_by_code,
    list_instruments,
    list_market_calendar,
    list_market_rules,
    list_market_sessions,
    list_markets,
)

router = APIRouter()


DbSession = Annotated[Session, Depends(get_db)]
InstrumentLimit = Annotated[int, Query(ge=1, le=200)]


def require_market(db: Session, market_code: str) -> None:
    if get_market_by_code(db, market_code) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该市场。")


@router.get(
    "/markets",
    response_model=list[MarketRead],
    tags=["markets"],
    summary="List markets",
    description="Return configured markets and their exchanges.",
)
def get_markets(db: DbSession) -> list[Market]:
    return list_markets(db)


@router.get(
    "/markets/{market_code}",
    response_model=MarketRead,
    tags=["markets"],
    summary="Get market",
    description="Return one market by market code.",
)
def get_market(market_code: str, db: DbSession) -> Market:
    market = get_market_by_code(db, market_code)
    if market is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该市场。")
    return market


@router.get(
    "/markets/{market_code}/calendar",
    response_model=list[MarketCalendarRead],
    tags=["markets"],
    summary="List market calendar",
    description="Return market calendar rows, optionally filtered by date range.",
)
def get_market_calendar(
    market_code: str,
    db: DbSession,
    start: date | None = None,
    end: date | None = None,
) -> list[MarketCalendar]:
    require_market(db, market_code)
    return list_market_calendar(db, market_code=market_code, start=start, end=end)


@router.get(
    "/markets/{market_code}/sessions",
    response_model=list[MarketSessionRead],
    tags=["markets"],
    summary="List market sessions",
    description="Return configured trading sessions for a market.",
)
def get_market_sessions(market_code: str, db: DbSession) -> list[MarketSession]:
    require_market(db, market_code)
    return list_market_sessions(db, market_code)


@router.get(
    "/markets/{market_code}/rules",
    response_model=list[MarketRuleRead],
    tags=["markets"],
    summary="List market rules",
    description="Return market rule versions, optionally filtered to rules active on a trade date.",
)
def get_market_rules(
    market_code: str,
    db: DbSession,
    trade_date: date | None = None,
) -> list[MarketRule]:
    require_market(db, market_code)
    return list_market_rules(db, market_code=market_code, trade_date=trade_date)


@router.get(
    "/instruments",
    response_model=list[InstrumentRead],
    tags=["instruments"],
    summary="List instruments",
    description="Return instruments filtered by market code and free-text query.",
)
def get_instruments(
    db: DbSession,
    market: str | None = None,
    q: str | None = None,
    limit: InstrumentLimit = 100,
) -> list[Instrument]:
    return list_instruments(db, market_code=market, query=q, limit=limit)


@router.get(
    "/instruments/{market_code}/{symbol}",
    response_model=InstrumentRead,
    tags=["instruments"],
    summary="Get instrument",
    description="Return one instrument by market code and symbol.",
)
def get_instrument(market_code: str, symbol: str, db: DbSession) -> Instrument:
    instrument = get_instrument_by_market_symbol(db, market_code=market_code, symbol=symbol)
    if instrument is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该证券。")
    return instrument
