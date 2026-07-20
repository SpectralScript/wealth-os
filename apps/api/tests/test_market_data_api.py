from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.market_data import get_fred_fx_provider
from app.core.time import now_china
from app.datahub.providers.common import NormalizedFxRate
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AdjustmentFactorRecord,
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


def register_user(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "行情管理员",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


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


def test_adjustment_factor_api_returns_latest_version_at_knowledge_cutoff() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            provider = DataProviderRecord(
                code="tushare",
                name="TuShare Pro",
                provider_type="primary",
                config={},
                is_active=True,
            )
            db.add_all(
                [
                    AdjustmentFactorRecord(
                        provider=provider,
                        market="CN_A",
                        symbol="600000.SH",
                        trade_date=date(2026, 5, 14),
                        adj_factor=Decimal("1.20"),
                        source_hash="a" * 64,
                        known_at=datetime(2026, 5, 14, 16, 0, tzinfo=UTC),
                        ingested_at=datetime(2026, 5, 14, 16, 5, tzinfo=UTC),
                    ),
                    AdjustmentFactorRecord(
                        provider=provider,
                        market="CN_A",
                        symbol="600000.SH",
                        trade_date=date(2026, 5, 14),
                        adj_factor=Decimal("1.25"),
                        source_hash="b" * 64,
                        known_at=datetime(2026, 5, 15, 16, 0, tzinfo=UTC),
                        ingested_at=datetime(2026, 5, 15, 16, 5, tzinfo=UTC),
                    ),
                ]
            )
            db.commit()

        first_response = client.get(
            "/api/v1/market-data/adjustment-factors",
            params={
                "market": "CN_A",
                "symbol": "600000.SH",
                "known_at_lte": "2026-05-14T23:59:59Z",
            },
        )
        latest_response = client.get(
            "/api/v1/market-data/adjustment-factors",
            params={
                "market": "CN_A",
                "symbol": "600000.SH",
                "known_at_lte": "2026-05-16T00:00:00Z",
            },
        )

    assert first_response.status_code == 200
    assert first_response.json()[0]["adj_factor"] == "1.20000000"
    assert first_response.json()[0]["source_hash"] == "a" * 64
    assert latest_response.status_code == 200
    assert latest_response.json()[0]["adj_factor"] == "1.25000000"
    assert latest_response.json()[0]["source_hash"] == "b" * 64


def test_adjusted_bars_api_exposes_raw_qfq_and_hfq_semantics() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            provider = DataProviderRecord(
                code="tushare",
                name="TuShare Pro",
                provider_type="primary",
                config={},
                is_active=True,
            )
            db.add_all(
                [
                    DailyBarRecord(
                        provider=provider,
                        market="CN_A",
                        symbol="600000.SH",
                        trade_date=date(2026, 5, 14),
                        open=Decimal("10"),
                        high=Decimal("11"),
                        low=Decimal("9"),
                        close=Decimal("10"),
                        volume=100,
                        amount=Decimal("1000"),
                    ),
                    DailyBarRecord(
                        provider=provider,
                        market="CN_A",
                        symbol="600000.SH",
                        trade_date=date(2026, 5, 15),
                        open=Decimal("8"),
                        high=Decimal("9"),
                        low=Decimal("7"),
                        close=Decimal("8"),
                        volume=120,
                        amount=Decimal("960"),
                    ),
                    AdjustmentFactorRecord(
                        provider=provider,
                        market="CN_A",
                        symbol="600000.SH",
                        trade_date=date(2026, 5, 14),
                        adj_factor=Decimal("1.0"),
                        source_hash="c" * 64,
                        known_at=datetime(2026, 5, 14, 16, 0, tzinfo=UTC),
                        ingested_at=datetime(2026, 5, 14, 16, 5, tzinfo=UTC),
                    ),
                    AdjustmentFactorRecord(
                        provider=provider,
                        market="CN_A",
                        symbol="600000.SH",
                        trade_date=date(2026, 5, 15),
                        adj_factor=Decimal("1.25"),
                        source_hash="d" * 64,
                        known_at=datetime(2026, 5, 15, 16, 0, tzinfo=UTC),
                        ingested_at=datetime(2026, 5, 15, 16, 5, tzinfo=UTC),
                    ),
                ]
            )
            db.commit()

        raw = client.get(
            "/api/v1/market-data/adjusted-bars",
            params={"market": "CN_A", "symbol": "600000.SH", "mode": "raw"},
        )
        qfq = client.get(
            "/api/v1/market-data/adjusted-bars",
            params={
                "market": "CN_A",
                "symbol": "600000.SH",
                "mode": "qfq",
                "provider_code": "tushare",
            },
        )
        hfq = client.get(
            "/api/v1/market-data/adjusted-bars",
            params={
                "market": "CN_A",
                "symbol": "600000.SH",
                "mode": "hfq",
                "provider_code": "tushare",
            },
        )

    assert raw.status_code == 200
    assert raw.json()[0]["close"] == "10.0000"
    assert raw.json()[0]["adjustment_factor"] is None
    assert qfq.status_code == 200
    assert qfq.json()[0]["close"] == "8.00000000"
    assert qfq.json()[1]["close"] == "8.00000000"
    assert qfq.json()[0]["anchor_factor"] == "1.25000000"
    assert qfq.json()[0]["factor_provider_code"] == "tushare"
    assert hfq.status_code == 200
    assert hfq.json()[0]["close"] == "10.00000000"
    assert hfq.json()[1]["close"] == "10.00000000"
    assert hfq.json()[0]["policy_version"] == "explicit-raw-qfq-hfq-v1"


def test_adjusted_bars_api_fails_closed_when_factor_is_missing() -> None:
    with build_api_client() as (client, session_local):
        with session_local() as db:
            seed_market_data_fixture(db)

        response = client.get(
            "/api/v1/market-data/adjusted-bars",
            params={
                "market": "CN",
                "symbol": "600000.SS",
                "mode": "qfq",
            },
        )

    assert response.status_code == 409
    assert "缺少 1 个交易日的复权因子" in response.json()["detail"]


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


def test_fx_rate_api_records_immutable_versions_and_lists_them() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "fx-admin@example.com")
        headers = auth_headers(tokens)
        rate_date = now_china().date() - timedelta(days=1)
        payload = {
            "provider_code": "manual_fx",
            "base_currency": "USD",
            "quote_currency": "CNY",
            "rate_date": rate_date.isoformat(),
            "rate": "7.1200",
            "known_at": now_china().isoformat(),
            "source_reference": "中国外汇交易中心公开收盘价",
        }

        created = client.post(
            "/api/v1/market-data/fx-rates",
            headers=headers,
            json=payload,
        )
        repeated = client.post(
            "/api/v1/market-data/fx-rates",
            headers=headers,
            json=payload,
        )
        listed = client.get(
            "/api/v1/market-data/fx-rates",
            headers=headers,
            params={"base_currency": "USD", "quote_currency": "CNY"},
        )

    assert created.status_code == 201
    assert repeated.status_code == 201
    assert repeated.json()["id"] == created.json()["id"]
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["rate"] == "7.1200000000"
    assert listed.json()[0]["provider"]["code"] == "manual_fx"


