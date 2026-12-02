from calendar import monthrange
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.application.financial_objects import instrument_research_identity
from app.application.program_runs import ExecutionNotFoundError
from app.db.session import get_db
from app.domain.financial_objects import (
    BEIJING_STOCK_MESSAGE,
    OBJECT_CAPABILITIES,
    FinancialObjectRead,
    FinancialObjectRole,
    InstrumentResearchIdentity,
    ObjectKind,
    financial_object,
    is_beijing_exchange_index,
    is_beijing_stock,
)
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.models import (
    CorporateAction,
    Instrument,
    InstrumentIdentifier,
    Market,
    MarketCalendar,
    MarketRule,
    MarketSession,
)
from app.schemas.market import (
    CorporateActionRead,
    DailyBarRead,
    InstrumentDataFreshnessRead,
    InstrumentIdentifierRead,
    InstrumentListResponse,
    InstrumentProfileRead,
    InstrumentRead,
    MarketCalendarRead,
    MarketRead,
    MarketRuleRead,
    MarketSessionRead,
)
from app.services.market import (
    UnsupportedBeijingIndexError,
    UnsupportedBeijingStockError,
    check_instrument_detail_scope,
    count_instruments,
    get_instrument_by_market_symbol,
    get_instrument_profile,
    get_market_by_code,
    list_corporate_actions,
    list_instrument_identifiers,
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
    Query(description="按市场、代码或名称排序；前缀 '-' 表示降序。"),
]
CalendarMonth = Annotated[
    str | None,
    Query(
        pattern=r"^\d{4}-\d{2}$",
        description="YYYY-MM 格式的日历月份；提供后会自动确定起止日期。",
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
    summary="列出市场",
    description="返回已配置的市场及其交易所。",
)
def get_markets(db: DbSession) -> list[Market]:
    return list_markets(db)


@router.get(
    "/markets/{market_code}",
    response_model=MarketRead,
    tags=["markets"],
    summary="获取市场",
    description="按市场代码返回单个市场。",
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
    summary="列出市场交易日历",
    description="返回市场交易日历记录，可按日期范围筛选。",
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
    summary="列出市场交易时段",
    description="返回指定市场配置的交易时段。",
)
def get_market_sessions(market_code: str, db: DbSession) -> list[MarketSession]:
    require_market(db, market_code)
    return list_market_sessions(db, market_code)


@router.get(
    "/markets/{market_code}/rules",
    response_model=list[MarketRuleRead],
    tags=["markets"],
    summary="列出市场规则",
    description="返回市场规则版本，可筛选指定交易日生效的规则。",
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


def _instrument_read(instrument: Instrument) -> InstrumentRead:
    result = InstrumentRead.model_validate(instrument)
    if result.research_object.kind == "stock":
        suffix = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ"}.get(result.exchange.code.upper())
        if suffix:
            code = result.symbol.split(".", 1)[0]
            result.listing_board = stock_listing_board(f"{code}.{suffix}")
    return result


def _require_detail_instrument(instrument: Instrument | None, symbol: str = "") -> Instrument:
    if instrument is None:
        if is_beijing_stock(symbol) and not is_beijing_exchange_index(symbol):
            raise HTTPException(status_code=422, detail=BEIJING_STOCK_MESSAGE)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该证券。")
    try:
        check_instrument_detail_scope(instrument)
    except UnsupportedBeijingStockError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except UnsupportedBeijingIndexError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return instrument


@router.get(
    "/instruments",
    response_model=InstrumentListResponse,
    tags=["instruments"],
    summary="列出登记证券与指数",
    description="按对象角色、类型、市场和自由文本查询登记对象。",
)
def get_instruments(
    db: DbSession,
    market: str | None = None,
    q: str | None = None,
    limit: InstrumentLimit = 100,
    offset: InstrumentOffset = 0,
    sort: InstrumentSort = "market",
    kind: ObjectKind | None = None,
    role: FinancialObjectRole | None = None,
) -> InstrumentListResponse:
    items = list_instruments(
        db,
        market_code=market,
        query=q,
        limit=limit,
        offset=offset,
        sort=sort,
        kind=kind,
        role=role,
    )
    total = count_instruments(db, market_code=market, query=q, kind=kind, role=role)
    return InstrumentListResponse(
        items=[_instrument_read(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
        has_next=offset + len(items) < total,
    )


@router.get("/financial-objects/kinds", tags=["instruments"], summary="读取金融对象能力定义")
def get_financial_object_kinds() -> list[FinancialObjectRead]:
    names: dict[ObjectKind, str] = {
        "company": "企业",
        "stock": "股票",
        "etf": "ETF",
        "fund": "基金",
        "index": "指数",
        "industry": "行业",
        "theme": "题材",
        "universe": "研究对象集合",
        "portfolio": "投资组合",
        "time_series": "时间序列",
        "bond": "债券",
        "depositary_receipt": "存托凭证",
        "other": "待确认类型",
    }
    return [financial_object(kind, "taxonomy", None, names[kind]) for kind in OBJECT_CAPABILITIES]


@router.get(
    "/financial-objects/instruments/{instrument_id}",
    tags=["instruments"],
    summary="读回永久证券标识与历史时点行业关系",
)
def get_instrument_research_identity(
    instrument_id: UUID,
    db: DbSession,
    as_of: date | None = None,
    known_at: datetime | None = None,
) -> InstrumentResearchIdentity:
    instrument = db.get(Instrument, str(instrument_id))
    if instrument is not None:
        _require_detail_instrument(instrument)
    try:
        return instrument_research_identity(db, instrument_id, as_of=as_of, known_at=known_at)
    except ExecutionNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get(
    "/instruments/{market_code}/{symbol}",
    response_model=InstrumentRead,
    tags=["instruments"],
    summary="获取证券",
    description="按市场代码和证券代码返回单个证券。",
)
def get_instrument(
    market_code: str,
    symbol: str,
    db: DbSession,
    as_of: date | None = None,
    known_at_lte: datetime | None = None,
) -> InstrumentRead:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=market_code,
        symbol=symbol,
        as_of=as_of,
        known_at_lte=known_at_lte,
    )
    return _instrument_read(_require_detail_instrument(instrument, symbol))


@router.get(
    "/instruments/{market_code}/{symbol}/profile",
    response_model=InstrumentProfileRead,
    tags=["instruments"],
    summary="获取证券画像",
    description="返回证券主数据和最近日 K 数据。",
)
def get_profile(
    market_code: str,
    symbol: str,
    db: DbSession,
    as_of: date | None = None,
    known_at_lte: datetime | None = None,
) -> InstrumentProfileRead:
    try:
        profile = get_instrument_profile(
            db,
            market_code=market_code,
            symbol=symbol,
            as_of=as_of,
            known_at_lte=known_at_lte,
        )
    except UnsupportedBeijingStockError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except UnsupportedBeijingIndexError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    if profile is None:
        if is_beijing_stock(symbol) and not is_beijing_exchange_index(symbol):
            raise HTTPException(status_code=422, detail=BEIJING_STOCK_MESSAGE)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该证券。")
    instrument, daily_bars, data_freshness, identifiers, corporate_actions = profile
    return InstrumentProfileRead(
        instrument=_instrument_read(instrument),
        daily_bars=[DailyBarRead.model_validate(bar) for bar in daily_bars],
        data_freshness=InstrumentDataFreshnessRead.model_validate(data_freshness),
        identifiers=[
            InstrumentIdentifierRead.model_validate(identifier) for identifier in identifiers
        ],
        corporate_actions=[
            CorporateActionRead.model_validate(action) for action in corporate_actions
        ],
    )


@router.get(
    "/instruments/{market_code}/{symbol}/identifiers",
    response_model=list[InstrumentIdentifierRead],
    tags=["instruments"],
    summary="列出证券标识历史",
    description="按永久 instrument_id 返回 ticker、provider symbol 和全球标识的有效期历史。",
)
def get_instrument_identifiers(
    market_code: str,
    symbol: str,
    db: DbSession,
    as_of: date | None = None,
    known_at_lte: datetime | None = None,
) -> list[InstrumentIdentifier]:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=market_code,
        symbol=symbol,
        as_of=as_of,
        known_at_lte=known_at_lte,
    )
    return list_instrument_identifiers(
        db, instrument_id=_require_detail_instrument(instrument, symbol).id
    )


@router.get(
    "/instruments/{market_code}/{symbol}/corporate-actions",
    response_model=list[CorporateActionRead],
    tags=["instruments"],
    summary="列出证券公司行动",
    description="返回在指定已知时点可见的公司行动最新修订版本。",
)
def get_instrument_corporate_actions(
    market_code: str,
    symbol: str,
    db: DbSession,
    as_of: date | None = None,
    known_at_lte: datetime | None = None,
    ex_date_from: date | None = None,
    ex_date_to: date | None = None,
) -> list[CorporateAction]:
    instrument = get_instrument_by_market_symbol(
        db,
        market_code=market_code,
        symbol=symbol,
        as_of=as_of,
        known_at_lte=known_at_lte,
    )
    return list_corporate_actions(
        db,
        instrument_id=_require_detail_instrument(instrument, symbol).id,
        known_at_lte=known_at_lte,
        ex_date_from=ex_date_from,
        ex_date_to=ex_date_to,
    )
