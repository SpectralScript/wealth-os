from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Instrument, Market, MarketCalendar, MarketRule


def get_open_trade_dates(db: Session, market: str, start_date: date, end_date: date) -> list[date]:
    return list(
        db.scalars(
            select(MarketCalendar.trade_date)
            .join(MarketCalendar.market)
            .where(
                Market.code == market,
                MarketCalendar.trade_date >= start_date,
                MarketCalendar.trade_date <= end_date,
                MarketCalendar.is_open.is_(True),
            )
            .order_by(MarketCalendar.trade_date)
        )
    )


def get_instrument_rule_snapshot(
    db: Session,
    market: str,
    symbol: str,
    trade_date: date,
) -> dict[str, object]:
    instrument = get_instrument(db, market, symbol)
    if instrument is None:
        return {"lot_size": 100, "price_limit_pct": "0.10", "t_plus": 1}

    snapshot: dict[str, object] = {"lot_size": instrument.lot_size, "t_plus": 1}
    rules = list(
        db.scalars(
            select(MarketRule)
            .join(MarketRule.market)
            .where(
                Market.code == market,
                MarketRule.effective_from <= trade_date,
                (MarketRule.effective_to.is_(None)) | (MarketRule.effective_to >= trade_date),
                (MarketRule.exchange_id.is_(None))
                | (MarketRule.exchange_id == instrument.exchange_id),
            )
            .order_by(MarketRule.exchange_id.is_(None), MarketRule.effective_from)
        )
    )
    for rule in rules:
        snapshot.update(rule.rules)
    snapshot["lot_size"] = instrument.lot_size
    snapshot.setdefault("price_limit_pct", "0.10")
    snapshot.setdefault("t_plus", 1)
    return snapshot


def get_lot_size(db: Session, market: str, symbol: str) -> int:
    instrument = get_instrument(db, market, symbol)
    if instrument is None:
        return 100
    return instrument.lot_size


def is_price_limited(
    previous_close: Decimal,
    open_price: Decimal,
    direction: str,
    price_limit_pct: Decimal,
) -> bool:
    if previous_close <= 0 or price_limit_pct <= 0:
        return False
    if direction == "buy":
        limit_up = previous_close * (Decimal("1") + price_limit_pct)
        return open_price >= limit_up
    if direction == "sell":
        limit_down = previous_close * (Decimal("1") - price_limit_pct)
        return open_price <= limit_down
    return False


def get_instrument(db: Session, market: str, symbol: str) -> Instrument | None:
    return db.scalar(
        select(Instrument)
        .join(Instrument.market)
        .where(Market.code == market, Instrument.symbol == symbol)
    )
