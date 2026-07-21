from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    DataItemRecord,
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataRawSnapshot,
    Exchange,
    Instrument,
    Market,
    NewsArticle,
    NewsInstrumentLink,
    NewsSource,
    SourceDocument,
)
from app.schemas.news import SourceDocumentRead


def build_session() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_stock_research_raw_job_persists_job_and_snapshot() -> None:
    from app.datahub.jobs.stock_research_raw import (
        StockResearchRawJobRequest,
        run_stock_research_raw_job,
    )
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        calls: list[dict[str, object]]

        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            self.calls.append(
                {"provider_code": provider_code, "api_name": api_name, "params": params}
            )
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["标题", "发布时间"],
                rows=[{"标题": "浦发银行新闻", "发布时间": "2026-05-30 09:00:00"}],
            )

    session_local = build_session()
    raw_fetcher = FakeRawFetcher(calls=[])
    now = datetime(2026, 5, 30, 9, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="akshare",
                name="AKShare",
                provider_type="public",
                config={},
                is_active=True,
            )
        )
        db.commit()

        result = asyncio.run(
            run_stock_research_raw_job(
                db,
                request=StockResearchRawJobRequest(
                    job_code="raw_cn_stock_news_20260530",
                    provider_code="akshare",
                    data_item_code="cn_stock_news",
                    provider_api="stock_news_em",
                    params={"symbol": "600000"},
                    market="CN",
                    symbols=["600000.SH"],
                ),
                raw_fetcher=raw_fetcher,
                now_factory=lambda: now,
            )
        )
        db.commit()

        job = db.scalar(select(DataJob).where(DataJob.job_code == "raw_cn_stock_news_20260530"))
        snapshot = db.scalar(
            select(DataRawSnapshot).where(DataRawSnapshot.api_name == "stock_news_em")
        )

    assert raw_fetcher.calls == [
        {
            "provider_code": "akshare",
            "api_name": "stock_news_em",
            "params": {"symbol": "600000"},
        }
    ]
    assert result.records_fetched == 1
    assert result.snapshot_id == snapshot.id
    assert job is not None
    assert job.dataset == "cn_stock_news"
    assert job.status == "completed"
    assert job.records_fetched == 1
    assert job.params == {"symbol": "600000"}
    assert snapshot is not None
    assert snapshot.job_id == job.id
    assert snapshot.dataset == "cn_stock_news"
    assert snapshot.row_count == 1


def test_stock_research_raw_job_persists_adapter_records() -> None:
    from app.datahub.jobs.stock_research_raw import (
        StockResearchRawJobRequest,
        run_stock_research_raw_job,
    )
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        value: float

        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["month", "nt_val"],
                rows=[{"month": "202604", "nt_val": self.value}],
            )

    session_local = build_session()
    now = datetime(2026, 5, 31, 9, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="tushare",
                name="TuShare Pro",
                provider_type="market_data",
                config={},
                is_active=True,
            )
        )
        db.commit()

        first_result = asyncio.run(
            run_stock_research_raw_job(
                db,
                request=StockResearchRawJobRequest(
                    job_code="raw_macro_cpi_first",
                    provider_code="tushare",
                    data_item_code="cn_macro_indicators",
                    provider_api="cn_cpi",
                    market="CN",
                ),
                raw_fetcher=FakeRawFetcher(value=102.3),
                now_factory=lambda: now,
            )
        )
        second_result = asyncio.run(
            run_stock_research_raw_job(
                db,
                request=StockResearchRawJobRequest(
                    job_code="raw_macro_cpi_second",
                    provider_code="tushare",
                    data_item_code="cn_macro_indicators",
                    provider_api="cn_cpi",
                    market="CN",
                ),
                raw_fetcher=FakeRawFetcher(value=102.8),
                now_factory=lambda: now,
            )
        )
        db.commit()

        records = list(
            db.scalars(
                select(DataItemRecord).where(
                    DataItemRecord.data_item_code == "cn_macro_indicators"
                )
            )
        )
        first_job = db.scalar(select(DataJob).where(DataJob.job_code == "raw_macro_cpi_first"))
        second_job = db.scalar(select(DataJob).where(DataJob.job_code == "raw_macro_cpi_second"))
        lineage_events = list(
            db.scalars(
                select(DataLineageEvent).where(
                    DataLineageEvent.target_table == "data_item_records"
                )
            )
        )

    assert first_result.records_inserted == 1
    assert first_result.records_updated == 0
    assert second_result.records_inserted == 1
    assert second_result.records_updated == 0
    assert len(records) == 2
    assert all(
        record.record_key == {"indicator_code": "cn_cpi", "period": "2026-04"}
        for record in records
    )
    assert {record.values["nt_val"] for record in records} == {102.3, 102.8}
    assert len({record.source_hash for record in records}) == 2
    assert first_job is not None
    assert first_job.records_inserted == 1
    assert first_job.records_updated == 0
    assert second_job is not None
    assert second_job.records_inserted == 1
    assert second_job.records_updated == 0
    assert {event.job_id for event in lineage_events} == {first_job.id, second_job.id}
    assert lineage_events[0].target_ref == {
        "data_item_code": "cn_macro_indicators",
        "provider_code": "tushare",
        "key": {"indicator_code": "cn_cpi", "period": "2026-04"},
    }


