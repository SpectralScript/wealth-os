import asyncio
from datetime import timedelta
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import now_china
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
    AshareDatasetJobRequest,
    AshareDatasetJobResult,
    run_ashare_dataset_job,
)
from app.datahub.jobs.fx_rates import (
    FxRateDataJobError,
    FxRateDataJobRequest,
    FxRateDataJobResult,
    run_fred_fx_data_job,
)
from app.datahub.jobs.trading_statuses import (
    TradingStatusDataJobError,
    TradingStatusDataJobRequest,
    TradingStatusDataJobResult,
    TradingStatusFetcher,
    run_trading_status_data_job,
)
from app.datahub.providers.fred_fx_provider import FredH10FxProvider
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import build_provider_client
from app.models import DataProviderRecord
from app.services.document_archives import (
    DocumentArchiveEnqueueSummary,
    DocumentArchiveProcessSummary,
    enqueue_eligible_document_archives,
    process_due_document_archives,
)
from app.services.document_extractions import (
    ExtractionSummary,
    enqueue_document_extractions,
    process_document_extractions,
)

__all__ = ["FxRateDataJobError", "TradingStatusDataJobError"]


def archive_source_documents_use_case(
    db: Session,
    *,
    settings: Settings,
) -> tuple[
    DocumentArchiveEnqueueSummary,
    DocumentArchiveProcessSummary,
    ExtractionSummary,
    ExtractionSummary,
]:
    try:
        archive_enqueue = enqueue_eligible_document_archives(db, settings=settings)
        archive_process = process_due_document_archives(db, settings=settings)
        extraction_enqueue = enqueue_document_extractions(db)
        extraction_process = process_document_extractions(db, settings=settings)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return archive_enqueue, archive_process, extraction_enqueue, extraction_process


def sync_fred_h10_fx_use_case(
    db: Session,
    *,
    settings: Settings,
) -> FxRateDataJobResult:
    end = now_china().date()
    start = end - timedelta(days=settings.fx_auto_sync_lookback_days)
    try:
        result = asyncio.run(
            run_fred_fx_data_job(
                db,
                request=FxRateDataJobRequest(
                    user_id=None,
                    job_code=f"fred-h10-auto-{now_china():%Y%m%d%H%M%S}",
                    pairs=["USD/CNY", "USD/HKD", "HKD/CNY"],
                    start=start,
                    end=end,
                ),
                provider=FredH10FxProvider(),
            )
        )
        db.commit()
        return result
    except FxRateDataJobError:
        db.commit()
        raise
    except Exception:
        db.rollback()
        raise


def sync_cn_a_instrument_master_use_case(db: Session) -> AshareDatasetJobResult:
    try:
        provider_record = db.scalar(
            select(DataProviderRecord).where(DataProviderRecord.code == "tushare")
        )
        if provider_record is None:
            raise ValueError("TuShare 数据源尚未注册，请先完成 A 股启动引导。")
        provider_client = build_provider_client(provider_record)
        if not isinstance(provider_client, TushareProvider):
            raise ValueError("TuShare 证券主数据适配器不可用。")
        result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=AshareDatasetJobRequest(
                    job_code=f"tushare-stock-basic-auto-{now_china():%Y%m%d%H%M%S}",
                    provider_code="tushare",
                    dataset="cn_a_instruments",
                ),
                provider=cast(AshareDatasetFetcher, provider_client),
            )
        )
        db.commit()
        return result
    except Exception:
        try:
            db.commit()
        except Exception:
            db.rollback()
        raise


def sync_cn_a_trading_statuses_use_case(
    db: Session,
    *,
    settings: Settings,
) -> TradingStatusDataJobResult:
    end = now_china().date()
    start = end - timedelta(days=settings.trading_status_auto_sync_lookback_days - 1)
    try:
        provider_record = db.scalar(
            select(DataProviderRecord).where(DataProviderRecord.code == "tushare")
        )
        provider_client = (
            build_provider_client(provider_record)
            if provider_record is not None
            else TushareProvider.from_settings(settings)
        )
        if not isinstance(provider_client, TushareProvider):
            raise ValueError("TuShare 停复牌同步适配器不可用。")
        result = asyncio.run(
            run_trading_status_data_job(
                db,
                request=TradingStatusDataJobRequest(
                    user_id=None,
                    job_code=f"tushare-suspend-d-auto-{now_china():%Y%m%d%H%M%S}",
                    start=start,
                    end=end,
                ),
                provider=cast(TradingStatusFetcher, provider_client),
            )
        )
        db.commit()
        return result
    except TradingStatusDataJobError:
        db.commit()
        raise
    except Exception:
        db.rollback()
        raise
