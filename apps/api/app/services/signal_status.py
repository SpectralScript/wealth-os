"""信号展示状态不参与交易判断，只有明确需要用户操作的阻断才进入待核对。"""

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from functools import lru_cache
from typing import cast
from uuid import uuid4

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.core.config import get_settings
from app.core.time import now_china
from app.domain.strategy_kernel import Row
from app.services.strategy_runtime.production import PENDING_REPORT_ERROR


@lru_cache(maxsize=1)
def _progress() -> Redis:
    return Redis.from_url(
        get_settings().redis_url,
        socket_timeout=0.15,
        socket_connect_timeout=0.15,
        retry=Retry(NoBackoff(), 0),
    )


def _key(identity: str, version: int) -> str:
    return f"wealth-os:signal-progress:{identity}:{version}"


@contextmanager
def calculating(identity: str, version: int) -> Iterator[None]:
    # 各任务只移除自己的标记。进程意外退出时自动过期，缓存故障不影响信号计算。
    key, token = _key(identity, version), uuid4().hex
    with suppress(RedisError, ValueError):
        with _progress().pipeline() as pipe:
            pipe.zadd(key, {token: now_china().timestamp()})
            pipe.expire(key, 180)
            pipe.execute()
    try:
        yield
    finally:
        with suppress(RedisError, ValueError):
            _progress().zrem(key, token)


def started_at(identity: str, version: int) -> str | None:
    now = now_china()
    with suppress(RedisError, ValueError):
        rows = cast(
            list[tuple[bytes, float]],
            _progress().zrevrange(_key(identity, version), 0, 0, withscores=True),
        )
        if rows and 0 <= now.timestamp() - rows[0][1] < 180:
            return datetime.fromtimestamp(rows[0][1], now.tzinfo).isoformat()
    return None


def signal_status(view: Row, started: str | None) -> Row | None:
    if not view.get("active") or view.get("paused"):
        return None
    actual = view.get("actual") or {}
    error = view.get("error") or ""
    last = (view.get("days") or [{}])[-1]
    if actual.get("pending_report") or actual.get("pending_id"):
        return dict(
            kind="review", reason="有券商回填尚未确认，请确认或撤销该笔记录。", action="ledger"
        )
    if view.get("review_changes"):
        return dict(
            kind="review",
            reason="临时调整已挂起。请核对流水后，在「管理策略」中重新计算。",
            action="ledger",
        )
    if last.get("warning_conflict") and not view.get("expired"):
        return dict(
            kind="review", reason="风险警示名单与早盘核验冲突，请立即在券商 App 核对已报委托。"
        )
    if error.startswith(("调整后的委托超出", "调整后的融资买入超出")):
        return dict(kind="review", reason=error)
    if error == "请核对券商融资负债和可用额度后重算" and not (actual.get("broker") or {}).get(
        "current"
    ):
        return dict(kind="review", reason="请在「资金与持仓对账」中确认融资负债和剩余可融额度。")
    if started:
        reason = "正在根据最新行情和已确认账本更新信号。"
        if view.get("rebuild") or "账本" in error:
            reason = "正在按最新账本重算持仓和后续信号。"
        elif "周目标" in error or "周度" in error:
            reason = "正在重新核验本周配置并计算下一交易日的信号。"
        return dict(
            kind="calculating",
            reason=reason,
            started_at=started,
            partial=bool(view.get("signals") and not error and not view.get("expired")),
        )
    if error:
        # 兼容旧运行中保存的中文错误。未知错误不推断为用户的账户问题。
        if (error == PENDING_REPORT_ERROR and actual) or (
            error == "请核对券商融资负债和可用额度后重算"
            and (actual.get("broker") or {}).get("current")
        ):
            return dict(kind="waiting", reason="账户信息已确认，等待系统按最新账本更新信号。")
        if error == PENDING_REPORT_ERROR or any(
            text in error
            for text in (
                "竞价回报尚未确认",
                "等待竞价回报",
                "请核对券商",
                "请核对沪深持仓",
                "券商账单格式异常",
                "持仓缺少成本批次",
                "找不到本人的人民币券商账户",
                "请核对流水",
                "请核对融资流水",
                "请核对资金流水",
                "请核对出入金",
                "持仓无法复核",
                "请核对最新交易日资金",
                "已确认流水缺少账本日期",
            )
        ):
            return dict(kind="review", reason=error, action="ledger")
        if any(
            text in error
            for text in (
                "行情来源未启用",
                "行情来源未授权",
                "受管行情已停用",
            )
        ):
            return dict(kind="review", reason=error, action="source")
        if "周目标" in error or "周度" in error:
            if "已更新" in error:
                reason = "周度配置已发布，等待系统更新信号。"
            elif "五基准因子" in error or "五基准周度输入" in error:
                reason = "本周五组基准的选股数据尚未齐全，到齐后自动重算。"
            elif "五基准目标" in error or error == "等待最新周度目标，请核对日期和行情来源":
                reason = "本周的配置计划尚未发布，数据到齐后自动重算。"
            else:
                reason = error.replace("最新周度目标", "周度配置计划")
        elif error.startswith("行情、财报或交易日历暂不可用"):
            reason = "暂时无法读取行情、财报或交易日历，系统将自动重试。"
        elif "竞价核验" in error:
            reason = "等待当日盘前核验结果，暂勿按草案委托。"
        elif "账本晚于" in error or "今日成交已入账" in error:
            reason = "账本已更新，等待当日收盘行情。"
        elif "账本已变动，等待" in error or "等待按当前账本" in error or "恢复中" in error:
            reason = "等待系统按最新账户数据更新信号。"
        else:
            reason = error.split("，请重新同步")[0].split("，请同步盘后数据")[0]
        return dict(kind="waiting", reason=reason)
    if view.get("awaiting_close"):
        return dict(
            kind="waiting", reason=f"{view['awaiting_close']['day']} 账本已更新，等待收盘行情。"
        )
    if not view.get("expired") and (last.get("warning_pending") or last.get("bond_pending")):
        reasons = []
        if last.get("warning_pending"):
            reasons.append("等待当日风险警示名单")
        if last.get("bond_pending"):
            reasons.append("等待国债 ETF 行情核验")
        return dict(
            kind="waiting",
            reason="；".join(reasons) + "。",
            partial=bool(view.get("signals")),
        )
    if not view.get("due") and not view.get("signals"):
        return dict(kind="waiting", reason="等待最新收盘行情，数据到齐后生成开盘计划。")
    return None
