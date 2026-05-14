from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Exchange, Instrument, Market, MarketCalendar, MarketRule, MarketSession


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def seed_market_api_fixture(db: Session) -> None:
    cn = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
    hk = Market(code="HK", name="Hong Kong", currency="HKD", timezone="Asia/Hong_Kong")
    sse = Exchange(code="SSE", market=cn, name="Shanghai Stock Exchange")
    hkex = Exchange(code="HKEX", market=hk, name="Hong Kong Exchanges")
    db.add_all(
        [
            cn,
            hk,
            sse,
            hkex,
            Instrument(
                market=cn,
                exchange=sse,
                symbol="600000.SS",
                name="Pudong Development Bank",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
            ),
            Instrument(
                market=hk,
                exchange=hkex,
                symbol="00700.HK",
                name="Tencent Holdings",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
            ),
            MarketCalendar(
                market=cn,
                trade_date=date(2026, 5, 14),
                is_open=True,
                note="regular trading day",
            ),
            MarketCalendar(
                market=cn,
                trade_date=date(2026, 5, 15),
                is_open=False,
                note="holiday",
            ),
            MarketSession(
                market=cn,
                name="continuous_am",
                start_time=time(9, 30),
                end_time=time(11, 30),
                order=1,
            ),
            MarketRule(
                market=cn,
                exchange=sse,
                rule_code="CN_A_MAIN_PRICE_LIMIT",
                effective_from=date(2025, 1, 1),
                effective_to=date(2025, 12, 31),
                rules={"price_limit_pct": 0.1},
            ),
            MarketRule(
                market=cn,
                exchange=sse,
                rule_code="CN_A_MAIN_PRICE_LIMIT",
                effective_from=date(2026, 1, 1),
                effective_to=None,
                rules={"price_limit_pct": 0.2},
            ),
        ]
    )
    db.commit()


def test_market_master_data_models_persist() -> None:
    with build_session() as db:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="Pudong Development Bank",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        calendar = MarketCalendar(
            market=market,
            trade_date=date(2026, 5, 14),
            is_open=True,
            note="regular trading day",
        )
        session = MarketSession(
            market=market,
            name="continuous_am",
            start_time=time(9, 30),
            end_time=time(11, 30),
            order=1,
        )
        rule = MarketRule(
            market=market,
            exchange=exchange,
            rule_code="CN_A_MAIN_PRICE_LIMIT",
            effective_from=date(2026, 1, 1),
            effective_to=None,
            rules={"price_limit_pct": 0.1, "t_plus": 1, "lot_size": 100},
        )
        db.add_all([market, exchange, instrument, calendar, session, rule])
        db.commit()

        stored = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SS"))

    assert stored is not None
    assert stored.market.code == "CN"
    assert stored.exchange.code == "SSE"
    assert stored.lot_size == 100


def test_get_active_market_rule_selects_by_trade_date() -> None:
    from app.services.market import get_active_market_rule

    with build_session() as db:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
        db.add_all(
            [
                market,
                exchange,
                MarketRule(
                    market=market,
                    exchange=exchange,
                    rule_code="CN_A_MAIN_PRICE_LIMIT",
                    effective_from=date(2025, 1, 1),
                    effective_to=date(2025, 12, 31),
                    rules={"price_limit_pct": 0.1},
                ),
                MarketRule(
                    market=market,
                    exchange=exchange,
                    rule_code="CN_A_MAIN_PRICE_LIMIT",
                    effective_from=date(2026, 1, 1),
                    effective_to=None,
                    rules={"price_limit_pct": 0.2},
                ),
            ]
        )
        db.commit()

        active_rule = get_active_market_rule(
            db,
            market_code="CN",
            rule_code="CN_A_MAIN_PRICE_LIMIT",
            trade_date=date(2026, 5, 14),
            exchange_code="SSE",
        )

    assert active_rule is not None
    assert active_rule.rules == {"price_limit_pct": 0.2}


def test_is_market_open_uses_calendar_date() -> None:
    from app.services.market import is_market_open

    with build_session() as db:
        market = Market(code="HK", name="Hong Kong", currency="HKD", timezone="Asia/Hong_Kong")
        db.add_all(
            [
                market,
                MarketCalendar(
                    market=market,
                    trade_date=date(2026, 5, 14),
                    is_open=True,
                    note="regular trading day",
                ),
                MarketCalendar(
                    market=market,
                    trade_date=date(2026, 5, 15),
                    is_open=False,
                    note="holiday",
                ),
            ]
        )
        db.commit()

        open_day = is_market_open(db, market_code="HK", trade_date=date(2026, 5, 14))
        closed_day = is_market_open(db, market_code="HK", trade_date=date(2026, 5, 15))
        missing_day = is_market_open(db, market_code="HK", trade_date=date(2026, 5, 16))

    assert open_day is True
    assert closed_day is False
    assert missing_day is False


def test_list_markets_returns_market_master_data() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)

        response = client.get("/api/v1/markets")

    assert response.status_code == 200
    payload = response.json()
    assert [item["code"] for item in payload] == ["CN", "HK"]
    assert payload[0]["currency"] == "CNY"
    assert payload[0]["exchanges"][0]["code"] == "SSE"


def test_get_market_calendar_filters_by_date_range() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)

        response = client.get(
            "/api/v1/markets/CN/calendar",
            params={"start": "2026-05-15", "end": "2026-05-15"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["trade_date"] == "2026-05-15"
    assert payload[0]["is_open"] is False


def test_get_market_rules_filters_active_rules_by_trade_date() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)

        response = client.get(
            "/api/v1/markets/CN/rules",
            params={"trade_date": "2026-05-14"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["rule_code"] == "CN_A_MAIN_PRICE_LIMIT"
    assert payload[0]["effective_from"] == "2026-01-01"
    assert payload[0]["rules"] == {"price_limit_pct": 0.2}


def test_list_instruments_filters_by_market_and_query() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)

        response = client.get("/api/v1/instruments", params={"market": "HK", "q": "Tencent"})

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["symbol"] == "00700.HK"
    assert payload[0]["market"]["code"] == "HK"
    assert payload[0]["exchange"]["code"] == "HKEX"


def test_get_instrument_detail_includes_market_and_exchange() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)

        response = client.get("/api/v1/instruments/HK/00700.HK")

    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "Tencent Holdings"
    assert payload["market"]["timezone"] == "Asia/Hong_Kong"
    assert payload["exchange"]["name"] == "Hong Kong Exchanges"
