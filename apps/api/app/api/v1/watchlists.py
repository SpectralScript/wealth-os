from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Path,
    Query,
    Response,
    status,
)
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import require_market_viewer
from app.api.dependencies.market_stock_scope import (
    require_supported_market_index,
    require_supported_market_stock,
)
from app.api.dependencies.market_trend import get_market_trend_settings
from app.api.v1.auth import get_current_user
from app.application.program_runs import ExecutionNotFoundError
from app.application.strategy_watch import StrategyWatch
from app.core.time import now_china
from app.db.session import get_db
from app.domain.financial_objects import has_only_beijing_stocks, is_beijing_stock
from app.domain.strategy_routing import SubStrategyCode
from app.domain.strategy_watch import StrategyWatchAdd, StrategyWatchRead
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.market_board_index import read_board_snapshot_index
from app.infrastructure.wealth_quant.market_board_scope import beijing_only_boards
from app.infrastructure.wealth_quant.market_breadth import (
    read_market_breadth,
    refresh_market_breadth,
)
from app.infrastructure.wealth_quant.market_chart import ChartBarPeriod
from app.infrastructure.wealth_quant.market_stock_group import (
    STOCK_GROUP_INDICATOR_WARMUP,
    aggregate_stock_group_market,
    project_stock_group_indicators,
    project_stock_group_price_history,
    read_stock_group_market,
)
from app.infrastructure.wealth_quant.market_stock_group_structure import read_stock_group_structure
from app.models import MarketFavorite, User, Watchlist, WatchlistItem
from app.schemas.instrument_market_details import (
    InstrumentMarketConstituentRead,
    InstrumentMarketDetailRead,
)
from app.schemas.market_stock_group import (
    BoardIndexWeighting,
    StockGroupMarketRead,
    StockGroupStructureRead,
)
from app.schemas.market_trend import MarketTrendParameters
from app.schemas.stock_listing import StockListingBoard
from app.schemas.watchlist import (
    MarketFavoriteCreate,
    MarketFavoriteKind,
    MarketFavoriteRead,
    WatchlistCreate,
    WatchlistItemCreate,
    WatchlistItemRead,
    WatchlistItemUpdate,
    WatchlistRead,
    WatchlistUpdate,
)
from app.services.watchlist import (
    create_watchlist,
    create_watchlist_item,
    delete_watchlist_item,
    ensure_default_watchlist,
    get_watchlist,
    get_watchlist_item,
    list_watchlists,
    update_watchlist,
    update_watchlist_item,
    watchlist_item_exists,
    watchlist_stock_symbol,
)

