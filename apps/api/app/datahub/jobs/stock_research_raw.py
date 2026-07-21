from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.research_documents import materialize_research_documents
from app.core.time import now_china
from app.datahub.adapters.generic import NormalizedDataItemRow
from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY
from app.datahub.catalog.stock_research import STOCK_RESEARCH_PROVIDER_API_SPECS
from app.datahub.jobs.data_item_records import persist_data_item_rows
from app.datahub.raw_fetcher import RawDataResult
from app.models import DataItemRecord, DataJob, DataProviderRecord, DataRawSnapshot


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


PROVIDER_API_PARAM_NAMES: dict[tuple[str, str], tuple[str, ...]] = {
    (api.provider_code, api.api_name): api.params for api in STOCK_RESEARCH_PROVIDER_API_SPECS
}


async def run_next_stock_research_raw_jobs(
    db: Session,
    *,
    raw_fetcher: RawFetcher,
    limit: int = 10,
    now_factory: Callable[[], datetime] = now_china,
) -> list[StockResearchRawJobResult]:
    jobs = list(
        db.scalars(
            select(DataJob)
            .where(
                DataJob.job_type == "raw_fetch",
                DataJob.status == "queued",
            )
            .order_by(DataJob.created_at)
            .limit(limit)
        )
    )
    results: list[StockResearchRawJobResult] = []
    for job in jobs:
        results.append(
            await run_existing_stock_research_raw_job(
                db,
                job=job,
                raw_fetcher=raw_fetcher,
                now_factory=now_factory,
            )
        )
    return results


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


async def run_existing_stock_research_raw_job(
    db: Session,
    *,
    job: DataJob,
    raw_fetcher: RawFetcher,
    now_factory: Callable[[], datetime] = now_china,
) -> StockResearchRawJobResult:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == job.provider_code)
    )
    if provider is None:
        raise ValueError(f"Data provider does not exist: {job.provider_code}")
    if not provider.is_active:
        raise ValueError(f"Data provider is not active: {job.provider_code}")

    provider_apis = provider_apis_for_job(job)
    started_at = now_factory()
    job.status = "running"
    job.started_at = started_at
    job.error_message = None
    job.lineage = {
        **job.lineage,
        "provider_api": provider_apis[0],
        "provider_apis": provider_apis,
        "provider_type": provider.provider_type,
    }
    db.flush()

    try:
        first_snapshot_id: str | None = None
        records_fetched = 0
        records_inserted = 0
        records_updated = 0
        records_failed = 0
        for provider_api in provider_apis:
            request_params = provider_api_params(
                provider_code=job.provider_code,
                api_name=provider_api,
                params=dict(job.params),
            )
            raw_result = await raw_fetcher.fetch(job.provider_code, provider_api, request_params)
            snapshot = DataRawSnapshot(
                job=job,
                **raw_result.to_snapshot_values(dataset=job.dataset),
            )
            db.add(snapshot)
            db.flush()
            if first_snapshot_id is None:
                first_snapshot_id = snapshot.id

            inserted, updated, failed = persist_adapter_records(
                db,
                request=StockResearchRawJobRequest(
                    job_code=job.job_code,
                    provider_code=job.provider_code,
                    data_item_code=job.dataset,
                    provider_api=provider_api,
                    params=dict(job.params),
                    market=job.market,
                    symbols=list(job.symbols),
                ),
                job=job,
                raw_result=raw_result,
                observed_at=started_at,
            )
            records_fetched += raw_result.row_count
            records_inserted += inserted
            records_updated += updated
            records_failed += failed
        job.status = "completed"
        job.finished_at = now_factory()
        job.records_fetched = records_fetched
        job.records_inserted = records_inserted
        job.records_updated = records_updated
        job.records_failed = records_failed
        db.flush()
        if first_snapshot_id is None:
            raise ValueError(f"数据项 {job.dataset} 没有可执行的数据源接口。")
        return StockResearchRawJobResult(
            job_id=job.id,
            snapshot_id=first_snapshot_id,
            records_fetched=records_fetched,
            records_inserted=records_inserted,
            records_updated=records_updated,
            records_failed=records_failed,
        )
    except Exception as exc:
        job.status = "failed"
        job.finished_at = now_factory()
        job.error_message = str(exc)
        db.flush()
        raise


def provider_apis_for_job(job: DataJob) -> list[str]:
    lineage_api = job.lineage.get("provider_api")
    if isinstance(lineage_api, str) and lineage_api.strip():
        return [lineage_api.strip()]

    lineage_apis = job.lineage.get("provider_apis")
    if isinstance(lineage_apis, list):
        provider_apis = [
            api.strip() for api in lineage_apis if isinstance(api, str) and api.strip()
        ]
        if provider_apis:
            return provider_apis

    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY.get(job.dataset)
    provider_api_names = adapter.provider_apis.get(job.provider_code) if adapter else None
    if not provider_api_names:
        raise ValueError(f"数据项 {job.dataset} 不支持数据源 {job.provider_code}。")
    return [api for api in provider_api_names.split("/") if api]


def provider_api_params(
    *,
    provider_code: str,
    api_name: str,
    params: dict[str, object],
) -> dict[str, object]:
    accepted_names = PROVIDER_API_PARAM_NAMES.get((provider_code, api_name))
    if accepted_names is None:
        return dict(params)

    normalized = normalize_raw_param_aliases(params)
    return {
        name: normalized[name]
        for name in accepted_names
        if name in normalized and normalized[name] not in (None, "")
    }


def normalize_raw_param_aliases(params: dict[str, object]) -> dict[str, object]:
    normalized = dict(params)
    if "start_date" not in normalized and "start" in normalized:
        normalized["start_date"] = normalized["start"]
    if "end_date" not in normalized and "end" in normalized:
        normalized["end_date"] = normalized["end"]
    return normalized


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
        ingested_at=observed_at,
    )
    materialized_records = list(
        db.scalars(
            select(DataItemRecord).where(DataItemRecord.id.in_(persist_result.record_ids))
        )
    )
    materialization = materialize_research_documents(db, records=materialized_records)
    if (
        materialization.created
        or materialization.updated
        or materialization.skipped
        or materialization.linked_instruments
    ):
        previous_materialization = job.lineage.get("research_documents")
        previous_counts = (
            previous_materialization if isinstance(previous_materialization, dict) else {}
        )
        job.lineage = {
            **job.lineage,
            "research_documents": {
                "created": int(previous_counts.get("created", 0)) + materialization.created,
                "updated": int(previous_counts.get("updated", 0)) + materialization.updated,
                "skipped": int(previous_counts.get("skipped", 0)) + materialization.skipped,
                "linked_instruments": int(previous_counts.get("linked_instruments", 0))
                + materialization.linked_instruments,
            },
        }
    failed = max(raw_result.row_count - len(rows), 0)
    return persist_result.records_inserted, persist_result.records_updated, failed
