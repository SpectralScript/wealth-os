from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base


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


def test_market_quote_storage_models_persist() -> None:
    from app.models import (
        DailyBarRecord,
        DataProviderRecord,
        DataQualityResult,
        IngestionJob,
    )

    with build_session() as db:
        provider = DataProviderRecord(
            code="csv-fixture",
            name="CSV Fixture",
            provider_type="csv",
            config={"path": "tests/fixtures/daily_bars_csv/daily_bars.csv"},
            is_active=True,
        )
        job = IngestionJob(
            provider=provider,
            job_type="daily_bars",
            status="completed",
            started_at=datetime(2026, 5, 15, 1, 0, tzinfo=UTC),
            finished_at=datetime(2026, 5, 15, 1, 1, tzinfo=UTC),
            source_path="tests/fixtures/daily_bars_csv/daily_bars.csv",
            message="导入完成。",
        )
        bar = DailyBarRecord(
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
        )
        quality_result = DataQualityResult(
            job=job,
            market="CN",
            symbol="600000.SS",
            trade_date=date(2026, 5, 14),
            check_code="OHLC_VALID",
            severity="ok",
            message="OHLC 合法。",
            details={"high": "10.60", "low": "9.90"},
        )
        db.add_all([provider, job, bar, quality_result])
        db.commit()

        stored = db.scalar(select(DailyBarRecord).where(DailyBarRecord.symbol == "600000.SS"))

    assert stored is not None
    assert stored.provider.code == "csv-fixture"
    assert stored.source_job.status == "completed"
    assert stored.open == Decimal("10.0000")
    assert stored.amount == Decimal("12345678.9000")


def test_daily_bar_record_is_unique_by_market_symbol_trade_date() -> None:
    from app.models import DailyBarRecord, DataProviderRecord

    with build_session() as db:
        provider = DataProviderRecord(
            code="csv-fixture",
            name="CSV Fixture",
            provider_type="csv",
            config={},
            is_active=True,
        )
        db.add(provider)
        db.flush()

        first = DailyBarRecord(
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
        )
        duplicate = DailyBarRecord(
            provider=provider,
            market="CN",
            symbol="600000.SS",
            trade_date=date(2026, 5, 14),
            open=Decimal("10.10"),
            high=Decimal("10.70"),
            low=Decimal("9.80"),
            close=Decimal("10.40"),
            volume=1_100_000,
            amount=Decimal("11345678.90"),
        )
        db.add_all([first, duplicate])

        with pytest.raises(IntegrityError):
            db.commit()
