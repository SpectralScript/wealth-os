import asyncio
import logging
from datetime import timedelta

from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.jobs.fx_rates import (
    FxRateDataJobError,
    FxRateDataJobRequest,
    run_fred_fx_data_job,
)
from app.datahub.providers.fred_fx_provider import FredH10FxProvider
from app.db.session import SessionLocal
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@data_celery_app.task(
    name="wealth_quant.fx.sync_fred_h10",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def sync_fred_h10_fx_task() -> None:
    end = now_china().date()
    start = end - timedelta(days=settings.fx_auto_sync_lookback_days)
    with SessionLocal() as db:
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
            logger.info(
                "官方 FX 自动同步完成：获取 %s 条，新增 %s 条，复用 %s 条。",
                result.records_fetched,
                result.records_inserted,
                result.records_reused,
            )
        except FxRateDataJobError as exc:
            db.commit()
            logger.error(
                "官方 FX 自动同步失败，任务 %s 已保留：%s",
                exc.job_id,
                exc,
            )
            raise
        except Exception:
            db.rollback()
            logger.exception("官方 FX 自动同步在创建任务前失败。")
            raise
