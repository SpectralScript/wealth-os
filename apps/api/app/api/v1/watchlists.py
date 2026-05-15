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
    WatchlistRead,
)
from app.services.watchlist import (
    create_watchlist,
    create_watchlist_item,
    delete_watchlist_item,
    get_watchlist,
    list_watchlists,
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
    summary="List watchlists",
    description="Return watchlists owned by the current user.",
)
def get_watchlists(current_user: CurrentUser, db: DbSession) -> list[Watchlist]:
    return list_watchlists(db, current_user.id)


@router.post(
    "",
    response_model=WatchlistRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create watchlist",
    description="Create a watchlist owned by the current user.",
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
    summary="Add watchlist item",
    description="Add an instrument to a watchlist owned by the current user.",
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


@router.delete(
    "/{watchlist_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete watchlist item",
    description="Remove an instrument from a watchlist owned by the current user.",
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
