from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Watchlist, WatchlistItem
from app.schemas.watchlist import WatchlistCreate, WatchlistItemCreate, WatchlistItemUpdate


def list_watchlists(db: Session, user_id: str) -> list[Watchlist]:
    return list(
        db.scalars(
            select(Watchlist)
            .options(selectinload(Watchlist.items))
            .where(Watchlist.user_id == user_id)
            .order_by(Watchlist.created_at.asc())
        )
    )


def get_watchlist(db: Session, user_id: str, watchlist_id: str) -> Watchlist | None:
    return db.scalar(
        select(Watchlist)
        .options(selectinload(Watchlist.items))
        .where(Watchlist.id == watchlist_id, Watchlist.user_id == user_id)
    )


def watchlist_name_exists(db: Session, user_id: str, name: str) -> bool:
    return (
        db.scalar(select(Watchlist.id).where(Watchlist.user_id == user_id, Watchlist.name == name))
        is not None
    )


def create_watchlist(db: Session, user_id: str, payload: WatchlistCreate) -> Watchlist:
    watchlist = Watchlist(
        user_id=user_id,
        name=payload.name,
        description=payload.description,
    )
    db.add(watchlist)
    db.flush()
    db.refresh(watchlist)
    return watchlist


def watchlist_item_exists(
    db: Session,
    watchlist_id: str,
    market: str,
    symbol: str,
) -> bool:
    return (
        db.scalar(
            select(WatchlistItem.id).where(
                WatchlistItem.watchlist_id == watchlist_id,
                WatchlistItem.market == market,
                WatchlistItem.symbol == symbol,
            )
        )
        is not None
    )


def create_watchlist_item(
    db: Session,
    watchlist: Watchlist,
    payload: WatchlistItemCreate,
) -> WatchlistItem:
    item = WatchlistItem(
        watchlist=watchlist,
        market=payload.market,
        symbol=payload.symbol,
        note=payload.note,
        priority=payload.priority,
        target_price=payload.target_price,
        stop_loss_price=payload.stop_loss_price,
    )
    db.add(item)
    db.flush()
    db.refresh(item)
    return item


def delete_watchlist_item(
    db: Session,
    watchlist: Watchlist,
    item_id: str,
) -> bool:
    item = db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.id == item_id,
            WatchlistItem.watchlist_id == watchlist.id,
        )
    )
    if item is None:
        return False
    db.delete(item)
    db.flush()
    return True


def get_watchlist_item(
    db: Session,
    watchlist: Watchlist,
    item_id: str,
) -> WatchlistItem | None:
    return db.scalar(
        select(WatchlistItem).where(
            WatchlistItem.id == item_id,
            WatchlistItem.watchlist_id == watchlist.id,
        )
    )


def update_watchlist_item(
    db: Session,
    item: WatchlistItem,
    payload: WatchlistItemUpdate,
) -> WatchlistItem:
    item.note = payload.note
    item.priority = payload.priority
    item.target_price = payload.target_price
    item.stop_loss_price = payload.stop_loss_price
    db.flush()
    db.refresh(item)
    return item
