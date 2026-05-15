from calendar import monthrange
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Instrument, Market, MarketCalendar, MarketRule, MarketSession
from app.schemas.market import (
    InstrumentListResponse,
    InstrumentProfileRead,
    InstrumentRead,
    MarketCalendarRead,
    MarketRead,
    MarketRuleRead,
    MarketSessionRead,
)
from app.schemas.market_data import DailyBarRead
from app.services.market import (
    count_instruments,
    get_instrument_by_market_symbol,
    get_instrument_profile,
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
InstrumentOffset = Annotated[int, Query(ge=0)]
InstrumentSort = Annotated[
    Literal["market", "-market", "symbol", "-symbol", "name", "-name"],
    Query(
        description="Sort instruments by market, symbol, or name. Prefix with '-' for descending."
    ),
]
CalendarMonth = Annotated[
    str | None,
    Query(
        pattern=r"^\d{4}-\d{2}$",
        description="Calendar month in YYYY-MM format. When provided, it defines start and end.",
    ),
]


def require_market(db: Session, market_code: str) -> None:
    if get_market_by_code(db, market_code) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该市场。")


def parse_calendar_month(month: str) -> tuple[date, date]:
    year_text, month_text = month.split("-", maxsplit=1)
    year = int(year_text)
    month_number = int(month_text)
    try:
        last_day = monthrange(year, month_number)[1]
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="month 必须使用 YYYY-MM 且月份有效。",
        ) from error
    return date(year, month_number, 1), date(year, month_number, last_day)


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
    month: CalendarMonth = None,
) -> list[MarketCalendar]:
    require_market(db, market_code)
    if month is not None:
        start, end = parse_calendar_month(month)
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
    rule_code: str | None = None,
    exchange: str | None = None,
) -> list[MarketRule]:
    require_market(db, market_code)
    return list_market_rules(
        db,
        market_code=market_code,
        trade_date=trade_date,
        rule_code=rule_code,
        exchange_code=exchange,
    )


@router.get(
    "/instruments",
    response_model=InstrumentListResponse,
    tags=["instruments"],
    summary="List instruments",
    description="Return instruments filtered by market code and free-text query.",
)
def get_instruments(
    db: DbSession,
    market: str | None = None,
    q: str | None = None,
    limit: InstrumentLimit = 100,
    offset: InstrumentOffset = 0,
    sort: InstrumentSort = "market",
) -> InstrumentListResponse:
    items = list_instruments(
        db,
        market_code=market,
        query=q,
        limit=limit,
        offset=offset,
        sort=sort,
    )
    total = count_instruments(db, market_code=market, query=q)
    return InstrumentListResponse(
        items=[InstrumentRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
        has_next=offset + len(items) < total,
    )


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


@router.get(
    "/instruments/{market_code}/{symbol}/profile",
    response_model=InstrumentProfileRead,
    tags=["instruments"],
    summary="Get instrument profile",
    description="Return instrument master data and recent daily bars.",
)
def get_profile(market_code: str, symbol: str, db: DbSession) -> InstrumentProfileRead:
    profile = get_instrument_profile(db, market_code=market_code, symbol=symbol)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该证券。")
    instrument, daily_bars = profile
    return InstrumentProfileRead(
        instrument=InstrumentRead.model_validate(instrument),
        daily_bars=[DailyBarRead.model_validate(bar) for bar in daily_bars],
    )
