"""用研究队列采集有交易日的盘后市场状态。"""

from app.infrastructure.wealth_quant.market_environment import refresh_market_environment
from app.infrastructure.wealth_quant.market_intraday import refresh_market_intraday
from app.workers.celery_app import celery_app


@celery_app.task(
    name="wealth_os.market_monitor.record_close_state",
)  # type: ignore[untyped-decorator]
def record_market_close_state() -> None:
    refresh_market_environment(scheduled=True)


@celery_app.task(
    name="wealth_os.market_monitor.record_intraday",
)  # type: ignore[untyped-decorator]
def record_market_intraday() -> None:
    refresh_market_intraday()
