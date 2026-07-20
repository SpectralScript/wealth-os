import subprocess
import sys
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.backtesting.python_runner import load_daily_bars
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    CorporateAction,
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    InstrumentIdentifier,
    Market,
    MarketCalendar,
    MarketRule,
    MarketSession,
)
from app.services.instrument_identity import (
    change_instrument_ticker,
    ensure_ticker_identifier,
)


def write_csv(path: Path, content: str) -> None:
    path.write_text(content.strip() + "\n", encoding="utf-8")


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


def test_instrument_identity_resolves_historical_ticker_and_action_revision() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            market = Market(
                code="CN",
                name="A Share",
                currency="CNY",
                timezone="Asia/Shanghai",
            )
            exchange = Exchange(
                code="SSE",
                market=market,
                name="Shanghai Stock Exchange",
            )
            instrument = Instrument(
                market=market,
                exchange=exchange,
                symbol="600001.SS",
                name="历史代码测试证券",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
                listed_on=date(2020, 1, 1),
            )
            db.add(instrument)
            db.flush()
            ensure_ticker_identifier(
                db,
                instrument=instrument,
                provider_code="canonical",
                known_at=datetime(2020, 1, 1, tzinfo=UTC),
            )
            change_instrument_ticker(
                db,
                instrument=instrument,
                new_symbol="600099.SS",
                effective_from=date(2025, 1, 1),
                provider_code="canonical",
                known_at=datetime(2024, 12, 1, tzinfo=UTC),
            )
            db.add_all(
                [
                    CorporateAction(
                        instrument=instrument,
                        action_type="cash_dividend",
                        provider_code="tushare",
                        source_event_id="dividend-2024",
                        source_hash="a" * 64,
                        ex_date=date(2024, 6, 20),
                        record_date=date(2024, 6, 21),
                        payable_date=date(2024, 6, 28),
                        effective_at=datetime(2024, 6, 20, tzinfo=UTC),
                        known_at=datetime(2024, 3, 1, tzinfo=UTC),
                        ingested_at=datetime(2024, 3, 1, tzinfo=UTC),
                        status="announced",
                        terms={"cash_per_share": "0.10"},
                    ),
                    CorporateAction(
                        instrument=instrument,
                        action_type="cash_dividend",
                        provider_code="tushare",
                        source_event_id="dividend-2024",
                        source_hash="b" * 64,
                        ex_date=date(2024, 6, 20),
                        record_date=date(2024, 6, 21),
                        payable_date=date(2024, 6, 28),
                        effective_at=datetime(2024, 6, 20, tzinfo=UTC),
                        known_at=datetime(2024, 4, 1, tzinfo=UTC),
                        ingested_at=datetime(2024, 4, 1, tzinfo=UTC),
                        status="confirmed",
                        terms={"cash_per_share": "0.12"},
                    ),
                ]
            )
            db.commit()
            instrument_id = instrument.id

        historical = client.get(
            "/api/v1/instruments/CN/600001.SS",
            params={"as_of": "2024-06-01"},
        )
        expired_without_as_of = client.get(
            "/api/v1/instruments/CN/600001.SS",
        )
        search = client.get("/api/v1/instruments", params={"q": "600001.SS"})
        identifiers = client.get(
            "/api/v1/instruments/CN/600001.SS/identifiers",
            params={"as_of": "2024-06-01"},
        )
        first_revision = client.get(
            "/api/v1/instruments/CN/600001.SS/corporate-actions",
            params={
                "as_of": "2024-06-01",
                "known_at_lte": "2024-03-15T00:00:00Z",
            },
        )
        latest_revision = client.get(
            "/api/v1/instruments/CN/600001.SS/corporate-actions",
            params={
                "as_of": "2024-06-01",
                "known_at_lte": "2024-05-01T00:00:00Z",
            },
        )

    assert historical.status_code == 200
    assert historical.json()["id"] == instrument_id
    assert historical.json()["symbol"] == "600099.SS"
    assert expired_without_as_of.status_code == 404
    assert search.status_code == 200
    assert search.json()["items"][0]["id"] == instrument_id
    assert identifiers.status_code == 200
    assert [row["value"] for row in identifiers.json()] == [
        "600001.SS",
        "600099.SS",
    ]
    assert first_revision.status_code == 200
    assert first_revision.json()[0]["status"] == "announced"
    assert first_revision.json()[0]["terms"]["cash_per_share"] == "0.10"
    assert latest_revision.status_code == 200
    assert latest_revision.json()[0]["status"] == "confirmed"
    assert latest_revision.json()[0]["terms"]["cash_per_share"] == "0.12"


