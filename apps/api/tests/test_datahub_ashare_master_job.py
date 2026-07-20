import asyncio
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.datahub.providers.common import (
    NormalizedAdjustmentFactor,
    NormalizedCorporateAction,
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
                industry_name="银行",
                industry_scheme="TUSHARE_INDUSTRY",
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

    async def fetch_corporate_actions(
        self,
        *,
        symbols: list[str],
    ) -> list[NormalizedCorporateAction]:
        assert symbols == ["600000.SH"]
        return [
            NormalizedCorporateAction(
                market="CN_A",
                symbol="600000.SH",
                action_type="dividend",
                source_event_id="dividend:600000.SH:2025-12-31",
                source_hash="a" * 64,
                ex_date=date(2026, 6, 20),
                record_date=date(2026, 6, 19),
                payable_date=date(2026, 6, 28),
                known_date=date(2026, 3, 15),
                status="implemented",
                terms={"cash_dividend_before_tax_per_share": "0.12"},
                lineage={
                    "provider": "tushare",
                    "dataset": "cn_a_corporate_actions",
                },
            )
        ]


def test_ashare_dataset_job_persists_market_master_factor_and_finance_data() -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        run_ashare_dataset_job,
    )
    from app.models import (
        AdjustmentFactorRecord,
        CorporateAction,
        DataItemRecord,
        DataJob,
        DataLineageEvent,
        FinanceBasicRecord,
        Instrument,
        InstrumentClassification,
        InstrumentIdentifier,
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
        action_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-corporate-actions",
                    provider_code="tushare",
                    dataset="cn_a_corporate_actions",
                    symbols=["600000.SH"],
                ),
                provider=provider,
            )
        )
        duplicate_action_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-corporate-actions-replay",
                    provider_code="tushare",
                    dataset="cn_a_corporate_actions",
                    symbols=["600000.SH"],
                ),
                provider=provider,
            )
        )
        db.commit()

        market = db.scalar(select(Market).where(Market.code == "CN"))
        instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SH"))
        identifier = db.scalar(
            select(InstrumentIdentifier).where(
                InstrumentIdentifier.value == "600000.SH",
                InstrumentIdentifier.provider_code == "tushare",
            )
        )
        classification = db.scalar(select(InstrumentClassification))
        calendar = db.scalar(
            select(MarketCalendar).where(MarketCalendar.trade_date == date(2026, 5, 14))
        )
        factor = db.scalar(select(AdjustmentFactorRecord))
        finance = db.scalar(select(FinanceBasicRecord))
        finance_version = db.scalar(
            select(DataItemRecord).where(DataItemRecord.data_item_code == "cn_a_finance_basic")
        )
        action = db.scalar(select(CorporateAction))
        lineage_count = db.scalar(select(func.count()).select_from(DataLineageEvent))
        jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at)))

    assert instrument_result.records_inserted == 1
    assert calendar_result.records_inserted == 1
    assert factor_result.records_inserted == 1
    assert finance_result.records_inserted == 1
    assert action_result.records_inserted == 1
    assert duplicate_action_result.records_inserted == 0
    assert duplicate_action_result.records_updated == 1
    assert market is not None
    assert market.currency == "CNY"
    assert market.country_code == "CN"
    assert instrument is not None
    assert instrument.market_id == market.id
    assert instrument.name == "浦发银行"
    assert instrument.listed_on == date(1999, 11, 10)
    assert identifier is not None
    assert identifier.instrument_id == instrument.id
    assert identifier.valid_from == date(1999, 11, 10)
    assert classification is not None
    assert classification.instrument_id == instrument.id
    assert classification.scheme == "TUSHARE_INDUSTRY"
    assert classification.name == "银行"
    assert classification.provider_code == "tushare"
    assert len(classification.source_hash) == 64
    assert calendar is not None
    assert calendar.is_open is True
    assert factor is not None
    assert factor.instrument_id == instrument.id
    assert factor.adj_factor == Decimal("1.23450000")
    assert finance is not None
    assert finance.instrument_id == instrument.id
    assert finance.eps == Decimal("0.420000")
    assert finance_version is not None
    assert finance_version.values["roe_percent"] == "3.21"
    assert finance_version.known_at.date() == date(2026, 4, 30)
    assert action is not None
    assert action.instrument_id == instrument.id
    assert action.terms["cash_dividend_before_tax_per_share"] == "0.12"
    assert lineage_count == 7
    assert [job.status for job in jobs] == [
        "completed",
        "completed",
        "completed",
        "completed",
        "completed",
        "completed",
    ]


