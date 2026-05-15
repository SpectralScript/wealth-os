from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import User, Watchlist, WatchlistItem
from app.schemas.watchlist import (
    WatchlistCreate,
    WatchlistItemCreate,
    WatchlistItemRead,
    WatchlistItemUpdate,
    WatchlistRead,
)
from app.services.watchlist import (
    create_watchlist,
    create_watchlist_item,
    delete_watchlist_item,
    get_watchlist,
    get_watchlist_item,
    list_watchlists,
    update_watchlist_item,
    watchlist_item_exists,
    watchlist_name_exists,
)

router = APIRouter(prefix="/watchlists", tags=["watchlists"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def require_watchlist(db: Session, user_id: str, watchlist_id: str) -> Watchlist:
    watchlist = get_watchlist(db, user_id=user_id, watchlist_id=watchlist_id)
    if watchlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该自选股列表。")
    return watchlist


@router.get(
    "",
    response_model=list[WatchlistRead],
    summary="列出自选股列表",
    description="返回当前用户拥有的自选股列表。",
)
def get_watchlists(current_user: CurrentUser, db: DbSession) -> list[Watchlist]:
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
    if watchlist_name_exists(db, current_user.id, payload.name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该自选股列表名称已存在。")
    watchlist = create_watchlist(db, current_user.id, payload)
    db.commit()
    db.refresh(watchlist)
    return watchlist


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
    watchlist = require_watchlist(db, current_user.id, watchlist_id)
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
    watchlist = require_watchlist(db, current_user.id, watchlist_id)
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
    watchlist = require_watchlist(db, current_user.id, watchlist_id)
    if not delete_watchlist_item(db, watchlist, item_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该自选股条目。")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
