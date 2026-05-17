from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    DailyBarRecord,
    DataProviderRecord,
    DataQualityIssue,
    DataQualityResult,
    Exchange,
    IngestionJob,
    Instrument,
    Market,
    MarketCalendar,
)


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


def seed_market_data_fixture(db: Session) -> None:
    provider = DataProviderRecord(
        code="csv-fixture",
        name="CSV Fixture",
        provider_type="csv",
        config={},
        is_active=True,
    )
    job = IngestionJob(
        provider=provider,
        job_type="daily_bars",
        status="completed",
        started_at=datetime(2026, 5, 15, 1, 0, tzinfo=UTC),
        finished_at=datetime(2026, 5, 15, 1, 1, tzinfo=UTC),
        source_path="daily_bars.csv",
        message="导入完成。",
    )
    db.add_all(
        [
            provider,
            job,
            DailyBarRecord(
                provider=provider,
                source_job=job,
                market="CN",
                symbol="600000.SS",
                trade_date=date(2026, 5, 14),
                open=Decimal("10.00"),
                high=Decimal("10.60"),
                low=Decimal("9.90"),
                close=Decimal("10.50"),
                volume=1_200_000,
                amount=Decimal("12345678.90"),
            ),
            DataQualityResult(
                job=job,
                market="CN",
                symbol="600000.SS",
                trade_date=date(2026, 5, 15),
                check_code="MISSING_DAILY_BAR",
                severity="error",
                message="缺少开市日行情。",
                details={},
            ),
        ]
    )
    db.commit()


def seed_instrument_profile_fixture(db: Session, include_bars: bool = True) -> None:
    market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
    provider = DataProviderRecord(
        code="csv-fixture",
        name="CSV Fixture",
        provider_type="csv",
        config={},
        is_active=True,
    )
    db.add_all(
        [
            market,
            exchange,
            provider,
            Instrument(
                market=market,
                exchange=exchange,
                symbol="600000.SS",
                name="Pudong Development Bank",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
            ),
            MarketCalendar(
                market=market,
                trade_date=date(2026, 5, 15),
                is_open=True,
                note="regular trading day",
            ),
            MarketCalendar(
                market=market,
                trade_date=date(2026, 5, 16),
                is_open=True,
                note="regular trading day",
            ),
        ]
    )
    if include_bars:
        db.add_all(
            [
                DailyBarRecord(
                    provider=provider,
                    market="CN",
                    symbol="600000.SS",
                    trade_date=date(2026, 5, 14),
                    open=Decimal("10.00"),
                    high=Decimal("10.60"),
                    low=Decimal("9.90"),
                    close=Decimal("10.50"),
                    volume=1_200_000,
                    amount=Decimal("12345678.90"),
                ),
                DailyBarRecord(
                    provider=provider,
                    market="CN",
                    symbol="600000.SS",
                    trade_date=date(2026, 5, 15),
                    open=Decimal("10.50"),
                    high=Decimal("10.80"),
                    low=Decimal("10.20"),
                    close=Decimal("10.70"),
                    volume=1_500_000,
                    amount=Decimal("16000000.00"),
                ),
            ]
        )
    db.commit()


def seed_profile_quality_issue(db: Session) -> None:
    db.add(
        DataQualityIssue(
            dataset="cn_a_daily_bars",
            provider_code="tushare",
            market="CN",
            symbol="600000.SS",
            issue_type="STALE_DATA",
            severity="warning",
            issue_date=date(2026, 5, 16),
            description="最近交易日日 K 尚未同步。",
            evidence={"latest_trade_date": "2026-05-15"},
            status="OPEN",
        )
    )
    db.commit()


def test_list_daily_bars_filters_by_market_symbol_and_date_range() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_data_fixture(db)

        response = client.get(
            "/api/v1/market-data/daily-bars",
            params={
                "market": "CN",
                "symbol": "600000.SS",
                "start": "2026-05-14",
                "end": "2026-05-14",
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["symbol"] == "600000.SS"
    assert payload[0]["trade_date"] == "2026-05-14"
    assert payload[0]["close"] == "10.5000"


def test_list_ingestion_jobs_returns_import_status() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_data_fixture(db)

        response = client.get("/api/v1/market-data/ingestion-jobs")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["provider"]["code"] == "csv-fixture"
    assert payload[0]["job_type"] == "daily_bars"
    assert payload[0]["status"] == "completed"


def test_list_quality_results_returns_errors() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_data_fixture(db)

        response = client.get(
            "/api/v1/market-data/quality-results",
            params={"severity": "error"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["check_code"] == "MISSING_DAILY_BAR"
    assert payload[0]["message"] == "缺少开市日行情。"


def test_instrument_profile_returns_master_data_and_recent_daily_bars() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_instrument_profile_fixture(db)

        response = client.get("/api/v1/instruments/CN/600000.SS/profile")

    assert response.status_code == 200
    payload = response.json()
    assert payload["instrument"]["symbol"] == "600000.SS"
    assert payload["instrument"]["market"]["code"] == "CN"
    assert [bar["trade_date"] for bar in payload["daily_bars"]] == [
        "2026-05-15",
        "2026-05-14",
    ]
    assert payload["daily_bars"][0]["close"] == "10.7000"
    assert payload["data_freshness"] == {
        "latest_trade_date": "2026-05-15",
        "latest_provider_code": "csv-fixture",
        "expected_latest_trade_date": "2026-05-16",
        "status": "stale",
        "open_quality_issue_count": 0,
        "worst_quality_severity": None,
        "quality_issue_types": [],
    }


def test_instrument_profile_returns_data_quality_summary() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_instrument_profile_fixture(db)
            seed_profile_quality_issue(db)

        response = client.get("/api/v1/instruments/CN/600000.SS/profile")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data_freshness"]["status"] == "stale"
    assert payload["data_freshness"]["open_quality_issue_count"] == 1
    assert payload["data_freshness"]["worst_quality_severity"] == "warning"
    assert payload["data_freshness"]["quality_issue_types"] == ["STALE_DATA"]


def test_instrument_profile_returns_empty_daily_bars_when_quotes_are_missing() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_instrument_profile_fixture(db, include_bars=False)

        response = client.get("/api/v1/instruments/CN/600000.SS/profile")

    assert response.status_code == 200
    payload = response.json()
    assert payload["instrument"]["symbol"] == "600000.SS"
    assert payload["daily_bars"] == []
    assert payload["data_freshness"]["status"] == "missing"
    assert payload["data_freshness"]["latest_trade_date"] is None
