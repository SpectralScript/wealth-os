from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.datahub.providers.common import NormalizedFxRate
from app.datahub.providers.fred_fx_provider import (
    FRED_H10_PROVIDER_CODE,
    FRED_H10_TRANSFORM_VERSION,
)
from app.models import (
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    FxRateRecord,
)
from app.services.auth import write_audit
from app.services.fx_rates import FX_DATASET_CODE, record_fx_rate

FRED_H10_MAX_AGE_DAYS = 10
FX_QUALITY_ISSUE_TYPES = (
    "FX_RATE_GAP",
    "FX_RATE_STALE",
)


class FxRateFetcher(Protocol):
    async def fetch_fx_rates(
        self,
        *,
        pairs: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedFxRate]: ...


class FxRateDataJobError(ValueError):
    def __init__(self, message: str, *, job_id: str) -> None:
        super().__init__(message)
        self.job_id = job_id


@dataclass(frozen=True)
class FxRateDataJobRequest:
    user_id: str | None
    job_code: str
    pairs: list[str]
    start: date
    end: date


@dataclass(frozen=True)
class FxRateDataJobResult:
    job_id: str
    records_fetched: int
    records_inserted: int
    records_reused: int
    quality_issue_count: int


async def run_fred_fx_data_job(
    db: Session,
    *,
    request: FxRateDataJobRequest,
    provider: FxRateFetcher,
) -> FxRateDataJobResult:
    provider_record = _ensure_fred_provider(db)
    _ensure_fred_selection(db)
    started_at = now_china()
    job = DataJob(
        job_code=request.job_code,
        provider_code=FRED_H10_PROVIDER_CODE,
        dataset=FX_DATASET_CODE,
        market="FX",
        symbols=request.pairs,
        job_type="sync_fx_rates",
        status="running",
        started_at=started_at,
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params={
            "start": request.start.isoformat(),
            "end": request.end.isoformat(),
            "pairs": request.pairs,
        },
        lineage={
            "provider_type": provider_record.provider_type,
            "source": "Federal Reserve Board H.10 via FRED",
            "transform_version": FRED_H10_TRANSFORM_VERSION,
            "release_cadence": "weekly_previous_business_week",
            "max_age_days": FRED_H10_MAX_AGE_DAYS,
        },
    )
    db.add(job)
    db.flush()

    try:
        with db.begin_nested():
            rates = await provider.fetch_fx_rates(
                pairs=request.pairs,
                start=request.start,
                end=request.end,
            )
            _validate_pair_coverage(rates, request.pairs)
            existing_by_identity = _existing_fx_rates(
                db,
                provider_record=provider_record,
                start=request.start,
                end=request.end,
            )
            inserted = 0
            reused = 0
            for rate in rates:
                identity = (
                    rate.base_currency,
                    rate.quote_currency,
                    rate.rate_date,
                    rate.source_hash,
                )
                existing = existing_by_identity.get(identity)
                record = record_fx_rate(
                    db,
                    user_id=request.user_id,
                    provider_code=FRED_H10_PROVIDER_CODE,
                    base_currency=rate.base_currency,
                    quote_currency=rate.quote_currency,
                    rate_date=rate.rate_date,
                    rate=rate.rate,
                    known_at=started_at,
                    source_reference=rate.source_reference,
                    provided_source_hash=rate.source_hash,
                    write_audit_event=False,
                    provider_record=provider_record,
                    known_existing=existing,
                    known_existing_checked=True,
                    ensure_provider_selection=False,
                )
                if existing is None:
                    inserted += 1
                else:
                    reused += 1
                db.add(_build_lineage_event(job=job, record=record, rate=rate))

            findings = _build_quality_findings(
                rates=rates,
                requested_pairs=request.pairs,
                requested_start=request.start,
                requested_end=request.end,
            )
            _replace_open_quality_issues(
                db,
                user_id=request.user_id,
                findings=findings,
                requested_pairs=request.pairs,
            )

            job.status = "completed"
            job.finished_at = now_china()
            job.records_fetched = len(rates)
            job.records_inserted = inserted
            job.records_updated = 0
            job.records_failed = 0
            job.lineage = {
                **job.lineage,
                "records_reused": reused,
                "quality_issue_count": len(findings),
                "source_hash_semantics": "official_value_revision",
            }
            write_audit(
                db,
                action="market_data.fx_rates_synced",
                entity_type="data_job",
                entity_id=job.id,
                user_id=request.user_id,
                message="已同步 Federal Reserve H.10 正式 FX 历史。",
                details={
                    "provider_code": FRED_H10_PROVIDER_CODE,
                    "pairs": request.pairs,
                    "start": request.start.isoformat(),
                    "end": request.end.isoformat(),
                    "records_fetched": len(rates),
                    "records_inserted": inserted,
                    "records_reused": reused,
                    "quality_issue_count": len(findings),
                },
            )
            db.flush()

        return FxRateDataJobResult(
            job_id=job.id,
            records_fetched=len(rates),
            records_inserted=inserted,
            records_reused=reused,
            quality_issue_count=len(findings),
        )
    except Exception as exc:
        job.status = "failed"
        job.finished_at = now_china()
        job.error_message = str(exc)[:2000]
        job.records_failed = 1
        db.flush()
        raise FxRateDataJobError(str(exc), job_id=job.id) from exc


