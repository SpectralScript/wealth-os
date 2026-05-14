from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Exchange, Market, MarketCalendar, MarketRule


def get_market_by_code(db: Session, market_code: str) -> Market | None:
    return db.scalar(select(Market).where(Market.code == market_code))


def get_active_market_rule(
    db: Session,
    market_code: str,
    rule_code: str,
    trade_date: date,
    exchange_code: str | None = None,
) -> MarketRule | None:
    statement = (
        select(MarketRule)
        .join(MarketRule.market)
        .where(
            Market.code == market_code,
            MarketRule.rule_code == rule_code,
            MarketRule.effective_from <= trade_date,
            (MarketRule.effective_to.is_(None)) | (MarketRule.effective_to >= trade_date),
        )
        .order_by(MarketRule.effective_from.desc())
    )
    if exchange_code is not None:
        statement = statement.join(MarketRule.exchange).where(Exchange.code == exchange_code)

    return db.scalar(statement.limit(1))


def is_market_open(db: Session, market_code: str, trade_date: date) -> bool:
    calendar = db.scalar(
        select(MarketCalendar)
        .join(MarketCalendar.market)
        .where(Market.code == market_code, MarketCalendar.trade_date == trade_date)
    )
    return bool(calendar and calendar.is_open)
