from datetime import date, time
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Exchange, Market, MarketRule, MarketSession


class ReferenceMarket(TypedDict):
    code: str
    name: str
    country_code: str
    currency: str
    timezone: str


class ReferenceExchange(TypedDict):
    market_code: str
    code: str
    name: str


class ReferenceSession(TypedDict):
    market_code: str
    name: str
    start_time: time
    end_time: time
    order: int


class ReferenceRule(TypedDict):
    market_code: str
    rule_code: str
    effective_from: date
    effective_to: date | None
    rules: dict[str, object]


REFERENCE_MARKETS: list[ReferenceMarket] = [
    {
        "code": "CN",
        "name": "A Share",
        "country_code": "CN",
        "currency": "CNY",
        "timezone": "Asia/Shanghai",
    },
    {
        "code": "HK",
        "name": "Hong Kong",
        "country_code": "HK",
        "currency": "HKD",
        "timezone": "Asia/Hong_Kong",
    },
]

REFERENCE_EXCHANGES: list[ReferenceExchange] = [
    {"market_code": "CN", "code": "SSE", "name": "Shanghai Stock Exchange"},
    {"market_code": "CN", "code": "SZSE", "name": "Shenzhen Stock Exchange"},
    {"market_code": "HK", "code": "HKEX", "name": "Hong Kong Exchanges"},
]

REFERENCE_SESSIONS: list[ReferenceSession] = [
    {
        "market_code": "CN",
        "name": "continuous_am",
        "start_time": time(9, 30),
        "end_time": time(11, 30),
        "order": 1,
    },
    {
        "market_code": "CN",
        "name": "continuous_pm",
        "start_time": time(13, 0),
        "end_time": time(15, 0),
        "order": 2,
    },
    {
        "market_code": "HK",
        "name": "auction_open",
        "start_time": time(9, 0),
        "end_time": time(9, 30),
        "order": 1,
    },
    {
        "market_code": "HK",
        "name": "continuous_am",
        "start_time": time(9, 30),
        "end_time": time(12, 0),
        "order": 2,
    },
    {
        "market_code": "HK",
        "name": "continuous_pm",
        "start_time": time(13, 0),
        "end_time": time(16, 0),
        "order": 3,
    },
]

REFERENCE_RULES: list[ReferenceRule] = [
    {
        "market_code": "CN",
        "rule_code": "CN_A_T_PLUS_1",
        "effective_from": date(1990, 12, 19),
        "effective_to": None,
        "rules": {
            "settlement_cycle": "T+1",
            "day_trade_allowed": False,
            "default_lot_size": 100,
            "currency": "CNY",
        },
    },
    {
        "market_code": "HK",
        "rule_code": "HK_T_PLUS_0_TRADE",
        "effective_from": date(1990, 1, 1),
        "effective_to": None,
        "rules": {
            "trade_cycle": "T+0",
            "day_trade_allowed": True,
            "default_board_lot": "instrument_specific",
            "currency": "HKD",
        },
    },
]


def seed_reference_markets(db: Session) -> None:
    markets: dict[str, Market] = {}
    for market_payload in REFERENCE_MARKETS:
        market = db.scalar(select(Market).where(Market.code == market_payload["code"]))
        if market is None:
            market = Market(**market_payload)
            db.add(market)
        else:
            market.name = market_payload["name"]
            market.country_code = market_payload["country_code"]
            market.currency = market_payload["currency"]
            market.timezone = market_payload["timezone"]
        markets[market.code] = market

    db.flush()

    for exchange_payload in REFERENCE_EXCHANGES:
        market = markets[exchange_payload["market_code"]]
        exchange = db.scalar(
            select(Exchange).where(
                Exchange.market_id == market.id,
                Exchange.code == exchange_payload["code"],
            )
        )
        if exchange is None:
            db.add(
                Exchange(
                    market=market,
                    code=exchange_payload["code"],
                    name=exchange_payload["name"],
                )
            )
        else:
            exchange.name = exchange_payload["name"]

    for session_payload in REFERENCE_SESSIONS:
        market = markets[session_payload["market_code"]]
        session = db.scalar(
            select(MarketSession).where(
                MarketSession.market_id == market.id,
                MarketSession.name == session_payload["name"],
            )
        )
        if session is None:
            db.add(
                MarketSession(
                    market=market,
                    name=session_payload["name"],
                    start_time=session_payload["start_time"],
                    end_time=session_payload["end_time"],
                    order=session_payload["order"],
                )
            )
        else:
            session.start_time = session_payload["start_time"]
            session.end_time = session_payload["end_time"]
            session.order = session_payload["order"]

    for rule_payload in REFERENCE_RULES:
        market = markets[rule_payload["market_code"]]
        rule = db.scalar(
            select(MarketRule).where(
                MarketRule.market_id == market.id,
                MarketRule.exchange_id.is_(None),
                MarketRule.rule_code == rule_payload["rule_code"],
                MarketRule.effective_from == rule_payload["effective_from"],
            )
        )
        if rule is None:
            db.add(
                MarketRule(
                    market=market,
                    exchange=None,
                    rule_code=rule_payload["rule_code"],
                    effective_from=rule_payload["effective_from"],
                    effective_to=rule_payload["effective_to"],
                    rules=rule_payload["rules"],
                )
            )
        else:
            rule.effective_to = rule_payload["effective_to"]
            rule.rules = rule_payload["rules"]

    db.flush()
