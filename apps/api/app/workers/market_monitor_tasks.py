"""用研究队列刷新盘后市场状态、盘中快照及题材观察。"""

from typing import Any, Literal
from uuid import uuid4

from celery.signals import task_revoked

from app.core.signal_schedule import AUCTION_START, recovery_window
from app.core.time import now_china
from app.domain.strategy_kernel import FeedError
from app.infrastructure.managed_tushare import enabled_tushare_source
from app.infrastructure.wealth_quant.factor_close_feed import refresh_factor_close_feeds
from app.infrastructure.wealth_quant.factor_daily import (
    DAILY_TASK_EXPIRY,
    refresh_daily_factor,
    schedule_daily_factors,
)
from app.infrastructure.wealth_quant.factor_preview_refresh import (
    prioritize_factor_close_previews,
    refresh_factor_previews,
)
from app.infrastructure.wealth_quant.market_anomalies import refresh_market_anomalies
from app.infrastructure.wealth_quant.market_cache import refresh_lock
from app.infrastructure.wealth_quant.market_direction_forward import (
    refresh_market_direction_forward_feeds,
)
from app.infrastructure.wealth_quant.market_environment import refresh_market_environment
from app.infrastructure.wealth_quant.market_industry_directory import (
    refresh_market_industry_directory,
)
from app.infrastructure.wealth_quant.market_instrument_search import refresh_instrument_directories
from app.infrastructure.wealth_quant.market_intraday import refresh_market_intraday
from app.infrastructure.wealth_quant.market_structure import refresh_market_structure
from app.infrastructure.wealth_quant.market_uptrend_evaluation import (
    refresh_market_uptrend_evaluation,
)
from app.infrastructure.wealth_quant.stock_clustering import refresh_stock_clustering
from app.services.signal_journal import execution, record
from app.workers.celery_app import celery_app, settings


@celery_app.task(
    name="wealth_os.market_monitor.record_close_state",
)  # type: ignore[untyped-decorator]
def record_market_close_state() -> None:
    refresh_market_environment(scheduled=True)


@celery_app.task(
    name="wealth_os.market_monitor.refresh_factor_previews",
    soft_time_limit=420,
    time_limit=480,
)  # type: ignore[untyped-decorator]
def refresh_factor_preview_batch(request_key: str | None = None, *, quick: bool = False) -> None:
    refresh_factor_previews(request_key, quick=quick)


@celery_app.task(
    name="wealth_os.market_monitor.refresh_factor_close_inputs",
)  # type: ignore[untyped-decorator]
def refresh_factor_close_batch() -> None:
    updates = refresh_factor_close_feeds()
    if updates:
        prioritize_factor_close_previews(tuple(subject for subject, _, _ in updates))
        refresh_factor_preview_batch.apply_async()
        factor_catalog.apply_async(queue=settings.celery_research_queue, expires=300)
    refresh_market_direction_forward_feeds()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_anomalies",
)  # type: ignore[untyped-decorator]
def refresh_market_anomalies_batch() -> None:
    refresh_market_anomalies()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_uptrend_evaluation",
    soft_time_limit=180,
    time_limit=195,
)  # type: ignore[untyped-decorator]
def refresh_market_uptrend_evaluation_batch() -> None:
    refresh_market_uptrend_evaluation()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_stock_clusters",
)  # type: ignore[untyped-decorator]
def refresh_market_stock_clusters() -> None:
    refresh_stock_clustering()


@celery_app.task(
    name="wealth_os.market_monitor.record_intraday",
)  # type: ignore[untyped-decorator]
def record_market_intraday() -> None:
    refresh_market_intraday()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_structure",
)  # type: ignore[untyped-decorator]
def refresh_market_structure_batch() -> None:
    refresh_market_structure()


@celery_app.task(
    name="wealth_os.market_monitor.refresh_directories",
)  # type: ignore[untyped-decorator]
def refresh_market_directories() -> None:
    source = enabled_tushare_source()
    if source is None:
        return
    refresh_instrument_directories(source)
    refresh_market_industry_directory()


