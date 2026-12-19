"""实盘信号的北京时间调度。接口与 Celery 共用同一组工作日时点。"""

from datetime import datetime, timedelta
from itertools import product
from typing import Any

from app.core.time import ensure_china_timezone

# 每日指标最晚预计 17 点入库。周目标就绪后立即刷新，独立检查覆盖发布异常。
WEEKLY_HOURS = (17, 19, 20)
CHECK_HOURS = (18, 21)
CLOSE_HOURS = sorted((*WEEKLY_HOURS, *CHECK_HOURS))
CLOSE_MINUTES = (10,)
RECOVERY_MINUTES = tuple(range(3, 60, 5))
# 分小时列出，避免 crontab 将小时和分钟交叉组合成多余的触发点。
# ETF 价格边界约 08:40，股票约 09:00，风险警示名单约 09:20。
AUCTION_SLOTS = {8: (40, 50), 9: (0, 2, 5, 10, 12, 14, 15, 16, 18, 20, 22, 23)}
AUCTION_START = min((h, m) for h, minutes in AUCTION_SLOTS.items() for m in minutes)


def auction_verified(state: dict[str, Any], today: str) -> bool:
    last = (state.get("days") or [{}])[-1]
    return bool(
        state.get("due") == today
        and last.get("auction_day") == today
        and last.get("auction_recorded")
        and not last.get("bond_pending")
        and not last.get("warning_pending")
        and not any(
            state.get(key) for key in ("error", "rebuild", "review_changes", "awaiting_close")
        )
    )


def signal_schedule(
    now: datetime,
    auction: bool,
    *,
    verified: bool = False,
    warning_review: bool = False,
    recover: bool = False,
    due: str | None = None,
) -> list[tuple[datetime, str]]:
    """预告最近三个有安排的日期。工作日调度不等同于交易日。"""
    now = ensure_china_timezone(now)
    events: list[tuple[datetime, str]] = []
    if recover and recovery_window(now):
        # 仅预告最近一次补漏。恢复后不再继续重试。
        for step in range(1, 6):
            candidate = now.replace(second=0, microsecond=0) + timedelta(minutes=step)
            if candidate.minute in RECOVERY_MINUTES and recovery_window(candidate):
                events.append((candidate, "recovery"))
                break

    for offset in range(8):
        day = (now + timedelta(days=offset)).replace(second=0, microsecond=0)
        if day.weekday() >= 5:
            continue
        if auction and (offset or not verified or warning_review):
            for hour, minutes in AUCTION_SLOTS.items():
                for minute in minutes:
                    at = day.replace(hour=hour, minute=minute)
                    if at <= now or (not offset and verified and (hour, minute) < (9, 20)):
                        continue
                    events.append((at, "warning" if (hour, minute) >= (9, 20) else "auction"))
        cutoff = day.replace(hour=9, minute=25)
        if due == str(day.date()) and cutoff > now:
            events.append((cutoff, "cutoff"))
        for hour, minute in product(CLOSE_HOURS, CLOSE_MINUTES):
            at = day.replace(hour=hour, minute=minute)
            if at > now:
                events.append((at, "weekly" if hour in WEEKLY_HOURS else "close"))
        if len({at.date() for at, _ in events}) >= 3:
            break
    return sorted(events)


def next_signal_check(
    now: datetime, auction: bool, *, warning_review: bool = False, recover: bool = False
) -> tuple[datetime, str]:
    events = signal_schedule(
        now,
        auction or warning_review,
        verified=not auction,
        warning_review=warning_review,
        recover=recover,
    )
    at, kind = events[0]
    return at, "auction" if kind in ("auction", "warning") else "close"


def recovery_window(now: datetime) -> bool:
    """补漏不跨入竞价和日间交易，给盘前独立任务留出准备时间。"""
    local = ensure_china_timezone(now)
    return (local.hour, local.minute) >= (17, 10) or (local.hour, local.minute) < (8, 20)


def scheduled_slot(kind: str) -> dict[str, str]:
    """由 Beat 发布时求值，排队、周度发布和单户分发均沿用原计划时间。"""
    from app.core.time import now_china

    sent = now_china()
    if kind == "auction":
        slots = [(h, m) for h, minutes in AUCTION_SLOTS.items() for m in minutes]
    elif kind == "recovery":
        at = sent.replace(second=0, microsecond=0)
        while at.minute not in RECOVERY_MINUTES:
            at -= timedelta(minutes=1)
        return dict(kind=kind, at=at.isoformat(), sent=sent.isoformat())
    else:
        slots = list(product(WEEKLY_HOURS if kind == "weekly" else CHECK_HOURS, CLOSE_MINUTES))
    prior = [(h, m) for h, m in slots if (h, m) <= (sent.hour, sent.minute)]
    if not prior:
        return {}
    hour, minute = max(prior)
    if kind == "auction" and (hour, minute) >= (9, 20):
        kind = "warning"
    return dict(
        kind=kind,
        at=sent.replace(hour=hour, minute=minute, second=0, microsecond=0).isoformat(),
        sent=sent.isoformat(),
    )
