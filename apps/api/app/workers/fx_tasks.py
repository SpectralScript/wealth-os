import logging

from app.application.data_background import FxRateDataJobError, sync_fred_h10_fx_use_case
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@data_celery_app.task(
    name="wealth_quant.fx.sync_fred_h10",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def sync_fred_h10_fx_task() -> None:
    with SessionLocal() as db:
        try:
            result = sync_fred_h10_fx_use_case(db, settings=settings)
            logger.info(
                "官方 FX 自动同步完成：获取 %s 条，新增 %s 条，复用 %s 条。",
                result.records_fetched,
                result.records_inserted,
                result.records_reused,
            )
        except FxRateDataJobError as exc:
            logger.error("官方 FX 自动同步失败，任务 %s 已保留：%s", exc.job_id, exc)
            raise
        except Exception:
            logger.exception("官方 FX 自动同步在创建任务前失败。")
            raise