def test_industry_classification_replay_is_idempotent_and_recurrence_is_versioned() -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        persist_instrument_industry_classification,
        run_ashare_dataset_job,
    )
    from app.models import (
        DataProviderRecord,
        Instrument,
        InstrumentClassification,
    )

    with build_session() as db:
        create_provider_record(db)
        asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code="sync-cn-a-instruments",
                    provider_code="tushare",
                    dataset="cn_a_instruments",
                ),
                provider=FakeAshareProvider(),
            )
        )
        provider_record = db.scalar(
            select(DataProviderRecord).where(DataProviderRecord.code == "tushare")
        )
        instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SH"))
        assert provider_record is not None
        assert instrument is not None

        def record(industry_name: str) -> NormalizedInstrument:
            return NormalizedInstrument(
                market="CN_A",
                symbol="600000.SH",
                exchange="SSE",
                name="浦发银行",
                instrument_type="stock",
                listing_status="listed",
                list_date=date(1999, 11, 10),
                lot_size=100,
                tick_size="0.01",
                industry_name=industry_name,
                industry_scheme="TUSHARE_INDUSTRY",
            )

        persist_instrument_industry_classification(
            db,
            instrument=instrument,
            provider_record=provider_record,
            record=record("银行"),
        )
        persist_instrument_industry_classification(
            db,
            instrument=instrument,
            provider_record=provider_record,
            record=record("金融"),
        )
        persist_instrument_industry_classification(
            db,
            instrument=instrument,
            provider_record=provider_record,
            record=record("银行"),
        )
        db.flush()
        classifications = list(
            db.scalars(select(InstrumentClassification).order_by(InstrumentClassification.known_at))
        )

        assert [item.name for item in classifications] == ["银行", "金融", "银行"]
        assert len({item.source_hash for item in classifications}) == 3


def test_instrument_sync_closes_identifier_on_authoritative_delisting() -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        run_ashare_dataset_job,
    )
    from app.models import Instrument, InstrumentIdentifier
    from app.services.market import get_instrument_by_market_symbol

    class DelistedProvider(FakeAshareProvider):
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600000.SH",
                    exchange="SSE",
                    name="浦发银行",
                    instrument_type="stock",
                    listing_status="delisted",
                    list_date=date(1999, 11, 10),
                    lot_size=100,
                    tick_size="0.01",
                    delist_date=date(2026, 7, 18),
                    industry_name="银行",
                    industry_scheme="TUSHARE_INDUSTRY",
                    lineage={
                        "provider": "tushare",
                        "dataset": "cn_a_instruments",
                        "source_list_status": "D",
                    },
                )
            ]

    with build_session() as db:
        create_provider_record(db)
        request = AshareDatasetJobRequest(
            job_code="sync-cn-a-instruments",
            provider_code="tushare",
            dataset="cn_a_instruments",
        )
        asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=FakeAshareProvider(),
            )
        )
        result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=DelistedProvider(),
            )
        )
        db.flush()

        instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SH"))
        identifier = db.scalar(
            select(InstrumentIdentifier).where(
                InstrumentIdentifier.value == "600000.SH",
                InstrumentIdentifier.provider_code == "tushare",
            )
        )
        on_delist_date = get_instrument_by_market_symbol(
            db,
            market_code="CN_A",
            symbol="600000.SH",
            as_of=date(2026, 7, 18),
        )
        after_delist_date = get_instrument_by_market_symbol(
            db,
            market_code="CN_A",
            symbol="600000.SH",
            as_of=date(2026, 7, 19),
        )

        assert result.records_updated == 1
        assert instrument is not None
        assert instrument.listing_status == "delisted"
        assert instrument.delisted_on == date(2026, 7, 18)
        assert identifier is not None
        assert identifier.valid_to == date(2026, 7, 18)
        assert identifier.is_primary is False
        assert on_delist_date is not None
        assert on_delist_date.id == instrument.id
        assert after_delist_date is None

        with pytest.raises(ValueError, match="不能撤销退市状态"):
            asyncio.run(
                run_ashare_dataset_job(
                    db,
                    request=request,
                    provider=FakeAshareProvider(),
                )
            )


