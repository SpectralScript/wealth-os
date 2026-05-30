from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import DataJob, DataProviderRecord, DataRawSnapshot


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