def test_stock_research_raw_job_materializes_announcement_evidence_for_research() -> None:
    from app.datahub.jobs.stock_research_raw import (
        StockResearchRawJobRequest,
        run_stock_research_raw_job,
    )
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["ts_code", "ann_date", "title", "url", "content"],
                rows=[
                    {
                        "ts_code": "600000.SH",
                        "ann_date": "20260530",
                        "title": "浦发银行一季度报告",
                        "url": "https://example.com/announcements/600000-2026-q1.pdf",
                        "content": "一季度经营保持稳健，资产质量保持稳定。",
                    }
                ],
            )

    session_local = build_session()
    now = datetime(2026, 5, 31, 9, 0, tzinfo=UTC)

    with session_local() as db:
        market = Market(
            code="CN",
            name="中国内地",
            country_code="CN",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(code="SSE", name="上海证券交易所", market=market)
        db.add_all(
            [
                DataProviderRecord(
                    code="tushare",
                    name="TuShare Pro",
                    provider_type="market_data",
                    config={},
                    is_active=True,
                ),
                Instrument(
                    market=market,
                    exchange=exchange,
                    symbol="600000.SH",
                    name="浦发银行",
                    instrument_type="stock",
                    lot_size=100,
                    tick_size="0.01",
                    listing_status="listed",
                ),
            ]
        )
        db.commit()

        results = [
            asyncio.run(
                run_stock_research_raw_job(
                    db,
                    request=StockResearchRawJobRequest(
                        job_code=job_code,
                        provider_code="tushare",
                        data_item_code="cn_stock_announcements",
                        provider_api="anns",
                        params={"ts_code": "600000.SH"},
                        market="CN",
                        symbols=["600000.SH"],
                    ),
                    raw_fetcher=FakeRawFetcher(),
                    now_factory=lambda: now,
                )
            )
            for job_code in ("raw_announcements_first", "raw_announcements_second")
        ]
        db.commit()

        sources = list(db.scalars(select(NewsSource)))
        documents = list(db.scalars(select(SourceDocument)))
        articles = list(db.scalars(select(NewsArticle)))
        links = list(db.scalars(select(NewsInstrumentLink)))
        jobs = list(
            db.scalars(
                select(DataJob)
                .where(DataJob.dataset == "cn_stock_announcements")
                .order_by(DataJob.job_code)
            )
        )
        document_read = SourceDocumentRead.model_validate(documents[0])

    assert results[0].records_inserted == 1
    assert results[1].records_updated == 1
    assert len(sources) == 1
    assert sources[0].code == "datahub:tushare"
    assert len(documents) == 1
    assert len(articles) == 1
    assert len(links) == 1
    assert articles[0].title == "浦发银行一季度报告"
    assert articles[0].summary == "一季度经营保持稳健，资产质量保持稳定。"
    assert articles[0].event_type == "announcement"
    assert links[0].market == "CN"
    assert links[0].symbol == "600000.SH"
    assert document_read.document_url == (
        "https://example.com/announcements/600000-2026-q1.pdf"
    )
    assert document_read.evidence_record_id is not None
    assert document_read.evidence_data_item_code == "cn_stock_announcements"
    assert document_read.evidence_known_at is not None
    assert document_read.evidence_ingested_at == now.replace(tzinfo=None)
    assert document_read.content_excerpt == "一季度经营保持稳健，资产质量保持稳定。"
    assert jobs[0].lineage["research_documents"] == {
        "created": 1,
        "updated": 0,
        "skipped": 0,
        "linked_instruments": 1,
    }
    assert jobs[1].lineage["research_documents"] == {
        "created": 0,
        "updated": 1,
        "skipped": 0,
        "linked_instruments": 0,
    }


def test_stock_research_raw_job_consumes_queued_raw_fetch_job() -> None:
    from app.datahub.jobs.stock_research_raw import run_next_stock_research_raw_jobs
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["month", "nt_val"],
                rows=[{"month": "202604", "nt_val": 50.4}],
            )

    session_local = build_session()
    now = datetime(2026, 5, 31, 10, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="tushare",
                name="TuShare Pro",
                provider_type="market_data",
                config={},
                is_active=True,
            )
        )
        queued_job = DataJob(
            job_code="queued_macro_pmi_raw",
            provider_code="tushare",
            dataset="cn_macro_indicators",
            market="CN",
            symbols=[],
            job_type="raw_fetch",
            status="queued",
            records_fetched=0,
            records_inserted=0,
            records_updated=0,
            records_failed=0,
            params={},
            lineage={"provider_api": "cn_pmi"},
        )
        db.add(queued_job)
        db.commit()

        results = asyncio.run(
            run_next_stock_research_raw_jobs(
                db,
                raw_fetcher=FakeRawFetcher(),
                limit=1,
                now_factory=lambda: now,
            )
        )
        db.commit()

        jobs = list(db.scalars(select(DataJob)))
        snapshot = db.scalar(select(DataRawSnapshot))
        record = db.scalar(select(DataItemRecord))

    assert len(results) == 1
    assert results[0].job_id == queued_job.id
    assert len(jobs) == 1
    assert jobs[0].status == "completed"
    assert jobs[0].started_at == now
    assert jobs[0].records_fetched == 1
    assert jobs[0].records_inserted == 1
    assert jobs[0].lineage["provider_api"] == "cn_pmi"
    assert snapshot is not None
    assert snapshot.job_id == queued_job.id
    assert snapshot.api_name == "cn_pmi"
    assert record is not None
    assert record.record_key == {"indicator_code": "cn_pmi", "period": "2026-04"}


