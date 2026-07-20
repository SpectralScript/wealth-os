import asyncio
import logging
from typing import cast

from sqlalchemy import select

from app.core.time import now_china
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
    AshareDatasetJobRequest,
    run_ashare_dataset_job,
)
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import build_provider_client
from app.db.session import SessionLocal
from app.models import DataProviderRecord
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


@data_celery_app.task(
    name="wealth_quant.market.sync_cn_a_instrument_master",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def sync_cn_a_instrument_master_task() -> None:
    with SessionLocal() as db:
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
            logger.info(
                "A 股证券主数据自动同步完成：获取 %s 条，新增 %s 条，更新 %s 条。",
                result.records_fetched,
                result.records_inserted,
                result.records_updated,
            )
        except Exception:
            try:
                db.commit()
            except Exception:
                db.rollback()
            logger.exception("A 股证券主数据自动同步失败。")
            raise
