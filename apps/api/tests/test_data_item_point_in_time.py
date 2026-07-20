from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.backtesting.python_runner import (
    PythonBacktestContext,
    PythonDataItemSnapshot,
)
from app.datahub.adapters.generic import NormalizedDataItemRow
from app.datahub.jobs.data_item_records import persist_data_item_rows
from app.db.base import Base
from app.models import DataItemRecord, DataJob


def build_session() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def data_job() -> DataJob:
    return DataJob(
        job_code="point-in-time-test",
        provider_code="tushare",
        dataset="cn_a_financial_statements",
        market="CN_A",
        symbols=["600000.SH"],
        job_type="manual_sync",
        status="running",
    )


def financial_row(value: int) -> NormalizedDataItemRow:
    return NormalizedDataItemRow(
        data_item_code="cn_a_financial_statements",
        provider_code="tushare",
        key={
            "instrument_code": "600000.SH",
            "period_end": "2025-12-31",
            "statement_type": "income",
        },
        values={
            "announce_date": "2026-03-15",
            "revenue": value,
        },
        lineage={"provider_api": "income"},
    )


def test_persistence_keeps_revisions_and_explicit_point_in_time() -> None:
    session_local = build_session()
    first_ingestion = datetime(2026, 3, 20, 8, 0, tzinfo=UTC)
    second_ingestion = datetime(2026, 4, 1, 8, 0, tzinfo=UTC)

    with session_local() as db:
        job = data_job()
        db.add(job)
        db.flush()
        first = persist_data_item_rows(
            db,
            job=job,
            rows=[financial_row(100)],
            transform_version="financial-statements.v2",
            ingested_at=first_ingestion,
        )
        second = persist_data_item_rows(
            db,
            job=job,
            rows=[financial_row(120)],
            transform_version="financial-statements.v2",
            ingested_at=second_ingestion,
        )
        duplicate = persist_data_item_rows(
            db,
            job=job,
            rows=[financial_row(120)],
            transform_version="financial-statements.v2",
            ingested_at=second_ingestion,
        )
        db.commit()
        records = list(
            db.scalars(
                select(DataItemRecord).order_by(DataItemRecord.ingested_at)
            )
        )

    assert first.records_inserted == 1
    assert second.records_inserted == 1
    assert duplicate.records_updated == 1
    assert len(records) == 2
    assert [record.values["revenue"] for record in records] == [100, 120]
    assert records[0].effective_at.date() == date(2025, 12, 31)
    assert records[0].known_at.date() == date(2026, 3, 15)
    assert records[0].ingested_at == first_ingestion.replace(tzinfo=None)


def snapshot_revision(
    *,
    source_hash: str,
    known_at: datetime,
    value: int,
) -> PythonDataItemSnapshot:
    return PythonDataItemSnapshot(
        data_item_code="cn_a_financial_statements",
        provider_code="tushare",
        record_key={
            "market": "CN",
            "symbol": "600000.SS",
            "period_end": "2025-12-31",
        },
        values={"revenue": value},
        key_hash="logical-financial-record",
        source_hash=source_hash,
        observed_at=datetime(2025, 12, 31, tzinfo=UTC),
        effective_at=datetime(2025, 12, 31, tzinfo=UTC),
        known_at=known_at,
        ingested_at=datetime(2026, 4, 1, tzinfo=UTC),
        created_at=datetime(2026, 4, 1, tzinfo=UTC),
    )


def test_strategy_only_sees_latest_revision_known_at_decision_time() -> None:
    context = PythonBacktestContext(
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 4, 1),
        initial_cash=Decimal("100000"),
        parameters={},
        bars_by_symbol={},
        data_item_records={
            "cn_a_financial_statements": [
                snapshot_revision(
                    source_hash="revision-1",
                    known_at=datetime(2026, 1, 10, tzinfo=UTC),
                    value=100,
                ),
                snapshot_revision(
                    source_hash="revision-2",
                    known_at=datetime(2026, 2, 10, tzinfo=UTC),
                    value=120,
                ),
            ]
        },
    )

    context.current_date = date(2026, 1, 20)
    first_view = context.generic_data_item(
        "cn_a_financial_statements",
        symbol="600000.SS",
        key=None,
        count=1,
        fields=None,
    )
    context.current_date = date(2026, 3, 1)
    revised_view = context.generic_data_item(
        "cn_a_financial_statements",
        symbol="600000.SS",
        key=None,
        count=1,
        fields=None,
    )

    assert first_view[0]["revenue"] == 100
    assert first_view[0]["source_hash"] == "revision-1"
    assert revised_view[0]["revenue"] == 120
    assert revised_view[0]["source_hash"] == "revision-2"
