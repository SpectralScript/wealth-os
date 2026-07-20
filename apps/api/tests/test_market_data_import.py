import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.providers.market_data import DailyBar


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


class StaticDailyBarProvider:
    def __init__(self, bars: list[DailyBar]) -> None:
        self.bars = bars

    async def get_symbols(self, market: str) -> list[str]:
        return sorted({bar.symbol for bar in self.bars if bar.market == market})

    async def get_daily_bars(
        self,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[DailyBar]:
        symbol_set = set(symbols)
        return [
            bar
            for bar in self.bars
            if bar.symbol in symbol_set and start <= bar.trade_date <= end
        ]


def create_provider_record(db: Session):
    from app.models import DataProviderRecord

    provider = DataProviderRecord(
        code="csv-fixture",
        name="CSV Fixture",
        provider_type="csv",
        config={"path": "tests/fixtures/daily_bars_csv/daily_bars.csv"},
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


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


def test_import_daily_bars_creates_job_and_records() -> None:
    from app.models import DailyBarRecord, Exchange, IngestionJob, Instrument, Market
    from app.providers.market_data import CsvDailyBarProvider
    from app.services.instrument_identity import ensure_ticker_identifier
    from app.services.market_data_import import import_daily_bars

    csv_path = Path(__file__).resolve().parent / "fixtures" / "daily_bars_csv" / "daily_bars.csv"

    with build_session() as db:
        provider_record = create_provider_record(db)
        market = Market(
            code="CN",
            name="中国",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
            listed_on=date(1999, 11, 10),
        )
        db.add(instrument)
        db.flush()
        ensure_ticker_identifier(
            db,
            instrument=instrument,
            provider_code=provider_record.code,
        )
        summary = asyncio.run(
            import_daily_bars(
                db,
                provider_record=provider_record,
                data_provider=CsvDailyBarProvider(csv_path),
                symbols=["600000.SS"],
                start=date(2026, 5, 14),
                end=date(2026, 5, 15),
                source_path=str(csv_path),
            )
        )
        db.commit()

        job = db.scalar(select(IngestionJob).where(IngestionJob.job_type == "daily_bars"))
        bars = list(db.scalars(select(DailyBarRecord).order_by(DailyBarRecord.trade_date)))

    assert summary.imported_rows == 2
    assert summary.quality_error_count == 0
    assert job is not None
    assert job.status == "completed"
    assert job.source_path == str(csv_path)
    assert [bar.close for bar in bars] == [Decimal("10.5000"), Decimal("10.3000")]
    assert {bar.source_job_id for bar in bars} == {job.id}
    assert {bar.instrument_id for bar in bars} == {instrument.id}


def test_import_daily_bars_is_idempotent_and_updates_existing_rows() -> None:
    from app.models import DailyBarRecord
    from app.services.market_data_import import import_daily_bars

    first_bar = DailyBar(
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
    corrected_bar = replace(first_bar, close=Decimal("10.55"), volume=1_300_000)

    with build_session() as db:
        provider_record = create_provider_record(db)
        asyncio.run(
            import_daily_bars(
                db,
                provider_record=provider_record,
                data_provider=StaticDailyBarProvider([first_bar]),
                symbols=["600000.SS"],
                start=date(2026, 5, 14),
                end=date(2026, 5, 14),
            )
        )
        asyncio.run(
            import_daily_bars(
                db,
                provider_record=provider_record,
                data_provider=StaticDailyBarProvider([corrected_bar]),
                symbols=["600000.SS"],
                start=date(2026, 5, 14),
                end=date(2026, 5, 14),
            )
        )
        db.commit()

        bar_count = db.scalar(select(func.count()).select_from(DailyBarRecord))
        stored = db.scalar(select(DailyBarRecord).where(DailyBarRecord.symbol == "600000.SS"))

    assert bar_count == 1
    assert stored is not None
    assert stored.close == Decimal("10.5500")
    assert stored.volume == 1_300_000


def test_import_daily_bars_records_ohlc_quality_errors() -> None:
    from app.models import DataQualityResult
    from app.services.market_data_import import import_daily_bars

    invalid_bar = DailyBar(
        market="CN",
        symbol="600000.SS",
        trade_date=date(2026, 5, 14),
        open=Decimal("10.00"),
        high=Decimal("9.80"),
        low=Decimal("10.20"),
        close=Decimal("10.50"),
        volume=1_200_000,
        amount=Decimal("12345678.90"),
    )

    with build_session() as db:
        provider_record = create_provider_record(db)
        summary = asyncio.run(
            import_daily_bars(
                db,
                provider_record=provider_record,
                data_provider=StaticDailyBarProvider([invalid_bar]),
                symbols=["600000.SS"],
                start=date(2026, 5, 14),
                end=date(2026, 5, 14),
            )
        )
        db.commit()

        quality_results = list(db.scalars(select(DataQualityResult)))

    assert summary.quality_error_count == 1
    assert len(quality_results) == 1
    assert quality_results[0].check_code == "OHLC_VALID"
    assert quality_results[0].severity == "error"
    assert "OHLC" in quality_results[0].message


def test_import_daily_bars_records_missing_trading_day_quality_errors() -> None:
    from app.models import DataQualityResult, Market, MarketCalendar
    from app.services.market_data_import import import_daily_bars

    bar = DailyBar(
        market="HK",
        symbol="00700.HK",
        trade_date=date(2026, 5, 14),
        open=Decimal("380.00"),
        high=Decimal("386.00"),
        low=Decimal("378.00"),
        close=Decimal("385.00"),
        volume=2_000_000,
        amount=Decimal("765000000.00"),
    )

    with build_session() as db:
        provider_record = create_provider_record(db)
        hk = Market(code="HK", name="Hong Kong", currency="HKD", timezone="Asia/Hong_Kong")
        db.add_all(
            [
                hk,
                MarketCalendar(
                    market=hk,
                    trade_date=date(2026, 5, 14),
                    is_open=True,
                    note=None,
                ),
                MarketCalendar(
                    market=hk,
                    trade_date=date(2026, 5, 15),
                    is_open=True,
                    note=None,
                ),
            ]
        )
        db.flush()

        summary = asyncio.run(
            import_daily_bars(
                db,
                provider_record=provider_record,
                data_provider=StaticDailyBarProvider([bar]),
                symbols=["00700.HK"],
                start=date(2026, 5, 14),
                end=date(2026, 5, 15),
            )
        )
        db.commit()

        missing_result = db.scalar(
            select(DataQualityResult).where(DataQualityResult.check_code == "MISSING_DAILY_BAR")
        )

    assert summary.quality_error_count == 1
    assert missing_result is not None
    assert missing_result.market == "HK"
    assert missing_result.symbol == "00700.HK"
    assert missing_result.trade_date == date(2026, 5, 15)


def test_market_data_import_cli_imports_csv_file(tmp_path: Path) -> None:
    import subprocess
    import sys

    from app.models import DailyBarRecord, DataProviderRecord, IngestionJob

    db_path = tmp_path / "market_data_import.db"
    database_url = f"sqlite:///{db_path}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    csv_path = Path(__file__).resolve().parent / "fixtures" / "daily_bars_csv" / "daily_bars.csv"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.market_data_import",
            "--input-file",
            str(csv_path),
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
        provider_count = db.scalar(select(func.count()).select_from(DataProviderRecord))
        job_count = db.scalar(select(func.count()).select_from(IngestionJob))
        bar_count = db.scalar(select(func.count()).select_from(DailyBarRecord))

    assert result.returncode == 0
    assert "导入完成" in result.stdout
    assert "imported_rows=3" in result.stdout
    assert provider_count == 1
    assert job_count == 1
    assert bar_count == 3
