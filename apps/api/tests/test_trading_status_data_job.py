import asyncio
import hashlib
from datetime import date, time

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.datahub.jobs.trading_statuses import (
    TradingStatusDataJobError,
    TradingStatusDataJobRequest,
    run_trading_status_data_job,
)
from app.datahub.providers.common import NormalizedTradingStatusEvent
from app.db.base import Base
from app.models import (
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    Exchange,
    Instrument,
    InstrumentTradingStatus,
    Market,
    MarketCalendar,
)


class StaticTradingStatusProvider:
    def __init__(self, events: list[NormalizedTradingStatusEvent]) -> None:
        self.events = events

    async def fetch_trading_status_events(
        self,
        *,
        start: date,
        end: date,
    ) -> list[NormalizedTradingStatusEvent]:
        _ = start, end
        return self.events


def trading_event(
    symbol: str,
    trade_date: date,
    event_type: str,
    suspend_timing: str | None = None,
) -> NormalizedTradingStatusEvent:
    identity = (
        f"{symbol}|{trade_date.isoformat()}|{event_type}|{suspend_timing or ''}"
    )
    return NormalizedTradingStatusEvent(
        market="CN_A",
        symbol=symbol,
        trade_date=trade_date,
        event_type=event_type,
        suspend_timing=suspend_timing,
        source_hash=hashlib.sha256(identity.encode()).hexdigest(),
        lineage={"provider": "tushare", "provider_api": "suspend_d"},
    )


def seed_market(db: Session, *, include_second_date: bool = True) -> None:
    market = Market(
        code="CN",
        name="中国 A 股",
        currency="CNY",
        timezone="Asia/Shanghai",
    )
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    db.add_all(
        [
            market,
            exchange,
            DataProviderRecord(
                code="tushare",
                name="TuShare",
                provider_type="primary",
                config={},
                is_active=True,
            ),
        ]
    )
    db.flush()
    db.add_all(
        [
            Instrument(
                market=market,
                exchange=exchange,
                symbol="600000.SH",
                name="浦发银行",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
                listed_on=date(1999, 11, 10),
            ),
            Instrument(
                market=market,
                exchange=exchange,
                symbol="000001.SZ",
                name="平安银行",
                instrument_type="stock",
                lot_size=100,
                tick_size="0.01",
                listing_status="listed",
                listed_on=date(1991, 4, 3),
            ),
            MarketCalendar(
                market=market,
                trade_date=date(2026, 5, 14),
                is_open=True,
            ),
        ]
    )
    if include_second_date:
        db.add(
            MarketCalendar(
                market=market,
                trade_date=date(2026, 5, 15),
                is_open=True,
            )
        )
    db.flush()


def request(job_code: str) -> TradingStatusDataJobRequest:
    return TradingStatusDataJobRequest(
        user_id=None,
        job_code=job_code,
        start=date(2026, 5, 14),
        end=date(2026, 5, 15),
    )


def test_trading_status_job_builds_explicit_daily_timeline_and_revisions() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_market(db)
        initial_events = [
            trading_event("600000.SH", date(2026, 5, 14), "suspend"),
            trading_event(
                "000001.SZ",
                date(2026, 5, 14),
                "suspend",
                "09:30-10:00",
            ),
            trading_event("000001.SZ", date(2026, 5, 15), "resume"),
        ]
        first = asyncio.run(
            run_trading_status_data_job(
                db,
                request=request("trading-status-initial"),
                provider=StaticTradingStatusProvider(initial_events),
            )
        )
        replay = asyncio.run(
            run_trading_status_data_job(
                db,
                request=request("trading-status-replay"),
                provider=StaticTradingStatusProvider(initial_events),
            )
        )
        revised_events = [
            trading_event("600000.SH", date(2026, 5, 14), "suspend"),
            trading_event("000001.SZ", date(2026, 5, 15), "resume"),
        ]
        revision = asyncio.run(
            run_trading_status_data_job(
                db,
                request=request("trading-status-revision"),
                provider=StaticTradingStatusProvider(revised_events),
            )
        )
        restoration = asyncio.run(
            run_trading_status_data_job(
                db,
                request=request("trading-status-restoration"),
                provider=StaticTradingStatusProvider(initial_events),
            )
        )
        db.commit()

        assert first.raw_event_count == 3
        assert first.generated_record_count == 6
        assert first.records_inserted == 6
        assert replay.records_inserted == 0
        assert replay.records_reused == 6
        assert revision.correction_count == 2
        assert revision.records_inserted == 2
        assert restoration.records_inserted == 2

        instruments = {
            instrument.symbol: instrument
            for instrument in db.scalars(select(Instrument))
        }
        partial_records = list(
            db.scalars(
                select(InstrumentTradingStatus)
                .where(
                    InstrumentTradingStatus.instrument_id
                    == instruments["000001.SZ"].id,
                )
                .order_by(
                    InstrumentTradingStatus.effective_at,
                    InstrumentTradingStatus.known_at,
                )
            )
        )
        assert {
            (
                record.effective_at.time(),
                record.status,
            )
            for record in partial_records
            if record.effective_at.date() == date(2026, 5, 14)
        } == {
            (time(0, 0), "trading"),
            (time(9, 30), "suspended"),
            (time(9, 30), "trading"),
            (time(10, 0), "resumed"),
            (time(10, 0), "trading"),
        }
        latest_by_time = {}
        for record in partial_records:
            if record.effective_at.date() != date(2026, 5, 14):
                continue
            existing = latest_by_time.get(record.effective_at.time())
            if existing is None or (
                record.known_at,
                record.id,
            ) > (
                existing.known_at,
                existing.id,
            ):
                latest_by_time[record.effective_at.time()] = record
        assert latest_by_time[time(9, 30)].status == "suspended"
        assert latest_by_time[time(10, 0)].status == "resumed"
        whole_day = next(
            record
            for record in db.scalars(
                select(InstrumentTradingStatus).where(
                    InstrumentTradingStatus.instrument_id
                    == instruments["600000.SH"].id,
                )
            )
            if record.effective_at.date() == date(2026, 5, 14)
            and record.effective_at.time() == time(0, 0)
        )
        assert whole_day.status == "suspended"
        assert (
            db.scalar(select(func.count(DataLineageEvent.id)))
            == (
                first.records_inserted
                + revision.records_inserted
                + restoration.records_inserted
            )
        )
        selection = db.scalar(
            select(DataSourceSelection).where(
                DataSourceSelection.dataset == "cn_a_trading_statuses"
            )
        )
        assert selection is not None
        assert selection.config["same_trade_date_required"] is True


def test_trading_status_job_fails_closed_when_calendar_coverage_is_missing() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed_market(db, include_second_date=False)

        with pytest.raises(TradingStatusDataJobError) as captured:
            asyncio.run(
                run_trading_status_data_job(
                    db,
                    request=request("trading-status-missing-calendar"),
                    provider=StaticTradingStatusProvider([]),
                )
            )
        db.commit()

        job = db.get(DataJob, captured.value.job_id)
        assert job is not None
        assert job.status == "failed"
        assert "2026-05-15" in (job.error_message or "")
        issue = db.scalar(
            select(DataQualityIssue).where(
                DataQualityIssue.dataset == "cn_a_trading_statuses",
                DataQualityIssue.status == "OPEN",
            )
        )
        assert issue is not None
        assert issue.issue_type == "TRADING_STATUS_SYNC_FAILED"