def test_stock_research_raw_job_consumes_all_provider_apis_for_data_item() -> None:
    from app.datahub.jobs.stock_research_raw import run_next_stock_research_raw_jobs
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        calls: list[str]

        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            self.calls.append(api_name)
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["month", "value"],
                rows=[{"month": "202604", "value": api_name}],
            )

    session_local = build_session()
    now = datetime(2026, 5, 31, 11, 0, tzinfo=UTC)
    raw_fetcher = FakeRawFetcher(calls=[])

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="tushare",
                name="TuShare Pro",
                provider_type="market_data",
                config={},
                is_active=True,
            )
        )
        queued_job = DataJob(
            job_code="queued_macro_all_raw",
            provider_code="tushare",
            dataset="cn_macro_indicators",
            market="CN",
            symbols=[],
            job_type="raw_fetch",
            status="queued",
            records_fetched=0,
            records_inserted=0,
            records_updated=0,
            records_failed=0,
            params={},
            lineage={},
        )
        db.add(queued_job)
        db.commit()

        results = asyncio.run(
            run_next_stock_research_raw_jobs(
                db,
                raw_fetcher=raw_fetcher,
                limit=1,
                now_factory=lambda: now,
            )
        )
        db.commit()

        snapshots = list(db.scalars(select(DataRawSnapshot).order_by(DataRawSnapshot.api_name)))
        records = list(
            db.scalars(
                select(DataItemRecord).order_by(
                    DataItemRecord.record_key["indicator_code"].as_string()
                )
            )
        )

    assert raw_fetcher.calls == ["cn_pmi", "cn_cpi", "cn_ppi", "cn_m", "sf_month", "cn_gdp"]
    assert len(results) == 1
    assert results[0].records_fetched == 6
    assert results[0].records_inserted == 6
    assert len(snapshots) == 6
    assert {snapshot.api_name for snapshot in snapshots} == set(raw_fetcher.calls)
    assert len(records) == 6
    assert {record.record_key["indicator_code"] for record in records} == set(raw_fetcher.calls)
    assert records[0].lineage["provider_api"] in raw_fetcher.calls
    assert queued_job.lineage["provider_apis"] == raw_fetcher.calls


