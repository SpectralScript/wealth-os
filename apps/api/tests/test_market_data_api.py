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
from app.models import DailyBarRecord, DataProviderRecord, DataQualityResult, IngestionJob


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
