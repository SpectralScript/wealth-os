import logging

from app.application.data_background import (
    TradingStatusDataJobError,
    sync_cn_a_trading_statuses_use_case,
)
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)
settings = get_settings()


@data_celery_app.task(
    name="wealth_quant.market.sync_cn_a_trading_statuses",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def sync_cn_a_trading_statuses_task() -> None:
    with SessionLocal() as db:
        try:
            result = sync_cn_a_trading_statuses_use_case(db, settings=settings)
            logger.info(
                "A 股停复牌自动同步完成：原始事件 %s 条，生成 %s 条，新增 %s 条，复用 %s 条。",
                result.raw_event_count,
                result.generated_record_count,
                result.records_inserted,
                result.records_reused,
            )
        except TradingStatusDataJobError as exc:
            logger.error("A 股停复牌自动同步失败，任务 %s 已保留：%s", exc.job_id, exc)
            raise
        except Exception:
            logger.exception("A 股停复牌自动同步在创建任务前失败。")
            raise
