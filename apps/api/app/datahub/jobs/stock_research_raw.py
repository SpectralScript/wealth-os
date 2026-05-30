from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.datahub.adapters.generic import NormalizedDataItemRow
from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY
from app.datahub.jobs.data_item_records import persist_data_item_rows
from app.datahub.raw_fetcher import RawDataResult
from app.models import DataJob, DataProviderRecord, DataRawSnapshot


class RawFetcher(Protocol):
    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
    ) -> RawDataResult: ...


@dataclass(frozen=True)
class StockResearchRawJobRequest:
    job_code: str
    provider_code: str
    data_item_code: str
    provider_api: str
    params: dict[str, object] = field(default_factory=dict)
    market: str | None = None
    symbols: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class StockResearchRawJobResult:
    job_id: str
    snapshot_id: str
    records_fetched: int
    records_inserted: int = 0
    records_updated: int = 0
    records_failed: int = 0


async def run_stock_research_raw_job(
    db: Session,
    *,
    request: StockResearchRawJobRequest,
    raw_fetcher: RawFetcher,
    now_factory: Callable[[], datetime] = now_china,
) -> StockResearchRawJobResult:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == request.provider_code)
    )
    if provider is None:
        raise ValueError(f"Data provider does not exist: {request.provider_code}")
    if not provider.is_active:
        raise ValueError(f"Data provider is not active: {request.provider_code}")

    started_at = now_factory()
    job = DataJob(
        job_code=request.job_code,
        provider_code=request.provider_code,
        dataset=request.data_item_code,
        market=request.market,
        symbols=request.symbols,
        job_type="raw_fetch",
        status="running",
        started_at=started_at,
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params=dict(request.params),
        lineage={
            "provider_api": request.provider_api,
            "provider_type": provider.provider_type,
        },
    )
    db.add(job)
    db.flush()

    try:
        raw_result = await raw_fetcher.fetch(
            request.provider_code,
            request.provider_api,
            dict(request.params),
        )
        snapshot = DataRawSnapshot(
            job=job,
            **raw_result.to_snapshot_values(dataset=request.data_item_code),
        )
        db.add(snapshot)
        db.flush()

        inserted, updated, failed = persist_adapter_records(
            db,
            request=request,
            job=job,
            raw_result=raw_result,
            observed_at=started_at,
        )
        job.status = "completed"
        job.finished_at = now_factory()
        job.records_fetched = raw_result.row_count
        job.records_inserted = inserted
        job.records_updated = updated
        job.records_failed = failed
        db.flush()

        return StockResearchRawJobResult(
            job_id=job.id,
            snapshot_id=snapshot.id,
            records_fetched=raw_result.row_count,
            records_inserted=inserted,
            records_updated=updated,
            records_failed=failed,
        )
    except Exception as exc:
        job.status = "failed"
        job.finished_at = now_factory()
        job.error_message = str(exc)
        db.flush()
        raise


def persist_adapter_records(
    db: Session,
    *,
    request: StockResearchRawJobRequest,
    job: DataJob,
    raw_result: RawDataResult,
    observed_at: datetime,
) -> tuple[int, int, int]:
    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY.get(request.data_item_code)
    if adapter is None or adapter.target_table != "data_item_records":
        return 0, 0, 0

    normalized = adapter.normalize(
        provider_code=request.provider_code,
        provider_api=request.provider_api,
        rows=raw_result.rows,
    )
    rows = [row for row in normalized if isinstance(row, NormalizedDataItemRow)]
    persist_result = persist_data_item_rows(
        db,
        job=job,
        rows=rows,
        transform_version=adapter.transform_version,
        observed_at=observed_at,
    )
    failed = max(raw_result.row_count - len(rows), 0)
    return persist_result.records_inserted, persist_result.records_updated, failed
