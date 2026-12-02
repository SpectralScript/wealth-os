import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import Watchlist, WatchlistItem
from app.models.watchlist import DEFAULT_WATCHLIST_NAME
from app.schemas.watchlist import (
    MAX_STOCK_GROUP_SIZE,
    WatchlistCreate,
    WatchlistItemCreate,
    WatchlistItemUpdate,
    WatchlistUpdate,
)


def ensure_default_watchlist(db: Session, user_id: str) -> bool:
    default_id = select(Watchlist.id).where(
        Watchlist.user_id == user_id, Watchlist.name == DEFAULT_WATCHLIST_NAME
    )
    if db.scalar(default_id) is not None:
        return False
    try:
        with db.begin_nested():
            db.add(Watchlist(user_id=user_id, name=DEFAULT_WATCHLIST_NAME))
            db.flush()
    except IntegrityError:
        # 同一账户并发打开页面时，保留先创建的股组及其标识。
        if db.scalar(default_id) is None:
            raise
        return False
    return True


def list_watchlists(db: Session, user_id: str) -> list[Watchlist]:
    return list(
        db.scalars(
            select(Watchlist)
            .options(selectinload(Watchlist.items))
            .where(Watchlist.user_id == user_id, Watchlist.strategy_code.is_(None))
            .order_by(
                (Watchlist.name == DEFAULT_WATCHLIST_NAME).desc(),
                Watchlist.created_at,
                Watchlist.id,
            )
        )
    )


def get_watchlist(
    db: Session, user_id: str, watchlist_id: str, *, lock: bool = False
) -> Watchlist | None:
    query = (
        select(Watchlist)
        .options(selectinload(Watchlist.items))
        .where(
            Watchlist.id == watchlist_id,
            Watchlist.user_id == user_id,
            Watchlist.strategy_code.is_(None),
        )
    )
    return db.scalar(query.with_for_update() if lock else query)


def create_watchlist(db: Session, user_id: str, payload: WatchlistCreate) -> Watchlist:
    if payload.name == DEFAULT_WATCHLIST_NAME:
        raise ValueError("「自选股」是系统保留名称，请使用其他名称。")
    watchlist = Watchlist(
        user_id=user_id,
        name=payload.name,
        description=payload.description,
        items=[
            WatchlistItem(market="CN", symbol=symbol)
            for symbol in dict.fromkeys(payload.stock_symbols)
        ],
    )
    db.add(watchlist)
    db.flush()
    db.refresh(watchlist)
    return watchlist


def watchlist_stock_symbol(item: WatchlistItem) -> str | None:
    symbol = item.symbol.strip().upper()
    if symbol.endswith(".SS"):
        symbol = symbol[:-3] + ".SH"
    if item.market.upper() in {"CN", "CN_A"} and re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", symbol):
        return symbol
    return None


def update_watchlist(watchlist: Watchlist, payload: WatchlistUpdate) -> None:
    """按显式增删更新成分，保留其他条目及已有跟踪备注。"""
    if payload.name is not None and payload.name != watchlist.name:
        if watchlist.is_default:
            raise ValueError("默认股组「自选股」的名称固定。")
        if payload.name == DEFAULT_WATCHLIST_NAME:
            raise ValueError("「自选股」是系统保留名称，请使用其他名称。")
    removed = set(payload.remove_item_ids)
    kept = [item for item in watchlist.items if item.id not in removed]
    existing = {symbol for item in kept if (symbol := watchlist_stock_symbol(item)) is not None}
    additions = [
        symbol for symbol in dict.fromkeys(payload.add_stock_symbols) if symbol not in existing
    ]
    if additions and len(existing) + len(additions) > MAX_STOCK_GROUP_SIZE:
        raise ValueError(f"每个股组最多 {MAX_STOCK_GROUP_SIZE} 只 A 股。")
    if payload.name is not None:
        watchlist.name = payload.name
    watchlist.items = kept + [
        WatchlistItem(
            market="CN", symbol=symbol, display_name=payload.stock_display_names.get(symbol)
        )
        for symbol in additions
    ]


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