def _ensure_fred_provider(db: Session) -> DataProviderRecord:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == FRED_H10_PROVIDER_CODE)
    )
    config: dict[str, object] = {
        "scope": "global_fx_rates",
        "authority": "Federal Reserve Board H.10",
        "distribution": "Federal Reserve Bank of St. Louis FRED",
        "series_ids": ["DEXCHUS", "DEXHKUS"],
        "max_age_days": FRED_H10_MAX_AGE_DAYS,
    }
    if provider is None:
        provider = DataProviderRecord(
            code=FRED_H10_PROVIDER_CODE,
            name="Federal Reserve H.10（FRED）",
            provider_type="official_api",
            config=config,
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider
    if not provider.is_active:
        raise ValueError("Federal Reserve H.10 FX 数据源已停用。")
    provider.name = "Federal Reserve H.10（FRED）"
    provider.provider_type = "official_api"
    provider.config = {**provider.config, **config}
    db.flush()
    return provider


def _ensure_fred_selection(db: Session) -> DataSourceSelection:
    selection = db.scalar(
        select(DataSourceSelection).where(
            DataSourceSelection.dataset == FX_DATASET_CODE,
            DataSourceSelection.market.is_(None),
            DataSourceSelection.provider_code == FRED_H10_PROVIDER_CODE,
        )
    )
    if selection is None:
        selection = DataSourceSelection(
            dataset=FX_DATASET_CODE,
            market=None,
            provider_code=FRED_H10_PROVIDER_CODE,
            priority=20,
            is_enabled=True,
            purpose="primary",
            config={"max_age_days": FRED_H10_MAX_AGE_DAYS},
            notes=(
                "Federal Reserve H.10 官方日度参考汇率；"
                "周一发布上一营业周，允许最多 10 个自然日陈旧。"
            ),
        )
        db.add(selection)
    else:
        selection.config = {
            **selection.config,
            "max_age_days": FRED_H10_MAX_AGE_DAYS,
        }
    db.flush()
    return selection


def _validate_pair_coverage(
    rates: list[NormalizedFxRate],
    requested_pairs: list[str],
) -> None:
    available_pairs = {f"{rate.base_currency}/{rate.quote_currency}" for rate in rates}
    missing_pairs = [pair for pair in requested_pairs if pair not in available_pairs]
    if missing_pairs:
        raise ValueError(f"官方 FX 数据缺少请求币种对：{', '.join(missing_pairs)}。")


def _existing_fx_rates(
    db: Session,
    *,
    provider_record: DataProviderRecord,
    start: date,
    end: date,
) -> dict[tuple[str, str, date, str], FxRateRecord]:
    records = list(
        db.scalars(
            select(FxRateRecord).where(
                FxRateRecord.provider_id == provider_record.id,
                FxRateRecord.rate_date >= start,
                FxRateRecord.rate_date <= end,
            )
        )
    )
    return {
        (
            record.base_currency,
            record.quote_currency,
            record.rate_date,
            record.source_hash,
        ): record
        for record in records
    }


def _build_lineage_event(
    *,
    job: DataJob,
    record: FxRateRecord,
    rate: NormalizedFxRate,
) -> DataLineageEvent:
    return DataLineageEvent(
        job=job,
        dataset=FX_DATASET_CODE,
        source_provider=FRED_H10_PROVIDER_CODE,
        source_ref=rate.lineage,
        target_table="fx_rate_records",
        target_ref={
            "id": record.id,
            "base_currency": record.base_currency,
            "quote_currency": record.quote_currency,
            "rate_date": record.rate_date.isoformat(),
        },
        transform_version=FRED_H10_TRANSFORM_VERSION,
        input_hash=rate.source_hash,
        output_hash=record.source_hash,
    )


def _build_quality_findings(
    *,
    rates: list[NormalizedFxRate],
    requested_pairs: list[str],
    requested_start: date,
    requested_end: date,
) -> list[dict[str, object]]:
    dates_by_pair: dict[str, list[date]] = {pair: [] for pair in requested_pairs}
    for rate in rates:
        pair = f"{rate.base_currency}/{rate.quote_currency}"
        if pair in dates_by_pair:
            dates_by_pair[pair].append(rate.rate_date)

    findings: list[dict[str, object]] = []
    for pair, rate_dates in dates_by_pair.items():
        unique_dates = sorted(set(rate_dates))
        leading_gap_days = (unique_dates[0] - requested_start).days
        if leading_gap_days > FRED_H10_MAX_AGE_DAYS:
            findings.append(
                {
                    "symbol": pair,
                    "issue_type": "FX_RATE_GAP",
                    "severity": "warning",
                    "issue_date": unique_dates[0],
                    "description": (
                        f"{pair} 从请求开始日 {requested_start.isoformat()} 到首条官方汇率 "
                        f"{unique_dates[0].isoformat()} 间隔 {leading_gap_days} 天。"
                    ),
                    "evidence": {
                        "requested_start": requested_start.isoformat(),
                        "first_rate_date": unique_dates[0].isoformat(),
                        "gap_days": leading_gap_days,
                        "max_age_days": FRED_H10_MAX_AGE_DAYS,
                    },
                }
            )
        for previous_date, current_date in zip(
            unique_dates,
            unique_dates[1:],
            strict=False,
        ):
            gap_days = (current_date - previous_date).days
            if gap_days > FRED_H10_MAX_AGE_DAYS:
                findings.append(
                    {
                        "symbol": pair,
                        "issue_type": "FX_RATE_GAP",
                        "severity": "warning",
                        "issue_date": current_date,
                        "description": (
                            f"{pair} 官方汇率在 {previous_date.isoformat()} 至 "
                            f"{current_date.isoformat()} 之间间隔 {gap_days} 天。"
                        ),
                        "evidence": {
                            "previous_rate_date": previous_date.isoformat(),
                            "current_rate_date": current_date.isoformat(),
                            "gap_days": gap_days,
                            "max_age_days": FRED_H10_MAX_AGE_DAYS,
                        },
                    }
                )
        latest_date = unique_dates[-1]
        age_days = (requested_end - latest_date).days
        if age_days > FRED_H10_MAX_AGE_DAYS:
            findings.append(
                {
                    "symbol": pair,
                    "issue_type": "FX_RATE_STALE",
                    "severity": "warning",
                    "issue_date": requested_end,
                    "description": (
                        f"{pair} 截至 {requested_end.isoformat()} 的最新官方汇率为 "
                        f"{latest_date.isoformat()}，已陈旧 {age_days} 天。"
                    ),
                    "evidence": {
                        "latest_rate_date": latest_date.isoformat(),
                        "requested_end": requested_end.isoformat(),
                        "age_days": age_days,
                        "max_age_days": FRED_H10_MAX_AGE_DAYS,
                    },
                }
            )
    return findings


def _replace_open_quality_issues(
    db: Session,
    *,
    user_id: str | None,
    findings: list[dict[str, object]],
    requested_pairs: list[str],
) -> None:
    existing = list(
        db.scalars(
            select(DataQualityIssue).where(
                DataQualityIssue.dataset == FX_DATASET_CODE,
                DataQualityIssue.provider_code == FRED_H10_PROVIDER_CODE,
                DataQualityIssue.symbol.in_(requested_pairs),
                DataQualityIssue.issue_type.in_(FX_QUALITY_ISSUE_TYPES),
                DataQualityIssue.status == "OPEN",
            )
        )
    )
    resolved_at = now_china()
    for issue in existing:
        issue.status = "RESOLVED"
        issue.resolved_by = user_id
        issue.resolved_at = resolved_at
    for finding in findings:
        db.add(
            DataQualityIssue(
                dataset=FX_DATASET_CODE,
                provider_code=FRED_H10_PROVIDER_CODE,
                market="FX",
                symbol=str(finding["symbol"]),
                issue_type=str(finding["issue_type"]),
                severity=str(finding["severity"]),
                issue_date=finding["issue_date"],
                description=str(finding["description"]),
                evidence=finding["evidence"],
                status="OPEN",
            )
        )
