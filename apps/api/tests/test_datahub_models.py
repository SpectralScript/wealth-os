from datetime import UTC, date, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import (
    DataItemRecord,
    DataJob,
    DataLineageEvent,
    DataProviderHealth,
    DataQualityIssue,
    DataRawSnapshot,
)


def build_session() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_datahub_models_persist_provider_health_job_quality_and_lineage() -> None:
    session_local = build_session()
    checked_at = datetime(2026, 5, 17, 9, 0, tzinfo=UTC)

    with session_local() as db:
        job = DataJob(
            job_code="cn_daily_bar_sync_20260517",
            provider_code="tushare",
            dataset="cn_a_daily_bars",
            market="CN_A",
            symbols=["600000.SH", "000001.SZ"],
            job_type="scheduled_sync",
            status="completed",
            started_at=checked_at,
            finished_at=datetime(2026, 5, 17, 9, 1, tzinfo=UTC),
            records_fetched=2,
            records_inserted=1,
            records_updated=1,
            records_failed=0,
            params={"start": "2026-05-16", "end": "2026-05-16"},
            lineage={"source": "tushare.daily"},
        )
        db.add_all(
            [
                DataProviderHealth(
                    provider_code="tushare",
                    status="OK",
                    checked_at=checked_at,
                    last_success_at=checked_at,
                    last_failure_at=None,
                    failure_reason=None,
                    latency_ms=120,
                    details={"quota_remaining": 1000},
                ),
                job,
                DataQualityIssue(
                    dataset="cn_a_daily_bars",
                    provider_code="tushare",
                    market="CN_A",
                    symbol="600000.SH",
                    issue_type="STALE_DATA",
                    severity="warning",
                    issue_date=date(2026, 5, 16),
                    description="最近交易日日 K 尚未同步。",
                    evidence={"latest_trade_date": "2026-05-15"},
                    status="OPEN",
                ),
                DataLineageEvent(
                    job=job,
                    dataset="cn_a_daily_bars",
                    source_provider="tushare",
                    source_ref={"api": "daily", "trade_date": "20260516"},
                    target_table="daily_bars",
                    target_ref={"market": "CN_A", "symbol": "600000.SH"},
                    transform_version="daily-bars-normalizer-v1",
                    input_hash="raw-hash",
                    output_hash="core-hash",
                ),
            ]
        )
        db.commit()

        stored_job = db.scalar(select(DataJob).where(DataJob.job_code == job.job_code))
        issue = db.scalar(select(DataQualityIssue).where(DataQualityIssue.symbol == "600000.SH"))
        health = db.scalar(
            select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
        )
        lineage = db.scalar(
            select(DataLineageEvent).where(DataLineageEvent.source_provider == "tushare")
        )

    assert stored_job is not None
    assert stored_job.symbols == ["600000.SH", "000001.SZ"]
    assert stored_job.records_inserted == 1
    assert issue is not None
    assert issue.status == "OPEN"
    assert issue.evidence["latest_trade_date"] == "2026-05-15"
    assert health is not None
    assert health.status == "OK"
    assert health.details["quota_remaining"] == 1000
    assert lineage is not None
    assert lineage.job_id == stored_job.id
    assert lineage.target_table == "daily_bars"


def test_data_raw_snapshot_persists_raw_fetch_audit() -> None:
    session_local = build_session()
    checked_at = datetime(2026, 5, 30, 9, 0, tzinfo=UTC)

    with session_local() as db:
        job = DataJob(
            job_code="raw_cn_stock_news_20260530",
            provider_code="akshare",
            dataset="cn_stock_news",
            market="CN",
            symbols=["600000.SH"],
            job_type="raw_fetch",
            status="completed",
            started_at=checked_at,
            finished_at=checked_at,
            records_fetched=1,
            records_inserted=0,
            records_updated=0,
            records_failed=0,
            params={"symbol": "600000"},
            lineage={"source": "akshare.stock_news_em"},
        )
        snapshot = DataRawSnapshot(
            job=job,
            provider_code="akshare",
            api_name="stock_news_em",
            dataset="cn_stock_news",
            params={"symbol": "600000"},
            fields=["标题", "发布时间"],
            row_count=1,
            payload_hash="sha256:raw-payload",
            payload={"rows": [{"标题": "浦发银行新闻", "发布时间": "2026-05-30 09:00:00"}]},
        )
        db.add(snapshot)
        db.commit()

        stored_snapshot = db.scalar(
            select(DataRawSnapshot).where(DataRawSnapshot.api_name == "stock_news_em")
        )

    assert stored_snapshot is not None
    assert stored_snapshot.job_id == job.id
    assert stored_snapshot.provider_code == "akshare"
    assert stored_snapshot.dataset == "cn_stock_news"
    assert stored_snapshot.params["symbol"] == "600000"
    assert stored_snapshot.fields == ["标题", "发布时间"]
    assert stored_snapshot.row_count == 1
    assert stored_snapshot.payload_hash == "sha256:raw-payload"
    assert stored_snapshot.payload["rows"][0]["标题"] == "浦发银行新闻"


def test_data_item_record_persists_normalized_generic_data() -> None:
    session_local = build_session()
    observed_at = datetime(2026, 5, 31, 9, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            DataItemRecord(
                data_item_code="cn_macro_indicators",
                provider_code="akshare",
                record_key={"indicator_code": "macro_china_pmi", "period": "2026-04"},
                key_hash="sha256:key",
                values={"value": 50.4, "unit": "%"},
                lineage={"provider_api": "macro_china_pmi"},
                source_hash="sha256:source",
                observed_at=observed_at,
                effective_at=observed_at,
                known_at=observed_at,
                ingested_at=observed_at,
            )
        )
        db.commit()

        record = db.scalar(
            select(DataItemRecord).where(
                DataItemRecord.data_item_code == "cn_macro_indicators"
            )
        )

    assert record is not None
    assert record.provider_code == "akshare"
    assert record.record_key == {"indicator_code": "macro_china_pmi", "period": "2026-04"}
    assert record.key_hash == "sha256:key"
    assert record.values["value"] == 50.4
    assert record.lineage["provider_api"] == "macro_china_pmi"
    assert record.source_hash == "sha256:source"
    assert record.observed_at == observed_at.replace(tzinfo=None)