@pytest.mark.parametrize(
    ("list_status", "list_date", "delist_date", "message"),
    [
        ("delisted", date(2000, 1, 1), None, "缺少权威退市日期"),
        ("listed", date(2000, 1, 1), date(2026, 7, 18), "非退市证券"),
        ("delisted", date(2026, 7, 19), date(2026, 7, 18), "早于上市日期"),
        ("unknown", date(2000, 1, 1), None, "上市状态无法识别"),
    ],
)
def test_instrument_sync_rejects_invalid_lifecycle_facts(
    list_status: str,
    list_date: date,
    delist_date: date | None,
    message: str,
) -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        run_ashare_dataset_job,
    )

    class InvalidLifecycleProvider(FakeAshareProvider):
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600888.SH",
                    exchange="SSE",
                    name="生命周期异常样本",
                    instrument_type="stock",
                    listing_status=list_status,
                    list_date=list_date,
                    lot_size=100,
                    tick_size="0.01",
                    delist_date=delist_date,
                    lineage={"provider": "tushare", "dataset": "cn_a_instruments"},
                )
            ]

    with build_session() as db:
        create_provider_record(db)
        with pytest.raises(ValueError, match=message):
            asyncio.run(
                run_ashare_dataset_job(
                    db,
                    request=AshareDatasetJobRequest(
                        job_code="sync-invalid-instrument-lifecycle",
                        provider_code="tushare",
                        dataset="cn_a_instruments",
                    ),
                    provider=InvalidLifecycleProvider(),
                )
            )


def test_failed_instrument_batch_keeps_job_but_rolls_back_partial_master_data() -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        run_ashare_dataset_job,
    )
    from app.models import DataJob, Instrument

    class PartiallyInvalidProvider(FakeAshareProvider):
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600777.SH",
                    exchange="SSE",
                    name="批次内有效样本",
                    instrument_type="stock",
                    listing_status="listed",
                    list_date=date(2000, 1, 1),
                    lot_size=100,
                    tick_size="0.01",
                ),
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600888.SH",
                    exchange="SSE",
                    name="批次内无效样本",
                    instrument_type="stock",
                    listing_status="delisted",
                    list_date=date(2000, 1, 1),
                    lot_size=100,
                    tick_size="0.01",
                    delist_date=None,
                ),
            ]

    with build_session() as db:
        create_provider_record(db)
        with pytest.raises(ValueError, match="缺少权威退市日期"):
            asyncio.run(
                run_ashare_dataset_job(
                    db,
                    request=AshareDatasetJobRequest(
                        job_code="sync-partially-invalid-instrument-lifecycle",
                        provider_code="tushare",
                        dataset="cn_a_instruments",
                    ),
                    provider=PartiallyInvalidProvider(),
                )
            )
        db.flush()

        job = db.scalar(
            select(DataJob).where(
                DataJob.job_code == "sync-partially-invalid-instrument-lifecycle"
            )
        )
        instruments = list(db.scalars(select(Instrument)))

        assert job is not None
        assert job.status == "failed"
        assert "缺少权威退市日期" in (job.error_message or "")
        assert instruments == []


def test_pending_instrument_becomes_listed_without_duplicate_identifier() -> None:
    from app.datahub.jobs.ashare_datasets import (
        AshareDatasetJobRequest,
        run_ashare_dataset_job,
    )
    from app.models import Instrument, InstrumentIdentifier

    class PendingProvider(FakeAshareProvider):
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600666.SH",
                    exchange="SSE",
                    name="待上市样本",
                    instrument_type="stock",
                    listing_status="pending",
                    list_date=None,
                    lot_size=100,
                    tick_size="0.01",
                )
            ]

    class ListedProvider(FakeAshareProvider):
        async def fetch_instruments(self) -> list[NormalizedInstrument]:
            return [
                NormalizedInstrument(
                    market="CN_A",
                    symbol="600666.SH",
                    exchange="SSE",
                    name="已上市样本",
                    instrument_type="stock",
                    listing_status="listed",
                    list_date=date(2026, 7, 20),
                    lot_size=100,
                    tick_size="0.01",
                )
            ]

    with build_session() as db:
        create_provider_record(db)
        request = AshareDatasetJobRequest(
            job_code="sync-pending-to-listed",
            provider_code="tushare",
            dataset="cn_a_instruments",
        )
        asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=PendingProvider(),
            )
        )
        asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=ListedProvider(),
            )
        )
        db.flush()

        instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600666.SH"))
        identifiers = list(
            db.scalars(
                select(InstrumentIdentifier).where(
                    InstrumentIdentifier.value == "600666.SH",
                    InstrumentIdentifier.provider_code == "tushare",
                )
            )
        )

        assert instrument is not None
        assert instrument.listing_status == "listed"
        assert instrument.listed_on == date(2026, 7, 20)
        assert len(identifiers) == 1
        assert identifiers[0].valid_from == date(2026, 7, 20)
        assert identifiers[0].valid_to is None
        assert identifiers[0].is_primary is True
