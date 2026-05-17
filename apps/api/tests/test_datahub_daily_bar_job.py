import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.datahub.providers.common import NormalizedDailyBar
from app.datahub.validators.daily_bars import DailyBarQualityContext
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


class FakeDailyBarProvider:
    def __init__(self, bars: list[NormalizedDailyBar]) -> None:
        self.bars = bars

    async def fetch_daily_bars(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedDailyBar]:
        symbol_set = set(symbols)
        return [
            bar
            for bar in self.bars
            if bar.symbol in symbol_set and start <= bar.trade_date <= end
        ]


def build_bar(close: str = "10.50", high: str = "10.60") -> NormalizedDailyBar:
    return NormalizedDailyBar(
        market="CN_A",
        symbol="600000.SH",
        trade_date=date(2026, 5, 14),
        open=Decimal("10.00"),
        high=Decimal(high),
        low=Decimal("9.90"),
        close=Decimal(close),
        volume=1_200_000,
        amount=Decimal("12345678.90"),
        lineage={"provider": "tushare", "dataset": "cn_a_daily_bars"},
    )


def create_provider_record(db: Session) -> None:
    from app.models import DataProviderRecord

    db.add(
        DataProviderRecord(
            code="tushare",
            name="TuShare",
            provider_type="primary",
            config={},
            is_active=True,
        )
    )
    db.flush()


def test_daily_bar_data_job_persists_bars_job_and_lineage() -> None:
    from app.datahub.jobs.daily_bars import DailyBarDataJobRequest, run_daily_bar_data_job
    from app.models import DailyBarRecord, DataJob, DataLineageEvent

    with build_session() as db:
        create_provider_record(db)
        result = asyncio.run(
            run_daily_bar_data_job(
                db,
                request=DailyBarDataJobRequest(
                    job_code="sync-cn-a-daily",
                    provider_code="tushare",
                    symbols=["600000.SH"],
                    start=date(2026, 5, 14),
                    end=date(2026, 5, 14),
                ),
                provider=FakeDailyBarProvider([build_bar()]),
            )
        )
        db.commit()

        job = db.get(DataJob, result.job_id)
        bar = db.scalar(select(DailyBarRecord).where(DailyBarRecord.symbol == "600000.SH"))
        lineage = db.scalar(select(DataLineageEvent))

    assert result.records_fetched == 1
    assert result.records_inserted == 1
    assert result.records_updated == 0
    assert result.quality_issue_count == 0
    assert job is not None
    assert job.status == "completed"
    assert job.dataset == "cn_a_daily_bars"
    assert job.records_inserted == 1
    assert bar is not None
    assert bar.market == "CN_A"
    assert bar.close == Decimal("10.5000")
    assert lineage is not None
    assert lineage.job_id == job.id
    assert lineage.source_provider == "tushare"
    assert lineage.target_table == "daily_bars"
    assert lineage.target_ref["symbol"] == "600000.SH"


def test_daily_bar_data_job_updates_existing_rows_and_records_quality_issues() -> None:
    from app.datahub.jobs.daily_bars import DailyBarDataJobRequest, run_daily_bar_data_job
    from app.models import DailyBarRecord, DataQualityIssue

    with build_session() as db:
        create_provider_record(db)
        asyncio.run(
            run_daily_bar_data_job(
                db,
                request=DailyBarDataJobRequest(
                    job_code="sync-cn-a-daily",
                    provider_code="tushare",
                    symbols=["600000.SH"],
                    start=date(2026, 5, 14),
                    end=date(2026, 5, 14),
                ),
                provider=FakeDailyBarProvider([build_bar("10.50")]),
            )
        )
        result = asyncio.run(
            run_daily_bar_data_job(
                db,
                request=DailyBarDataJobRequest(
                    job_code="sync-cn-a-daily",
                    provider_code="tushare",
                    symbols=["600000.SH"],
                    start=date(2026, 5, 14),
                    end=date(2026, 5, 14),
                    quality_context=DailyBarQualityContext(
                        expected_trade_dates_by_symbol={
                            "600000.SH": [date(2026, 5, 14)],
                        },
                        previous_volume_by_symbol={"600000.SH": 1_200_000},
                        previous_close_by_symbol={"600000.SH": Decimal("10.00")},
                        price_limit_pct_by_symbol={"600000.SH": Decimal("0.10")},
                        suspended_symbols_by_date={},
                        previous_adj_factor_by_symbol={"600000.SH": Decimal("1.0000")},
                        adj_factor_by_symbol={"600000.SH": Decimal("1.0000")},
                        cross_provider_close_by_symbol_date={},
                        freshness_date=date(2026, 5, 14),
                    ),
                ),
                provider=FakeDailyBarProvider([build_bar("11.50", high="11.60")]),
            )
        )
        db.commit()

        bar_count = db.scalar(select(func.count()).select_from(DailyBarRecord))
        stored_bar = db.scalar(select(DailyBarRecord).where(DailyBarRecord.symbol == "600000.SH"))
        issue = db.scalar(select(DataQualityIssue))

    assert result.records_inserted == 0
    assert result.records_updated == 1
    assert result.quality_issue_count == 1
    assert bar_count == 1
    assert stored_bar is not None
    assert stored_bar.close == Decimal("11.5000")
    assert issue is not None
    assert issue.issue_type == "PRICE_LIMIT_BREACH"
    assert issue.status == "OPEN"


def test_datahub_daily_bars_cli_imports_fixture_payload(tmp_path: Path) -> None:
    import subprocess
    import sys

    from app.models import DailyBarRecord, DataJob, DataLineageEvent, DataProviderRecord

    db_path = tmp_path / "datahub_daily_bars.db"
    database_url = f"sqlite:///{db_path}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    fixture_path = (
        Path(__file__).resolve().parent
        / "fixtures"
        / "datahub"
        / "tushare"
        / "daily.json"
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.datahub_daily_bars",
            "--database-url",
            database_url,
            "--provider-code",
            "tushare",
            "--fixture-file",
            str(fixture_path),
            "--symbols",
            "600000.SH",
            "--start",
            "2026-05-14",
            "--end",
            "2026-05-14",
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
        job = db.scalar(select(DataJob))
        bar = db.scalar(select(DailyBarRecord))
        lineage = db.scalar(select(DataLineageEvent))

    assert result.returncode == 0
    assert "DataHub 日 K 同步完成" in result.stdout
    assert "records_fetched=1" in result.stdout
    assert provider_count == 1
    assert job is not None
    assert job.status == "completed"
    assert bar is not None
    assert bar.symbol == "600000.SH"
    assert lineage is not None
    assert lineage.source_provider == "tushare"