def test_stock_research_raw_job_persists_market_sentiment_records() -> None:
    from app.datahub.jobs.stock_research_raw import run_next_stock_research_raw_jobs
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["关键词", "新闻标题", "发布时间", "文章来源"],
                rows=[
                    {
                        "关键词": "600000",
                        "新闻标题": "浦发银行发布经营动态",
                        "发布时间": "2026-05-30 09:00:00",
                        "文章来源": "东方财富",
                    },
                    {
                        "关键词": "000001",
                        "新闻标题": "平安银行披露业务进展",
                        "发布时间": "2026-05-30 10:30:00",
                        "文章来源": "东方财富",
                    },
                ],
            )

    session_local = build_session()
    now = datetime(2026, 5, 31, 12, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="akshare",
                name="AKShare",
                provider_type="public",
                config={},
                is_active=True,
            )
        )
        queued_job = DataJob(
            job_code="queued_market_sentiment_raw",
            provider_code="akshare",
            dataset="cn_market_sentiment",
            market="CN_A",
            symbols=[],
            job_type="raw_fetch",
            status="queued",
            records_fetched=0,
            records_inserted=0,
            records_updated=0,
            records_failed=0,
            params={},
            lineage={},
        )
        db.add(queued_job)
        db.commit()

        results = asyncio.run(
            run_next_stock_research_raw_jobs(
                db,
                raw_fetcher=FakeRawFetcher(),
                limit=1,
                now_factory=lambda: now,
            )
        )
        db.commit()

        record = db.scalar(
            select(DataItemRecord).where(
                DataItemRecord.data_item_code == "cn_market_sentiment"
            )
        )

    assert len(results) == 1
    assert results[0].records_fetched == 2
    assert results[0].records_inserted == 1
    assert record is not None
    assert record.record_key == {"indicator_code": "stock_news_heat", "period": "2026-05-30"}
    assert record.values["article_count"] == 2
    assert record.values["related_instrument_count"] == 2
    assert record.lineage["method"] == "news_count_proxy"


