"""复用本人自选清单，为独立策略持久跟踪注册证券。"""

import re
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.application.program_runs import ExecutionNotFoundError
from app.core.time import today_china
from app.domain.financial_objects import (
    BEIJING_STOCK_MESSAGE,
    INSTRUMENT_KINDS,
    is_beijing_stock,
    study_product_matches,
)
from app.domain.strategy_routing import SUB_STRATEGIES_BY_CODE, SubStrategyCode
from app.domain.strategy_watch import StrategyWatchRead, StrategyWatchTargetRead
from app.domain.watchlist_limits import MAX_STOCK_GROUP_SIZE
from app.models.market import Instrument
from app.models.watchlist import Watchlist, WatchlistItem

EXCHANGE_SUFFIX = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ"}


def _unsupported_stock(asset: Instrument) -> bool:
    return INSTRUMENT_KINDS.get(
        asset.instrument_type.strip().lower()
    ) == "stock" and is_beijing_stock(
        asset.symbol,
        asset.exchange.code,
    )


class StrategyWatch:
    def __init__(self, db: Session, owner: str) -> None:
        self.db = db
        self.owner = owner

    def _group(self, strategy: SubStrategyCode, *, lock: bool = False) -> Watchlist | None:
        query = (
            select(Watchlist)
            .options(
                selectinload(Watchlist.items)
                .joinedload(WatchlistItem.instrument)
                .joinedload(Instrument.market),
                selectinload(Watchlist.items)
                .joinedload(WatchlistItem.instrument)
                .joinedload(Instrument.exchange),
            )
            .where(Watchlist.user_id == self.owner, Watchlist.strategy_code == strategy)
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(query.with_for_update() if lock else query)

    @staticmethod
    def _target(strategy: SubStrategyCode, asset: Instrument) -> StrategyWatchTargetRead:
        suffix = EXCHANGE_SUFFIX.get(asset.exchange.code.upper())
        code = asset.symbol.split(".", 1)[0]
        quote = f"{code}.{suffix}" if suffix and re.fullmatch(r"[0-9]{6}", code) else None
        day = today_china()
        return StrategyWatchTargetRead(
            instrument_id=UUID(asset.id),
            market=asset.market.code,
            symbol=asset.symbol,
            quote_symbol=quote,
            name=asset.name,
            eligible=(
                quote is not None
                and asset.market.code.upper() in {"CN", "CN_A"}
                and (asset.listed_on is None or asset.listed_on <= day)
                and (asset.delisted_on is None or day < asset.delisted_on)
                and asset.listing_status not in {"delisted", "pending"}
                and study_product_matches(
                    asset.instrument_type, SUB_STRATEGIES_BY_CODE[strategy].product
                )
            ),
        )

    def read(self, strategy: SubStrategyCode) -> StrategyWatchRead:
        group = self._group(strategy)
        items = sorted(group.items, key=lambda row: (row.created_at, row.id)) if group else ()
        return StrategyWatchRead(
            strategy=strategy,
            targets=[
                self._target(strategy, row.instrument)
                for row in items
                if row.instrument and not _unsupported_stock(row.instrument)
            ],
            capacity=MAX_STOCK_GROUP_SIZE,
        )

    def contains(self, strategy: SubStrategyCode, instrument_id: UUID) -> bool:
        asset = self.db.scalar(
            select(Instrument)
            .join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
            .join(WatchlistItem.watchlist)
            .options(joinedload(Instrument.exchange))
            .where(
                Watchlist.user_id == self.owner,
                Watchlist.strategy_code == strategy,
                Instrument.id == str(instrument_id),
            )
        )
        return asset is not None and not _unsupported_stock(asset)

    def add(self, strategy: SubStrategyCode, instrument_id: UUID) -> StrategyWatchRead:
        # 先查已有记录，允许在重复请求中读取同一标的，即使证券的状态随后改变。
        group = self._group(strategy, lock=True)
        if group and any(row.instrument_id == str(instrument_id) for row in group.items):
            return self.read(strategy)
        asset = self.db.scalar(
            select(Instrument)
            .options(joinedload(Instrument.market), joinedload(Instrument.exchange))
            .where(Instrument.id == str(instrument_id))
        )
        if asset is None:
            raise ExecutionNotFoundError("未找到证券登记。")
        if _unsupported_stock(asset):
            raise ValueError(BEIJING_STOCK_MESSAGE)
        target = self._target(strategy, asset)
        if not target.eligible:
            raise ValueError("请选择符合本策略交易载体的已登记 A 股股票或 ETF。")
        if group is None:
            try:
                with self.db.begin_nested():
                    group = Watchlist(
                        user_id=self.owner,
                        name=f"策略跟踪 · {strategy} · {uuid4().hex}",
                        strategy_code=strategy,
                    )
                    self.db.add(group)
                    self.db.flush()
            except IntegrityError:
                group = self._group(strategy, lock=True)
                if group is None:
                    raise
        if not any(row.instrument_id == str(instrument_id) for row in group.items):
            if len(group.items) >= MAX_STOCK_GROUP_SIZE:
                raise ValueError(f"每个策略最多跟踪 {MAX_STOCK_GROUP_SIZE} 个标的。")
            if any(
                row.market == target.market and row.symbol == target.symbol for row in group.items
            ):
                raise ValueError("该代码已有旧证券的跟踪记录，请先核对并移除旧记录。")
            group.items.append(
                WatchlistItem(
                    instrument_id=asset.id,
                    market=target.market,
                    symbol=target.symbol,
                )
            )
        self.db.commit()
        return self.read(strategy)

    def remove(self, strategy: SubStrategyCode, instrument_id: UUID) -> StrategyWatchRead:
        group = self._group(strategy, lock=True)
        if group:
            group.items = [row for row in group.items if row.instrument_id != str(instrument_id)]
        self.db.commit()
        return self.read(strategy)