@task_revoked.connect  # type: ignore[untyped-decorator]
def signal_revoked(request: Any, expired: bool, terminated: bool, **kwargs: Any) -> None:
    stages = {
        "wealth_os.resonance.close": "账户检查",
        "wealth_os.dividend.weekly": "周度配置发布",
        "wealth_os.resonance.dispatch": "实盘任务分发",
        "wealth_os.resonance.recover": "数据补查",
    }
    options = request.kwargs or {}
    if request.task not in stages or not options.get("slot"):
        return
    reason = (
        "任务超过队列有效期，未开始执行"
        if expired
        else "任务被终止"
        if terminated
        else "任务被撤销"
    )
    record(
        options["slot"],
        options.get("identity"),
        attempt=uuid4().hex,
        stage=stages[request.task],
        status="failed",
        result=reason,
        finished=now_china().isoformat(),
    )


@celery_app.task(name="wealth_os.dividend.weekly")  # type: ignore[untyped-decorator]
def update_dividend_weekly(slot: dict[str, str] | None = None) -> int:
    with execution(slot, stage="周度配置发布") as result:
        return _publish_week(slot, result)


def _publish_week(slot: dict[str, str] | None, result: dict[str, Any]) -> int:
    from app.db.session import SessionLocal
    from app.services.strategy_runtime.dividend.publication import publish

    with refresh_lock("wealth-os:weekly-publication", wait=0, renewable=True) as acquired:
        if not acquired:
            result.update(status="skipped", result="已有周度发布任务运行，未重复发布")
            return 0
        with SessionLocal() as db:
            count = publish(db)
    result.update(status="skipped", result="周度配置已检查，当前时间不在信号分发窗口")
    # 周包可能在原任务截止后才提交。盘后分发从发布完成时重新计时，竞价仍继承原截止。
    now = now_china()
    if AUCTION_START <= (now.hour, now.minute) < (9, 25):
        cutoff = now.replace(hour=9, minute=25, second=0, microsecond=0)
        dispatch_resonance.apply_async(
            kwargs={"dividend_only": True, **({"slot": slot} if slot else {})}, expires=cutoff
        )
    elif (now.hour, now.minute) < AUCTION_START or now.hour >= 17:
        dispatch_resonance.apply_async(expires=1200, **({"kwargs": {"slot": slot}} if slot else {}))
    if (now.hour, now.minute) < (9, 25) or now.hour >= 17:
        result.update(status="queued", result="周度配置已检查，等待分发至实盘")
    if count:
        update_history.apply_async(kwargs={"kind": "dividend"}, expires=3300)
    return count


@celery_app.task(name="wealth_os.resonance.recover")  # type: ignore[untyped-decorator]
def recover_resonance(slot: dict[str, str] | None = None) -> None:
    from app.db.session import SessionLocal
    from app.services.signal_recovery import pending_runs

    now = now_china()
    # 早盘给周目标最后的补齐机会，单户检查由独立竞价时点接管。
    weekly_only = now.weekday() < 5 and (8, 20) <= (now.hour, now.minute) < (9, 15)
    if not recovery_window(now) and not weekly_only:
        return
    try:
        with SessionLocal() as db:
            pending = pending_runs(db)
    except Exception as exc:
        if slot:
            record(
                slot,
                None,
                attempt=uuid4().hex,
                stage="数据补查",
                started=now.isoformat(),
                finished=now_china().isoformat(),
                status="failed",
                result=str(exc)
                if isinstance(exc, FeedError)
                else f"检查数据缺口失败（{type(exc).__name__}）",
            )
        raise
    if pending is None:
        update_dividend_weekly.apply_async(
            expires=120, **({"kwargs": {"slot": slot}} if slot else {})
        )
        return
    if weekly_only:
        return
    for identity, version in pending:
        update_resonance.apply_async(
            kwargs={
                "identity": identity,
                "recovery_version": version,
                **({"slot": slot} if slot else {}),
            },
            expires=120,
        )