def test_fx_rate_sync_api_runs_official_job_and_reuses_unchanged_values() -> None:
    class StaticFredProvider:
        async def fetch_fx_rates(
            self,
            *,
            pairs: list[str],
            start: date,
            end: date,
        ) -> list[NormalizedFxRate]:
            _ = pairs, start
            return [
                NormalizedFxRate(
                    base_currency="USD",
                    quote_currency="CNY",
                    rate_date=end - timedelta(days=1),
                    rate=Decimal("6.8000"),
                    source_reference="FRED DEXCHUS 官方测试值 1",
                    source_hash="1" * 64,
                    lineage={
                        "series_ids": ["DEXCHUS"],
                        "transform": "direct",
                    },
                ),
                NormalizedFxRate(
                    base_currency="USD",
                    quote_currency="CNY",
                    rate_date=end,
                    rate=Decimal("6.8100"),
                    source_reference="FRED DEXCHUS 官方测试值 2",
                    source_hash="2" * 64,
                    lineage={
                        "series_ids": ["DEXCHUS"],
                        "transform": "direct",
                    },
                ),
            ]

    with build_api_client() as (client, _):
        tokens = register_user(client, "fx-sync-admin@example.com")
        headers = auth_headers(tokens)
        end = now_china().date() - timedelta(days=1)
        app.dependency_overrides[get_fred_fx_provider] = StaticFredProvider
        payload = {
            "start": (end - timedelta(days=1)).isoformat(),
            "end": end.isoformat(),
            "pairs": ["USD/CNY"],
        }

        first = client.post(
            "/api/v1/market-data/fx-rates/sync",
            headers=headers,
            json=payload,
        )
        second = client.post(
            "/api/v1/market-data/fx-rates/sync",
            headers=headers,
            json=payload,
        )

    assert first.status_code == 201
    assert first.json()["job"]["status"] == "completed"
    assert first.json()["records_inserted"] == 2
    assert first.json()["records_reused"] == 0
    assert second.status_code == 201
    assert second.json()["records_inserted"] == 0
    assert second.json()["records_reused"] == 2


def test_fx_rate_sync_api_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.post(
            "/api/v1/market-data/fx-rates/sync",
            json={
                "start": "2026-07-01",
                "end": "2026-07-02",
                "pairs": ["USD/CNY"],
            },
        )

    assert response.status_code == 401
