from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import require_market_viewer
from app.api.dependencies.market_trend import get_market_trend_settings
from app.api.v1.auth import get_current_user
from app.application.program_runs import ExecutionNotFoundError
from app.application.strategy_watch import StrategyWatch
from app.db.session import get_db
from app.domain.strategy_routing import SubStrategyCode
from app.domain.strategy_watch import StrategyWatchAdd, StrategyWatchRead
from app.infrastructure.wealth_quant.market_stock_group import (
    STOCK_GROUP_INDICATOR_WARMUP,
    project_stock_group_indicators,
    read_stock_group_market,
)
from app.models import User, Watchlist, WatchlistItem
from app.schemas.market_stock_group import StockGroupMarketRead
from app.schemas.market_trend import MarketTrendParameters
from app.schemas.watchlist import (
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


def require_watchlist(
    db: Session, user_id: str, watchlist_id: str, *, lock: bool = False
) -> Watchlist:
    watchlist = get_watchlist(db, user_id=user_id, watchlist_id=watchlist_id, lock=lock)
    if watchlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该自选股列表。")
    return watchlist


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
def get_watchlists(current_user: CurrentUser, db: DbSession) -> list[Watchlist]:
    groups = list_watchlists(db, current_user.id)
    if groups and groups[0].is_default:
        return groups
    if ensure_default_watchlist(db, current_user.id):
        db.commit()
    return list_watchlists(db, current_user.id)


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
) -> Watchlist:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    try:
        update_watchlist(watchlist, payload)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该自选股列表名称已存在。") from exc
    db.refresh(watchlist)
    return watchlist


@router.delete("/{watchlist_id}", status_code=204, summary="删除自选股组")
def delete_watchlist(watchlist_id: str, current_user: CurrentUser, db: DbSession) -> Response:
    watchlist = require_watchlist(db, current_user.id, watchlist_id, lock=True)
    if watchlist.is_default:
        raise HTTPException(status_code=409, detail="默认股组「自选股」不可删除。")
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
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
    period: Annotated[int, Query(ge=1, le=120)] = 60,
) -> StockGroupMarketRead:
    watchlist = require_watchlist(db, current_user.id, watchlist_id)
    symbols = tuple(
        sorted(
            {
                symbol
                for item in watchlist.items
                if (symbol := watchlist_stock_symbol(item)) is not None
            }
        )
    )
    if trend is None:
        return read_stock_group_market(symbols, period)
    market = read_stock_group_market(symbols, period + STOCK_GROUP_INDICATOR_WARMUP)
    return project_stock_group_indicators(market, trend, period)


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