def test_stock_research_raw_job_persists_akshare_index_daily_records() -> None:
    from app.datahub.jobs.stock_research_raw import run_next_stock_research_raw_jobs
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["指数代码", "日期", "开盘", "最高", "最低", "收盘", "成交量", "成交额"],
                rows=[
                    {
                        "指数代码": "000300",
                        "日期": "2026-05-14",
                        "开盘": "3800.1",
                        "最高": "3820.2",
                        "最低": "3790.3",
                        "收盘": "3810.4",
                        "成交量": "120000000",
                        "成交额": "234567890.1",
                    },
                ],
            )

    session_local = build_session()
    now = datetime(2026, 5, 31, 13, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="akshare",
                name="AKShare",
                provider_type="public",
                config={},
                is_active=True,
            )
        )
        queued_job = DataJob(
            job_code="queued_index_daily_raw",
            provider_code="akshare",
            dataset="cn_index_daily_bars",
            market="CN_A",
            symbols=["000300.SH"],
            job_type="raw_fetch",
            status="queued",
            records_fetched=0,
            records_inserted=0,
            records_updated=0,
            records_failed=0,
            params={"symbol": "000300"},
            lineage={},
        )
        db.add(queued_job)
        db.commit()

        results = asyncio.run(
            run_next_stock_research_raw_jobs(
                db,
                raw_fetcher=FakeRawFetcher(),
                limit=1,
                now_factory=lambda: now,
            )
        )
        db.commit()

        record = db.scalar(
            select(DataItemRecord).where(
                DataItemRecord.data_item_code == "cn_index_daily_bars"
            )
        )

    assert len(results) == 1
    assert results[0].records_fetched == 1
    assert results[0].records_inserted == 1
    assert record is not None
    assert record.provider_code == "akshare"
    assert record.record_key == {"index_code": "000300.SH", "trade_date": "2026-05-14"}
    assert record.values["close"] == "3810.4"


def test_stock_research_raw_job_filters_params_per_provider_api() -> None:
    from app.datahub.jobs.stock_research_raw import run_next_stock_research_raw_jobs
    from app.datahub.raw_fetcher import RawDataResult

    @dataclass
    class FakeRawFetcher:
        calls: list[tuple[str, dict[str, object]]]

        async def fetch(
            self,
            provider_code: str,
            api_name: str,
            params: dict[str, object],
        ) -> RawDataResult:
            self.calls.append((api_name, params))
            return RawDataResult(
                provider_code=provider_code,
                api_name=api_name,
                params=params,
                fields=["ts_code", "trade_date", "net_mf_amount"],
                rows=[
                    {
                        "ts_code": "600000.SH",
                        "trade_date": "20260514",
                        "net_mf_amount": 66.7,
                    }
                ],
            )

    session_local = build_session()
    raw_fetcher = FakeRawFetcher(calls=[])
    now = datetime(2026, 5, 31, 14, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataProviderRecord(
                code="tushare",
                name="TuShare Pro",
                provider_type="market_data",
                config={},
                is_active=True,
            )
        )
        queued_job = DataJob(
            job_code="queued_money_flow_raw",
            provider_code="tushare",
            dataset="cn_a_money_flow",
            market="CN_A",
            symbols=["600000.SH"],
            job_type="raw_fetch",
            status="queued",
            records_fetched=0,
            records_inserted=0,
            records_updated=0,
            records_failed=0,
            params={
                "ts_code": "600000.SH",
                "start": "2026-05-14",
                "end": "2026-05-15",
                "unexpected": "ignored",
            },
            lineage={},
        )
        db.add(queued_job)
        db.commit()

        results = asyncio.run(
            run_next_stock_research_raw_jobs(
                db,
                raw_fetcher=raw_fetcher,
                limit=1,
                now_factory=lambda: now,
            )
        )
        db.commit()

    assert len(results) == 1
    assert raw_fetcher.calls == [
        (
            "moneyflow",
            {
                "ts_code": "600000.SH",
                "start_date": "2026-05-14",
                "end_date": "2026-05-15",
            },
        ),
        (
            "moneyflow_hsgt",
            {
                "start_date": "2026-05-14",
                "end_date": "2026-05-15",
            },
        ),
        (
            "hsgt_top10",
            {
                "ts_code": "600000.SH",
                "start_date": "2026-05-14",
                "end_date": "2026-05-15",
            },
        ),
    ]


def test_datahub_raw_worker_cli_parser_defaults_to_one_batch() -> None:
    from app.cli.datahub_raw_worker import build_parser

    args = build_parser().parse_args([])

    assert args.limit == 10
    assert args.database_url is None