def test_delisting_closes_changed_ticker_without_creating_overlapping_identifier() -> None:
    with build_session() as db:
        market = Market(
            code="CN",
            name="A Share",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(
            code="SSE",
            market=market,
            name="Shanghai Stock Exchange",
        )
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600001.SH",
            name="代码变更后退市样本",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
            listed_on=date(2020, 1, 1),
        )
        db.add(instrument)
        db.flush()
        ensure_ticker_identifier(
            db,
            instrument=instrument,
            provider_code="tushare",
            known_at=datetime(2020, 1, 1, tzinfo=UTC),
        )
        change_instrument_ticker(
            db,
            instrument=instrument,
            new_symbol="600099.SH",
            effective_from=date(2025, 1, 1),
            provider_code="tushare",
            known_at=datetime(2024, 12, 1, tzinfo=UTC),
        )
        instrument.listing_status = "delisted"
        instrument.delisted_on = date(2026, 7, 18)
        ensure_ticker_identifier(
            db,
            instrument=instrument,
            provider_code="tushare",
            known_at=datetime(2026, 7, 19, tzinfo=UTC),
        )
        db.flush()

        identifiers = list(
            db.scalars(
                select(InstrumentIdentifier)
                .where(InstrumentIdentifier.instrument_id == instrument.id)
                .order_by(InstrumentIdentifier.valid_from)
            )
        )

        assert [(item.value, item.valid_from, item.valid_to) for item in identifiers] == [
            ("600001.SH", date(2020, 1, 1), date(2024, 12, 31)),
            ("600099.SH", date(2025, 1, 1), date(2026, 7, 18)),
        ]
        assert all(item.is_primary is False for item in identifiers)


def test_research_daily_bars_follow_permanent_identity_across_ticker_change() -> None:
    with build_session() as db:
        market = Market(
            code="CN",
            name="A Share",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(
            code="SSE",
            market=market,
            name="Shanghai Stock Exchange",
        )
        provider = DataProviderRecord(
            code="identity-fixture",
            name="证券身份测试数据",
            provider_type="fixture",
            config={},
            is_active=True,
        )
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600001.SS",
            name="代码变更测试证券",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
            listed_on=date(2020, 1, 1),
        )
        db.add_all([instrument, provider])
        db.flush()
        ensure_ticker_identifier(
            db,
            instrument=instrument,
            provider_code=provider.code,
            known_at=datetime(2020, 1, 1, tzinfo=UTC),
        )
        change_instrument_ticker(
            db,
            instrument=instrument,
            new_symbol="600099.SS",
            effective_from=date(2025, 1, 1),
            provider_code=provider.code,
            known_at=datetime(2024, 12, 1, tzinfo=UTC),
        )
        db.add_all(
            [
                DailyBarRecord(
                    provider=provider,
                    instrument=instrument,
                    market="CN",
                    symbol="600001.SS",
                    trade_date=date(2024, 12, 31),
                    open=Decimal("10"),
                    high=Decimal("10"),
                    low=Decimal("10"),
                    close=Decimal("10"),
                    volume=1000,
                    amount=Decimal("10000"),
                ),
                DailyBarRecord(
                    provider=provider,
                    instrument=instrument,
                    market="CN",
                    symbol="600099.SS",
                    trade_date=date(2025, 1, 2),
                    open=Decimal("11"),
                    high=Decimal("11"),
                    low=Decimal("11"),
                    close=Decimal("11"),
                    volume=1000,
                    amount=Decimal("11000"),
                ),
            ]
        )
        db.commit()

        bars = load_daily_bars(
            db,
            market="CN",
            symbols=["600099.SS"],
            start_date=date(2024, 12, 31),
            end_date=date(2025, 1, 2),
        )

    assert [row.trade_date for row in bars["600099.SS"]] == [
        date(2024, 12, 31),
        date(2025, 1, 2),
    ]
    assert {row.instrument_id for row in bars["600099.SS"]} == {instrument.id}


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