def _live_ids(dividend_only: bool, ddr_only: bool) -> list[str]:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.domain.strategy_core import STRATEGIES, Family, published_codes
    from app.models.resonance import ResonanceRun

    query = select(ResonanceRun.id).where(
        ResonanceRun.mode == "live",
        ResonanceRun.strategy.in_(
            [
                code
                for code in published_codes()
                if (not dividend_only or STRATEGIES[code] is Family.DIVIDEND)
                and (not ddr_only or STRATEGIES[code].is_ddr)
            ]
        ),
        ResonanceRun.account_id.is_not(None),
        ResonanceRun.active_key.is_not(None),
    )
    with SessionLocal() as db:
        return list(db.scalars(query))


@celery_app.task(name="wealth_os.resonance.dispatch", bind=True)  # type: ignore[untyped-decorator]
def dispatch_resonance(
    task: Any,
    dividend_only: bool = False,
    ddr_only: bool = False,
    slot: dict[str, str] | None = None,
) -> None:
    # 继承原计划时点和绝对截止时间，避免排队后延长有效期。
    with execution(slot, stage="实盘任务分发") as result:
        for identity in _live_ids(dividend_only, ddr_only):
            update_resonance.apply_async(
                kwargs={
                    "identity": identity,
                    "dividend_only": dividend_only,
                    "ddr_only": ddr_only,
                    **({"slot": slot} if slot else {}),
                },
                expires=task.request.expires,
            )
        result.update(status="queued", result="分发已结束，尚未收到本账户执行回执")


@celery_app.task(name="wealth_os.resonance.close")  # type: ignore[untyped-decorator]
def update_resonance(
    dividend_only: bool = False,
    ddr_only: bool = False,
    *,
    identity: str | None = None,
    recovery_version: int | None = None,
    slot: dict[str, str] | None = None,
) -> None:
    from app.services.strategy_runtime.tracking import advance

    if recovery_version is not None and not identity:
        return
    for run_id in [identity] if identity is not None else _live_ids(dividend_only, ddr_only):
        with execution(slot, run_id) as result:
            if recovery_version is not None:
                if not recovery_window(now_china()):
                    result.update(status="skipped", result="任务到达时已过补查窗口")
                    continue
                outcome = advance(run_id, recovery_version=recovery_version)
            else:
                outcome = advance(run_id, scheduled_auction=dividend_only or ddr_only)
            if slot and outcome:
                result.update(status=outcome[0], result=outcome[1])


@celery_app.task(name="wealth_os.resonance.history")  # type: ignore[untyped-decorator]
def update_history(kind: Literal["dividend"] = "dividend") -> int:
    from app.db.session import SessionLocal

    if kind != "dividend":
        return 0
    with SessionLocal() as db:
        from app.services.strategy_runtime.daily import publish

        count = publish(db, kind)
    if count and recovery_window(now_china()):
        recover_resonance.apply_async(expires=120)
    return count


@celery_app.task(  # type: ignore[untyped-decorator]
    name="wealth_os.market_monitor.factor_daily",
    soft_time_limit=420,
    time_limit=480,
)
def factor_daily(
    subject: str,
    scope: str,
    identity: str,
    field: str,
    *,
    expand: bool = False,
) -> None:
    if refresh_daily_factor(subject, scope, identity, field, expand=expand):
        factor_daily.apply_async(
            args=(subject, scope, identity, field),
            kwargs={"expand": True},
            priority=9,
            expires=DAILY_TASK_EXPIRY,
            queue=settings.celery_research_queue,
            soft_time_limit=settings.celery_task_soft_time_limit_seconds,
            time_limit=settings.celery_task_time_limit_seconds,
        )


@celery_app.task(name="wealth_os.market_monitor.factor_catalog")  # type: ignore[untyped-decorator]
def factor_catalog() -> None:
    def dispatch(subject: str, scope: str, identity: str, field: str) -> None:
        factor_daily.apply_async(
            args=(subject, scope, identity, field),
            priority=7,
            expires=DAILY_TASK_EXPIRY,
            queue=settings.celery_research_queue,
        )

    schedule_daily_factors(dispatch)
