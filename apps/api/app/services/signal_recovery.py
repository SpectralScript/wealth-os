"""按受管交易日历、周目标和已确认账本查漏，不在查询页面时触发计算。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.strategy_core import published_codes
from app.domain.strategy_kernel import FeedError
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.series.dividend.roll import ANCHOR
from app.infrastructure.wealth_quant.series.market import CloseFeed
from app.models.resonance import ResonanceReplayDay, ResonanceRun
from app.services.strategy_runtime.dividend import publication as weeks
from app.services.strategy_runtime.tracking import latest_posting


def pending_runs(db: Session) -> list[tuple[str, int]] | None:
    """None 表示尚需发布周目标，空列表表示无需更新。"""
    runs = [
        r
        for r in db.scalars(
            select(ResonanceRun).where(
                ResonanceRun.mode == "live",
                ResonanceRun.active_key.is_not(None),
                ResonanceRun.account_id.is_not(None),
                ResonanceRun.strategy.in_(published_codes()),
            )
        )
        if not r.state.get("paused")
    ]
    if not runs:
        return []
    cut = market_data_cutoff()
    feed = CloseFeed(cut, cut)
    closed = max((d for d in feed.days if d <= cut), default=None)
    week = weeks.last_week(feed, cut)
    if not closed or not week or week < ANCHOR:
        raise FeedError("交易日历未覆盖最近收盘日和完整交易周")
    version = None
    if week > ANCHOR:
        version = db.scalar(
            select(ResonanceReplayDay.digest).filter_by(source=weeks.key(feed.source), day=week)
        )
        if not version:
            return None
    pending = []
    for run in runs:
        state = run.state
        if not run.account_id or state.get("review_changes"):
            continue
        last = (state.get("days") or [{}])[-1]
        posting = latest_posting(db, run.account_id)
        if (
            state.get("error")
            or state.get("rebuild")
            or state.get("awaiting_close")
            or last.get("day") != str(closed)
            or state.get("target_day") != str(week)
            or (version and state.get("target_version") != version)
            or state.get("div_source") != feed.source.key
            or state.get("basis", {}).get("posting") != (posting.id if posting else None)
        ):
            pending.append((run.id, run.version))
    return pending