def test_get_market_calendar_filters_by_month() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)
            cn = db.scalar(select(Market).where(Market.code == "CN"))
            assert cn is not None
            db.add_all(
                [
                    MarketCalendar(
                        market=cn,
                        trade_date=date(2026, 4, 30),
                        is_open=True,
                        note="previous month",
                    ),
                    MarketCalendar(
                        market=cn,
                        trade_date=date(2026, 6, 1),
                        is_open=True,
                        note="next month",
                    ),
                ]
            )
            db.commit()

        response = client.get("/api/v1/markets/CN/calendar", params={"month": "2026-05"})

    assert response.status_code == 200
    payload = response.json()
    assert [item["trade_date"] for item in payload] == ["2026-05-14", "2026-05-15"]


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


def test_get_market_rules_filters_by_rule_code_and_exchange() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)
            cn = db.scalar(select(Market).where(Market.code == "CN"))
            assert cn is not None
            szse = Exchange(code="SZSE", market=cn, name="Shenzhen Stock Exchange")
            db.add_all(
                [
                    szse,
                    MarketRule(
                        market=cn,
                        exchange=szse,
                        rule_code="CN_A_MAIN_LOT_RULE",
                        effective_from=date(2026, 1, 1),
                        effective_to=None,
                        rules={"lot_size": 100},
                    ),
                    MarketRule(
                        market=cn,
                        exchange=szse,
                        rule_code="CN_A_MAIN_PRICE_LIMIT",
                        effective_from=date(2026, 1, 1),
                        effective_to=None,
                        rules={"price_limit_pct": 0.1},
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/markets/CN/rules",
            params={"rule_code": "CN_A_MAIN_LOT_RULE", "exchange": "SZSE"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["rule_code"] == "CN_A_MAIN_LOT_RULE"
    assert payload[0]["exchange"]["code"] == "SZSE"
    assert payload[0]["rules"] == {"lot_size": 100}


def test_list_instruments_filters_by_market_and_query() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)

        response = client.get("/api/v1/instruments", params={"market": "HK", "q": "Tencent"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["has_next"] is False
    assert len(payload["items"]) == 1
    assert payload["items"][0]["symbol"] == "00700.HK"
    assert payload["items"][0]["market"]["code"] == "HK"
    assert payload["items"][0]["exchange"]["code"] == "HKEX"


def test_list_instruments_returns_pagination_metadata() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_api_fixture(db)
            hk = db.scalar(select(Market).where(Market.code == "HK"))
            hkex = db.scalar(select(Exchange).where(Exchange.code == "HKEX"))
            assert hk is not None
            assert hkex is not None
            db.add_all(
                [
                    Instrument(
                        market=hk,
                        exchange=hkex,
                        symbol="00005.HK",
                        name="HSBC Holdings",
                        instrument_type="stock",
                        lot_size=400,
                        tick_size="0.01",
                        listing_status="listed",
                    ),
                    Instrument(
                        market=hk,
                        exchange=hkex,
                        symbol="09988.HK",
                        name="Alibaba Group",
                        instrument_type="stock",
                        lot_size=100,
                        tick_size="0.01",
                        listing_status="listed",
                    ),
                ]
            )
            db.commit()

        response = client.get(
            "/api/v1/instruments",
            params={"market": "HK", "sort": "-symbol", "limit": 1, "offset": 1},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    assert payload["limit"] == 1
    assert payload["offset"] == 1
    assert payload["has_next"] is True
    assert [item["symbol"] for item in payload["items"]] == ["00700.HK"]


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


def test_seed_reference_markets_is_idempotent() -> None:
    from app.services.market_seed import seed_reference_markets

    with build_session() as db:
        seed_reference_markets(db)
        seed_reference_markets(db)

        market_count = db.scalar(select(func.count()).select_from(Market))
        exchange_count = db.scalar(select(func.count()).select_from(Exchange))
        session_count = db.scalar(select(func.count()).select_from(MarketSession))
        rule_count = db.scalar(select(func.count()).select_from(MarketRule))
        market_codes = list(db.scalars(select(Market.code).order_by(Market.code)))
        exchange_codes = list(db.scalars(select(Exchange.code).order_by(Exchange.code)))

    assert market_count == 2
    assert exchange_count == 3
    assert session_count == 5
    assert rule_count == 2
    assert market_codes == ["CN", "HK"]
    assert exchange_codes == ["HKEX", "SSE", "SZSE"]


def test_dev_seed_market_reference_endpoint_seeds_markets() -> None:
    with build_api_client() as (client, session_local):
        response = client.post("/api/v1/dev/seed-market-reference")

        with session_local() as db:
            market_codes = list(db.scalars(select(Market.code).order_by(Market.code)))

    assert response.status_code == 200
    assert response.json() == {"seeded": True, "message": "市场参考数据已写入。"}
    assert market_codes == ["CN", "HK"]


def test_dev_seed_market_reference_endpoint_returns_404_in_production(monkeypatch) -> None:
    from app.api.v1 import dev_seed

    class ProductionSettings:
        environment = "production"

    monkeypatch.setattr(dev_seed, "get_settings", lambda: ProductionSettings())

    with build_api_client() as (client, _session_local):
        response = client.post("/api/v1/dev/seed-market-reference")

    assert response.status_code == 404
    assert response.json()["detail"] == "未找到该资源。"


def test_import_market_master_data_from_csv_is_idempotent(tmp_path: Path) -> None:
    from app.services.market_import import import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,country_code,currency,timezone
CN,A Share,CN,CNY,Asia/Shanghai
HK,Hong Kong,HK,HKD,Asia/Hong_Kong
""",
    )
    write_csv(
        tmp_path / "exchanges.csv",
        """
market_code,code,name
CN,SSE,Shanghai Stock Exchange
HK,HKEX,Hong Kong Exchanges
""",
    )
    write_csv(
        tmp_path / "instruments.csv",
        """
market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
CN,SSE,600000.SS,Pudong Development Bank,stock,100,0.01,listed
HK,HKEX,00700.HK,Tencent Holdings,stock,100,0.01,listed
""",
    )
    write_csv(
        tmp_path / "market_calendars.csv",
        """
market_code,trade_date,is_open,note
CN,2026-05-14,true,regular trading day
CN,2026-05-15,false,holiday
""",
    )
    write_csv(
        tmp_path / "market_sessions.csv",
        """
market_code,name,start_time,end_time,order
CN,continuous_am,09:30,11:30,1
CN,continuous_pm,13:00,15:00,2
""",
    )
    write_csv(
        tmp_path / "market_rules.csv",
        """
market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
CN,SSE,CN_A_MAIN_PRICE_LIMIT,2026-01-01,,"{""price_limit_pct"":0.1,""lot_size"":100}"
""",
    )

    with build_session() as db:
        first_summary = import_market_master_data(db, tmp_path)
        second_summary = import_market_master_data(db, tmp_path)

        market_count = db.scalar(select(func.count()).select_from(Market))
        exchange_count = db.scalar(select(func.count()).select_from(Exchange))
        instrument_count = db.scalar(select(func.count()).select_from(Instrument))
        calendar_count = db.scalar(select(func.count()).select_from(MarketCalendar))
        session_count = db.scalar(select(func.count()).select_from(MarketSession))
        rule_count = db.scalar(select(func.count()).select_from(MarketRule))
        tencent = db.scalar(select(Instrument).where(Instrument.symbol == "00700.HK"))
        rule = db.scalar(select(MarketRule).where(MarketRule.rule_code == "CN_A_MAIN_PRICE_LIMIT"))
        tencent_market_code = tencent.market.code if tencent else None
        tencent_country_code = tencent.market.country_code if tencent else None

    assert first_summary.total_rows == 11
    assert second_summary.total_rows == 11
    assert market_count == 2
    assert exchange_count == 2
    assert instrument_count == 2
    assert calendar_count == 2
    assert session_count == 2
    assert rule_count == 1
    assert tencent is not None
    assert tencent_market_code == "HK"
    assert tencent_country_code == "HK"
    assert rule is not None
    assert rule.rules == {"price_limit_pct": 0.1, "lot_size": 100}


def test_import_market_master_data_reports_missing_exchange_in_chinese(
    tmp_path: Path,
) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "instruments.csv",
        """
market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
CN,SSE,600000.SS,Pudong Development Bank,stock,100,0.01,listed
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    assert "instruments.csv" in str(caught.value)
    assert "exchange_code" in str(caught.value)
    assert "未找到交易所" in str(caught.value)


def test_import_market_master_data_reports_csv_line_number(tmp_path: Path) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "exchanges.csv",
        """
market_code,code,name
CN,SSE,Shanghai Stock Exchange
""",
    )
    write_csv(
        tmp_path / "instruments.csv",
        """
market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
CN,SSE,600000.SS,Pudong Development Bank,stock,100,0.01,listed
CN,SZSE,000001.SZ,Ping An Bank,stock,100,0.01,listed
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    message = str(caught.value)
    assert "instruments.csv" in message
    assert "line 3" in message
    assert "exchange_code" in message


def test_import_market_master_data_rejects_invalid_calendar_boolean(tmp_path: Path) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "market_calendars.csv",
        """
market_code,trade_date,is_open,note
CN,2026-05-15,maybe,ambiguous trading day
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    message = str(caught.value)
    assert "market_calendars.csv" in message
    assert "line 2" in message
    assert "is_open" in message
    assert "必须是布尔值" in message


@pytest.mark.parametrize(
    ("lot_size", "tick_size", "field_name"),
    [
        ("0", "0.01", "lot_size"),
        ("100", "0", "tick_size"),
    ],
)
def test_import_market_master_data_rejects_non_positive_instrument_trading_units(
    tmp_path: Path,
    lot_size: str,
    tick_size: str,
    field_name: str,
) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "exchanges.csv",
        """
market_code,code,name
CN,SSE,Shanghai Stock Exchange
""",
    )
    write_csv(
        tmp_path / "instruments.csv",
        f"""
market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
CN,SSE,600000.SS,Pudong Development Bank,stock,{lot_size},{tick_size},listed
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    message = str(caught.value)
    assert "instruments.csv" in message
    assert "line 2" in message
    assert field_name in message
    assert "必须大于 0" in message


@pytest.mark.parametrize(
    ("start_time", "end_time", "order", "field_name", "expected_message"),
    [
        ("15:00", "09:30", "1", "start_time", "start_time 必须早于 end_time"),
        ("09:30", "11:30", "0", "order", "必须大于 0"),
    ],
)
def test_import_market_master_data_rejects_invalid_market_session_fields(
    tmp_path: Path,
    start_time: str,
    end_time: str,
    order: str,
    field_name: str,
    expected_message: str,
) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "market_sessions.csv",
        f"""
market_code,name,start_time,end_time,order
CN,continuous_am,{start_time},{end_time},{order}
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    message = str(caught.value)
    assert "market_sessions.csv" in message
    assert "line 2" in message
    assert field_name in message
    assert expected_message in message


def test_import_market_master_data_dry_run_does_not_persist(tmp_path: Path) -> None:
    from app.services.market_import import import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )

    with build_session() as db:
        summary = import_market_master_data(db, tmp_path, dry_run=True)
        market_count = db.scalar(select(func.count()).select_from(Market))

    assert summary.total_rows == 1
    assert summary.dry_run is True
    assert market_count == 0


def test_import_market_master_data_example_fixture_imports() -> None:
    from app.services.market_import import import_market_master_data

    fixture_dir = Path(__file__).resolve().parent / "fixtures" / "market_master_csv"

    with build_session() as db:
        summary = import_market_master_data(db, fixture_dir)
        market_count = db.scalar(select(func.count()).select_from(Market))
        instrument_symbols = list(db.scalars(select(Instrument.symbol).order_by(Instrument.symbol)))

    assert summary.total_rows == 14
    assert market_count == 2
    assert instrument_symbols == ["00700.HK", "600000.SS"]


def test_import_market_master_data_requires_rule_json_object(tmp_path: Path) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "exchanges.csv",
        """
market_code,code,name
CN,SSE,Shanghai Stock Exchange
""",
    )
    write_csv(
        tmp_path / "market_rules.csv",
        """
market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
CN,SSE,CN_A_MAIN_PRICE_LIMIT,2026-01-01,,"[""not-object""]"
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    assert "market_rules.csv" in str(caught.value)
    assert "rules_json" in str(caught.value)
    assert "JSON object" in str(caught.value)


def test_import_market_master_data_rejects_rule_effective_to_before_from(
    tmp_path: Path,
) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "exchanges.csv",
        """
market_code,code,name
CN,SSE,Shanghai Stock Exchange
""",
    )
    write_csv(
        tmp_path / "market_rules.csv",
        """
market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
CN,SSE,CN_A_MAIN_PRICE_LIMIT,2026-05-15,2026-05-14,"{""price_limit_pct"":0.1}"
""",
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    message = str(caught.value)
    assert "market_rules.csv" in message
    assert "line 2" in message
    assert "effective_to" in message
    assert "不能早于 effective_from" in message


@pytest.mark.parametrize(
    ("rules_json", "field_name", "expected_message"),
    [
        ('{"price_limit_pct":0}', "price_limit_pct", "必须大于 0"),
        ('{"lot_size":0}', "lot_size", "必须大于 0"),
        ('{"t_plus":-1}', "t_plus", "不能小于 0"),
    ],
)
def test_import_market_master_data_rejects_invalid_rule_trading_parameters(
    tmp_path: Path,
    rules_json: str,
    field_name: str,
    expected_message: str,
) -> None:
    from app.services.market_import import MarketImportError, import_market_master_data

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )
    write_csv(
        tmp_path / "exchanges.csv",
        """
market_code,code,name
CN,SSE,Shanghai Stock Exchange
""",
    )
    write_csv(
        tmp_path / "market_rules.csv",
        f'''
market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
CN,SSE,CN_A_MAIN_PRICE_LIMIT,2026-01-01,,"{rules_json.replace('"', '""')}"
''',
    )

    with build_session() as db:
        with pytest.raises(MarketImportError) as caught:
            import_market_master_data(db, tmp_path)

    message = str(caught.value)
    assert "market_rules.csv" in message
    assert "line 2" in message
    assert field_name in message
    assert expected_message in message


def test_market_import_cli_imports_csv_directory(tmp_path: Path) -> None:
    db_path = tmp_path / "market_import.db"
    database_url = f"sqlite:///{db_path}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.market_import",
            "--input-dir",
            str(tmp_path),
            "--database-url",
            database_url,
        ],
        check=False,
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
    )

    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    with session_local() as db:
        market_codes = list(db.scalars(select(Market.code).order_by(Market.code)))

    assert result.returncode == 0
    assert "导入完成" in result.stdout
    assert "markets.csv=1" in result.stdout
    assert market_codes == ["CN"]


def test_market_import_cli_dry_run_does_not_commit(tmp_path: Path) -> None:
    db_path = tmp_path / "market_import.db"
    database_url = f"sqlite:///{db_path}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    write_csv(
        tmp_path / "markets.csv",
        """
code,name,currency,timezone
CN,A Share,CNY,Asia/Shanghai
""",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.market_import",
            "--input-dir",
            str(tmp_path),
            "--database-url",
            database_url,
            "--dry-run",
        ],
        check=False,
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
    )

    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    with session_local() as db:
        market_count = db.scalar(select(func.count()).select_from(Market))

    assert result.returncode == 0
    assert "试运行完成" in result.stdout
    assert "markets.csv=1" in result.stdout
    assert market_count == 0
