import asyncio
from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedFinanceBasic,
    NormalizedInstrument,
    NormalizedTradeCalendar,
)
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


class FakeAshareProvider:
    async def fetch_instruments(self) -> list[NormalizedInstrument]:
        return [
            NormalizedInstrument(
                market="CN_A",
                symbol="600000.SH",
                exchange="SSE",
                name="浦发银行",
                instrument_type="stock",
                listing_status="listed",
                list_date=date(1999, 11, 10),
                lot_size=100,
                tick_size="0.01",
                lineage={"provider": "tushare", "dataset": "cn_a_instruments"},
            )
        ]

    async def fetch_trade_calendar(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradeCalendar]:
        assert start == date(2026, 5, 14)
        assert end == date(2026, 5, 15)
        return [
            NormalizedTradeCalendar(
                market="CN_A",
                exchange="SSE",
                trade_date=date(2026, 5, 14),
                is_open=True,
                previous_trade_date=date(2026, 5, 13),
                lineage={"provider": "tushare", "dataset": "cn_a_trade_calendar"},
            )
        ]

    async def fetch_adj_factors(
        self,
        *,
        symbols: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedAdjustmentFactor]:
        assert symbols == ["600000.SH"]
        return [
            NormalizedAdjustmentFactor(
                market="CN_A",
                symbol="600000.SH",
                trade_date=date(2026, 5, 14),
                adj_factor=Decimal("1.2345"),
                lineage={"provider": "tushare", "dataset": "cn_a_adj_factors"},
            )
        ]

    async def fetch_finance_basic(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedFinanceBasic]:
        assert symbols == ["600000.SH"]
        return [
            NormalizedFinanceBasic(
                market="CN_A",
                symbol="600000.SH",
                period_end=date(2026, 3, 31),
                announcement_date=date(2026, 4, 30),
                eps=Decimal("0.42"),
                bps=Decimal("12.34"),
                roe=Decimal("3.21"),
                roa=Decimal("1.23"),
                gross_profit_margin=Decimal("35.10"),
                net_profit_margin=Decimal("20.50"),
                debt_to_assets=Decimal("64.50"),
                lineage={"provider": "tushare", "dataset": "cn_a_finance_basic"},
            )
        ]


def test_ashare_dataset_job_persists_market_master_factor_and_finance_data() -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        run_ashare_dataset_job,
    )
    from app.models import (
        AdjustmentFactorRecord,
        DataJob,
        DataLineageEvent,
        FinanceBasicRecord,
        Instrument,
        Market,
        MarketCalendar,
    )

    with build_session() as db:
        create_provider_record(db)
        provider = FakeAshareProvider()

        instrument_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-instruments",
                    provider_code="tushare",
                    dataset="cn_a_instruments",
                ),
                provider=provider,
            )
        )
        calendar_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-calendar",
                    provider_code="tushare",
                    dataset="cn_a_trade_calendar",
                    start=date(2026, 5, 14),
                    end=date(2026, 5, 15),
                ),
                provider=provider,
            )
        )
        factor_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-factors",
                    provider_code="tushare",
                    dataset="cn_a_adj_factors",
                    symbols=["600000.SH"],
                    start=date(2026, 5, 14),
                    end=date(2026, 5, 14),
                ),
                provider=provider,
            )
        )
        finance_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-finance",
                    provider_code="tushare",
                    dataset="cn_a_finance_basic",
                    symbols=["600000.SH"],
                ),
                provider=provider,
            )
        )
        db.commit()

        market = db.scalar(select(Market).where(Market.code == "CN_A"))
        instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SH"))
        calendar = db.scalar(
            select(MarketCalendar).where(MarketCalendar.trade_date == date(2026, 5, 14))
        )
        factor = db.scalar(select(AdjustmentFactorRecord))
        finance = db.scalar(select(FinanceBasicRecord))
        lineage_count = db.scalar(select(func.count()).select_from(DataLineageEvent))
        jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at)))

    assert instrument_result.records_inserted == 1
    assert calendar_result.records_inserted == 1
    assert factor_result.records_inserted == 1
    assert finance_result.records_inserted == 1
    assert market is not None
    assert market.currency == "CNY"
    assert instrument is not None
    assert instrument.market_id == market.id
    assert instrument.name == "浦发银行"
    assert calendar is not None
    assert calendar.is_open is True
    assert factor is not None
    assert factor.adj_factor == Decimal("1.23450000")
    assert finance is not None
    assert finance.eps == Decimal("0.420000")
    assert lineage_count == 4
    assert [job.status for job in jobs] == ["completed", "completed", "completed", "completed"]