router = APIRouter(prefix="/watchlists", tags=["watchlists"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
FavoriteSymbol = Annotated[str, Path(max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]


def _favorite_symbol(kind: MarketFavoriteKind, symbol: str) -> str:
    return symbol.lower() if kind in {"stock-group", "market-board"} else symbol.upper()


def require_watchlist(
    db: Session, user_id: str, watchlist_id: str, *, lock: bool = False
) -> Watchlist:
    watchlist = get_watchlist(db, user_id=user_id, watchlist_id=watchlist_id, lock=lock)
    if watchlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该自选股列表。")
    return watchlist


@router.get(
    "/market-favorites", response_model=list[MarketFavoriteRead], summary="列出本人收藏的行情对象",
)
def get_market_favorites(current_user: CurrentUser, db: DbSession) -> list[MarketFavorite]:
    source = enabled_tushare_source()
    excluded = beijing_only_boards(source) if source else set()
    excluded_groups = {
        group.id for group in list_watchlists(db, current_user.id)
        if not group.is_default and has_only_beijing_stocks(_stock_symbols(group))
    }
    return list(db.scalars(
        select(MarketFavorite).where(
            MarketFavorite.user_id == current_user.id,
            ~or_(
                and_(MarketFavorite.kind == "index", MarketFavorite.symbol.like("899%.BJ")),
                and_(
                    MarketFavorite.kind.in_(("index", "industry", "theme")),
                    MarketFavorite.symbol.in_(excluded),
                ),
                and_(
                    MarketFavorite.kind == "stock-group", MarketFavorite.symbol.in_(excluded_groups)
                ),
                and_(MarketFavorite.kind == "market-board", MarketFavorite.symbol == "beijing"),
            ),
        )
        .order_by(MarketFavorite.created_at.desc(), MarketFavorite.kind, MarketFavorite.symbol)
    ))


@router.put(
    "/market-favorites/{kind}/{symbol}",
    response_model=MarketFavoriteRead, summary="收藏行情对象",
)
def put_market_favorite(
    kind: MarketFavoriteKind, symbol: FavoriteSymbol, payload: MarketFavoriteCreate,
    current_user: CurrentUser, db: DbSession,
) -> MarketFavorite:
    symbol = _favorite_symbol(kind, symbol)
    require_supported_market_stock(kind, symbol)
    if kind in {"index", "industry", "theme", "market-board"}:
        source = enabled_tushare_source()
        require_supported_market_index(
            "899050.BJ" if kind == "market-board" and symbol == "beijing" else symbol,
            beijing_only_boards(source) if source else set(),
        )
    name = payload.name
    if kind == "stock-group":
        group = require_watchlist(db, current_user.id, symbol, lock=True)
        if group.is_default:
            raise HTTPException(status_code=422, detail="可在自选页直接查看默认自选股。")
        _require_board_members(_stock_symbols(group))
        name = group.name
    if kind == "equal-weight" and symbol != "CN-A-EW":
        raise HTTPException(status_code=422, detail="未知的全市场等权指数。")
    if kind == "market-board" and symbol not in {board.value for board in StockListingBoard}:
        raise HTTPException(status_code=422, detail="未知的上市板块。")
    key = (current_user.id, kind, symbol)
    if (favorite := db.get(MarketFavorite, key)) is not None:
        return favorite
    try:
        with db.begin_nested():
            favorite = MarketFavorite(user_id=current_user.id, kind=kind, symbol=symbol, name=name)
            db.add(favorite)
            db.flush()
    except IntegrityError:
        # 重复收藏视为成功，并保留首次收藏时间。
        if (favorite := db.get(MarketFavorite, key)) is None:
            raise
    db.commit()
    return favorite


@router.delete("/market-favorites/{kind}/{symbol}", status_code=204, summary="移出本人自选")
def delete_market_favorite(
    kind: MarketFavoriteKind, symbol: FavoriteSymbol, current_user: CurrentUser, db: DbSession,
) -> Response:
    symbol = _favorite_symbol(kind, symbol)
    db.execute(delete(MarketFavorite).where(
        MarketFavorite.user_id == current_user.id, MarketFavorite.kind == kind,
        MarketFavorite.symbol == symbol,
    ))
    db.commit()
    return Response(status_code=204)


@router.get("/strategies/{strategy}", summary="读取本人子策略的跟踪证券")
def get_strategy_watch(
    strategy: SubStrategyCode, current_user: CurrentUser, db: DbSession
) -> StrategyWatchRead:
    return StrategyWatch(db, current_user.id).read(strategy)


@router.post("/strategies/{strategy}/items", summary="向本人子策略添加登记证券")
def add_strategy_watch(
    strategy: SubStrategyCode, payload: StrategyWatchAdd, current_user: CurrentUser, db: DbSession
) -> StrategyWatchRead:
    try:
        return StrategyWatch(db, current_user.id).add(strategy, payload.instrument_id)
    except ExecutionNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.delete("/strategies/{strategy}/items/{instrument_id}", summary="停止跟踪本人子策略的证券")
def remove_strategy_watch(
    strategy: SubStrategyCode, instrument_id: UUID, current_user: CurrentUser, db: DbSession
) -> StrategyWatchRead:
    return StrategyWatch(db, current_user.id).remove(strategy, instrument_id)


@router.get(
    "",
    response_model=list[WatchlistRead],
    summary="列出自选股列表",
    description="返回当前用户拥有的自选股列表。",
)
def get_watchlists(current_user: CurrentUser, db: DbSession) -> list[WatchlistRead]:
    groups = list_watchlists(db, current_user.id)
    if (not groups or not groups[0].is_default) and ensure_default_watchlist(db, current_user.id):
        db.commit()
        groups = list_watchlists(db, current_user.id)
    return [
        _read_watchlist(group) for group in groups
        if group.is_default or not has_only_beijing_stocks(_stock_symbols(group))
    ]


def _read_watchlist(group: Watchlist) -> WatchlistRead:
    result = WatchlistRead.model_validate(group)
    if group.is_default:
        result.items = [
            row for row in result.items
            if row.market.upper() not in {"CN", "CN_A"} or not is_beijing_stock(row.symbol)
        ]
    return result


def _stock_symbols(watchlist: Watchlist) -> tuple[str, ...]:
    return tuple(
        sorted({symbol for item in watchlist.items if (symbol := watchlist_stock_symbol(item))
                and (not watchlist.is_default or not is_beijing_stock(symbol))})
    )


def _require_board_members(symbols: tuple[str, ...]) -> None:
    if has_only_beijing_stocks(symbols):
        raise HTTPException(status_code=404, detail="该板块或指数暂无可用行情。")


@router.get(
    "/market-structure",
    dependencies=[Depends(require_market_viewer)],
    summary="查看本人股票分组的收益、广度、排名和轮动",
)
def get_watchlist_market_structure(
    current_user: CurrentUser, db: DbSession
) -> StockGroupStructureRead:
    groups = list_watchlists(db, current_user.id)
    return read_stock_group_structure(
        tuple(
            (group.id, group.name, members)
            for group in groups if not group.is_default
            for members in (_stock_symbols(group),) if not has_only_beijing_stocks(members)
        )
    )


@router.post(
    "",
    response_model=WatchlistRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建自选股列表",
    description="创建归当前用户所有的自选股列表。",
)
def post_watchlist(
    payload: WatchlistCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> Watchlist:
    _require_board_members(tuple(payload.stock_symbols))
    try:
        watchlist = create_watchlist(db, current_user.id, payload)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该自选股列表名称已存在。") from exc
    db.refresh(watchlist)
    return watchlist


@router.patch("/{watchlist_id}", response_model=WatchlistRead, summary="编辑自选股组")
def patch_watchlist(
    watchlist_id: str, payload: WatchlistUpdate, current_user: CurrentUser, db: DbSession
) -> WatchlistRead:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    if watchlist.is_default:
        for added in payload.add_stock_symbols:
            require_supported_market_stock("stock", added)
    elif payload.add_stock_symbols or payload.remove_item_ids:
        removed = set(payload.remove_item_ids)
        updated_symbols = {
            symbol for item in watchlist.items
            if item.id not in removed and (symbol := watchlist_stock_symbol(item))
        } | set(payload.add_stock_symbols)
        _require_board_members(tuple(updated_symbols))
    try:
        update_watchlist(watchlist, payload)
        if payload.name is not None and not watchlist.is_default:
            db.execute(update(MarketFavorite).where(
                MarketFavorite.user_id == current_user.id, MarketFavorite.kind == "stock-group",
                MarketFavorite.symbol == watchlist.id,
            ).values(name=watchlist.name))
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该自选股列表名称已存在。") from exc
    db.refresh(watchlist)
    return _read_watchlist(watchlist)


@router.delete("/{watchlist_id}", status_code=204, summary="删除自选股组")
def delete_watchlist(watchlist_id: str, current_user: CurrentUser, db: DbSession) -> Response:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    if watchlist.is_default:
        raise HTTPException(status_code=409, detail="默认股组「自选股」不可删除。")
    db.execute(delete(MarketFavorite).where(
        MarketFavorite.user_id == current_user.id, MarketFavorite.kind == "stock-group",
        MarketFavorite.symbol == watchlist.id,
    ))
    db.delete(watchlist)
    db.commit()
    return Response(status_code=204)


@router.get(
    "/{watchlist_id}/market",
    response_model=StockGroupMarketRead,
    dependencies=[Depends(require_market_viewer)],
    summary="查看自选股组等权指数与当日行情",
)
def get_watchlist_market(
    watchlist_id: str,
    current_user: CurrentUser,
    db: DbSession,
    background_tasks: BackgroundTasks,
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
    period: Annotated[int, Query(ge=1, le=120)] = 60,
    bar_period: ChartBarPeriod = "day",
    include_price_history: bool = False,
    before: date | None = None,
    as_of: date | None = None,
    weighting: BoardIndexWeighting = "equal",
) -> StockGroupMarketRead:
    watchlist = require_watchlist(db, current_user.id, watchlist_id)
    symbols = _stock_symbols(watchlist)
    _require_board_members(symbols)
    if (
        weighting == "equal" and trend is None and bar_period == "day" and not include_price_history
        and before is None and as_of is None
    ):
        return read_stock_group_market(symbols, period)
    if weighting == "price":
        source = enabled_tushare_source()
        if source is None:
            return StockGroupMarketRead(status="unconfigured", weighting=weighting)
        market = read_board_snapshot_index(
            source, frozenset(symbols), now_china().date(), as_of, weighting,
        )
        if market.status in {"incomplete", "unavailable"}:
            _, refresh = read_market_breadth()
            if refresh:
                background_tasks.add_task(refresh_market_breadth)
    else:
        market = (
            read_stock_group_market(symbols, period + STOCK_GROUP_INDICATOR_WARMUP, as_of=as_of)
            if as_of is not None
            else read_stock_group_market(symbols, period + STOCK_GROUP_INDICATOR_WARMUP)
        )
    if bar_period != "day":
        market = aggregate_stock_group_market(market, bar_period)
    elif include_price_history:
        market = project_stock_group_price_history(market)
    return project_stock_group_indicators(market, trend, period, before=before)


@router.get(
    "/{watchlist_id}/constituents",
    dependencies=[Depends(require_market_viewer)],
    summary="查看本人股票分组的自定义成分及当日等权系数",
)
def get_watchlist_constituents(
    watchlist_id: str, current_user: CurrentUser, db: DbSession
) -> InstrumentMarketDetailRead:
    watchlist = require_watchlist(db, current_user.id, watchlist_id)
    symbols = _stock_symbols(watchlist)
    _require_board_members(symbols)
    market = read_stock_group_market(symbols, 1)
    quotes = {item.symbol: item for item in market.members}
    count = market.valid_members
    constituents = []
    for symbol in symbols:
        item = quotes.get(symbol)
        constituents.append(
            InstrumentMarketConstituentRead(
                symbol=symbol,
                name=item.name if item else None,
                listing_board=item.listing_board if item else None,
                weight=1 / count if item and item.return_ratio is not None and count else None,
            )
        )
    return InstrumentMarketDetailRead(
        source="WealthQuant",
        status="ok" if symbols else "empty",
        observation_date=market.trade_date,
        constituent_count=len(symbols),
        constituent_basis="stock_group",
        constituents=constituents,
    )


@router.post(
    "/{watchlist_id}/items",
    response_model=WatchlistItemRead,
    status_code=status.HTTP_201_CREATED,
    summary="添加自选股条目",
    description="向当前用户拥有的自选股列表添加证券。",
)
def post_watchlist_item(
    watchlist_id: str,
    payload: WatchlistItemCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> WatchlistItem:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    if watchlist.is_default and payload.market.upper() in {"CN", "CN_A"}:
        require_supported_market_stock("stock", payload.symbol)
    if watchlist_item_exists(db, watchlist.id, payload.market, payload.symbol):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该证券已在自选股列表中。")
    item = create_watchlist_item(db, watchlist, payload)
    db.commit()
    db.refresh(item)
    return item


@router.patch(
    "/{watchlist_id}/items/{item_id}",
    response_model=WatchlistItemRead,
    summary="更新自选股条目",
    description="更新当前用户拥有的自选股条目的备注、优先级和价格阈值。",
)
def patch_watchlist_item(
    watchlist_id: str,
    item_id: str,
    payload: WatchlistItemUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> WatchlistItem:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    item = get_watchlist_item(db, watchlist, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该自选股条目。")
    updated = update_watchlist_item(db, item, payload)
    db.commit()
    db.refresh(updated)
    return updated


@router.delete(
    "/{watchlist_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除自选股条目",
    description="从当前用户拥有的自选股列表移除证券。",
)
def delete_item(
    watchlist_id: str,
    item_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    if not delete_watchlist_item(db, watchlist, item_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该自选股条目。")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
