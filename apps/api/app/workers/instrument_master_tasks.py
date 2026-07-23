import logging

from app.application.data_background import sync_cn_a_instrument_master_use_case
from app.db.session import SessionLocal
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


@data_celery_app.task(
    name="wealth_quant.market.sync_cn_a_instrument_master",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def sync_cn_a_instrument_master_task() -> None:
    with SessionLocal() as db:
        try:
            result = sync_cn_a_instrument_master_use_case(db)
            logger.info(
                "A 股证券主数据自动同步完成：获取 %s 条，新增 %s 条，更新 %s 条。",
                result.records_fetched,
                result.records_inserted,
                result.records_updated,
            )
        except Exception:
            logger.exception("A 股证券主数据自动同步失败。")
            raise
