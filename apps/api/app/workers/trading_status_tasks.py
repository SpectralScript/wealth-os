import asyncio
import logging
from datetime import timedelta
from typing import cast

from sqlalchemy import select

from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.jobs.trading_statuses import (
    TradingStatusDataJobError,
    TradingStatusDataJobRequest,
    TradingStatusFetcher,
    run_trading_status_data_job,
)
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import build_provider_client
from app.db.session import SessionLocal
from app.models import DataProviderRecord
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@data_celery_app.task(
    name="wealth_quant.market.sync_cn_a_trading_statuses",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def sync_cn_a_trading_statuses_task() -> None:
    end = now_china().date()
    start = end - timedelta(days=settings.trading_status_auto_sync_lookback_days - 1)
    with SessionLocal() as db:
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
            logger.info(
                "A 股停复牌自动同步完成：原始事件 %s 条，生成 %s 条，新增 %s 条，复用 %s 条。",
                result.raw_event_count,
                result.generated_record_count,
                result.records_inserted,
                result.records_reused,
            )
        except TradingStatusDataJobError as exc:
            db.commit()
            logger.error(
                "A 股停复牌自动同步失败，任务 %s 已保留：%s",
                exc.job_id,
                exc,
            )
            raise
        except Exception:
            db.rollback()
            logger.exception("A 股停复牌自动同步在创建任务前失败。")
            raise
