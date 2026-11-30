"""以受管收盘数据观察修复阶段，正式模拟继续使用冻结资料。"""

from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict, replace
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter
from redis.exceptions import RedisError

from app.core.time import now_china
from app.domain.market_recovery import (
    RecoveryAssessmentRead,
    RecoveryMeasurementRead,
    RecoveryTimelinePhase,
)
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.market_environment import read_market_environment
from app.infrastructure.wealth_quant.market_monitor import (
    _market_series,
    read_cached_equity_sessions,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.market_risk import read_market_risk_for_source
from app.infrastructure.wealth_quant.market_structure import theme_membership_snapshot
from app.infrastructure.wealth_quant.sector_memberships import shenwan_catalog, shenwan_history
from app.schemas.recovery_monitor import RecoveryMonitorRead
from app.schemas.strategy_history import (
    RecoveryHistoryPhase,
    StrategyHistoryPoint,
    StrategyHistoryRead,
)

if TYPE_CHECKING:
    from wealth_quant.providers.tushare.market_monitor import EquityMarketSession
    from wealth_quant.strategy.market_recovery.contracts import RecoveryCounts

MARKET = "000985.CSI"
BROAD_NAMES = {
    MARKET: "全 A 市场 · 中证全指",
    "000300.SH": "沪深 300",
    "000905.SH": "中证 500",
    "000852.SH": "中证 1000",
}
# 为历史页保留 120 日回归、10 日残差形成和 756 日分位的预热期。
_HISTORY = 1_000
MONITOR_VISIBLE_SESSIONS = 75
# 统计窗前已开始的事件仍需保留其阶段记录与归并前的收益窗口。
MARKET_EVENT_OBSERVATIONS = MONITOR_VISIBLE_SESSIONS + 60 + 40
# 页首需要均线、创新低率及此前的修复事件上下文。
_EQUITY_WINDOW = MONITOR_VISIBLE_SESSIONS + 50
_SCHEMA = TypeAdapter(RecoveryMonitorRead)


def _counts(
    source: ManagedTushareSource,
    days: tuple[date, ...],
    sessions: dict[date, "EquityMarketSession"],
) -> "dict[date, RecoveryCounts]":
    from wealth_quant.features.market_breadth import market_breadth_series
    from wealth_quant.strategy.market_recovery.contracts import RecoveryCounts

    if not sessions:
        return {}
    listings = read_market_listings(source)
    counts = {}
    for row in market_breadth_series(days, sessions):
        members = sum(
            item.listed_on <= row.trade_date
            and (item.delisted_on is None or row.trade_date < item.delisted_on)
            for item in listings
        )
        trading = row.up + row.down + row.flat
        if not 0 < trading <= members:
            continue
        breadth, lows = row.above_ma.get(20), row.extremes.get(20)
        counts[row.trade_date] = RecoveryCounts(
            members,
            breadth.eligible if breadth else 0,
            breadth.count if breadth else 0,
            lows.eligible if lows else 0,
            lows.low_count if lows else 0,
            trading,
            row.up,
        )
    return counts


def _memberships(
    source: ManagedTushareSource,
    days: tuple[date, ...],
    symbol: str,
) -> tuple[dict[date, tuple[str, ...]], date | None]:
    if symbol.endswith(".SI"):
        from wealth_quant.features.market_activity import industry_assignments

        history = shenwan_history(source, days[-1], {symbol: symbol}, from_date=days[0])
        return {
            day: tuple(
                member
                for member, code in industry_assignments(day, history).items()
                if code == symbol
            )
            for day in days
        }, None

    month_ends = {(day.year, day.month): day for day in days}
    cutoffs = tuple(dict.fromkeys((days[0], *month_ends.values())))

    def load(day: date) -> tuple[date, dict[str, float]] | None:
        return theme_membership_snapshot(source, symbol, day) or (
            theme_membership_snapshot(source, "399300.SZ", day) if symbol == "000300.SH" else None
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        snapshots = {
            observation[0]: tuple(observation[1])
            for limit, observation in zip(cutoffs, pool.map(load, cutoffs), strict=True)
            if observation and observation[0] <= limit
        }
    dates = sorted(snapshots)
    # 用每个收盘日之前的最近权重截面。没有可用的早期截面时保留缺口。
    by_day = {
        day: snapshots[effective]
        for day in days
        if (index := bisect_right(dates, day))
        and (day - (effective := dates[index - 1])).days <= 110
    }
    return by_day, dates[-1] if days[-1] in by_day else None


def _build(
    source: ManagedTushareSource, symbol: str, end: date, empty: RecoveryMonitorRead
) -> RecoveryMonitorRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.strategy.market_recovery import assess_recovery
    from wealth_quant.strategy.market_recovery.contracts import (
        CHINA,
        RecoveryBar,
        RecoveryMarketObservation,
        RecoveryPolicy,
        RecoverySnapshot,
    )
    from wealth_quant.strategy.market_recovery.measurements import (
        equity_constituent_counts,
        equity_declining_amount_share,
    )

    days = read_market_calendar(source, end - timedelta(days=365 * 5), end)[-_HISTORY:]
    if not days:
        return empty
    target = days[-1]
    result = empty.model_copy(update={"target_date": target})
    scope: Literal["D1", "D2"] = "D2" if symbol.endswith(".SI") else "D1"
    if scope == "D2":
        name = shenwan_catalog(source, target).get(symbol)
        if name is None:
            return result
        result = result.model_copy(update={"name": name})
    index_series = _market_series(symbol, "index", days[0], target, source)
    own = {row.trade_date: row for row in index_series.rows}
    if not own:
        return result
    common = (
        own
        if symbol == MARKET
        else {
            row.trade_date: row
            for row in _market_series(MARKET, "index", days[0], target, source).rows
        }
    )
    recent = days[-_EQUITY_WINDOW:]
    sessions: dict[date, EquityMarketSession] = {}
    memberships: dict[date, tuple[str, ...]] = {}
    market_counts: dict[date, RecoveryCounts] = {}
    with suppress(RedisError, TushareProviderError, ValueError):
        sessions = read_cached_equity_sessions(source, recent)
        market_counts = _counts(source, recent, sessions)
    if symbol == MARKET:
        local_counts = market_counts
    else:
        local_counts = {}
        with suppress(RedisError, TushareProviderError, ValueError):
            memberships, membership_as_of = _memberships(source, recent, symbol)
            local_counts = equity_constituent_counts(recent, sessions, memberships)
            if membership_as_of is not None:
                result = result.model_copy(
                    update={"coverage": "index_snapshots", "membership_as_of": membership_as_of}
                )
    risk, _ = read_market_risk_for_source(source, end)
    risk_by_day = {row.trade_date: row for row in risk.rows}
    current, _ = read_market_environment()
    current_regime = current.regime_v5 if current.trade_date == target else None
    as_of = min(now_china(), datetime.combine(target, time(18), CHINA))
    policy = RecoveryPolicy(profile="d_state")
    bars = []
    for day in days:
        price, market, sample = own.get(day), common.get(day), market_counts.get(day)
        risk_point = risk_by_day.get(day)
        veto = (
            risk_point.status == "veto"
            if risk_point and risk_point.status != "insufficient"
            else None
        )
        if day == target and current_regime and current_regime.market == "M6":
            veto = True
        bars.append(
            RecoveryBar(
                day=day,
                known_at=min(as_of, datetime.combine(day, time(18), CHINA)),
                close=price.close if price else None,
                high=price.high if price else None,
                low=price.low if price else None,
                open=price.open if price else None,
                amount=price.amount if price else None,
                declining_amount_share=equity_declining_amount_share(
                    sessions[day], None if symbol == MARKET else memberships.get(day, ())
                )
                if day in sessions
                else None,
                systemic_veto=veto,
                limit_down_ratio=risk_point.stocks.limit_down_ratio if risk_point else None,
                counts=local_counts.get(day),
                market=RecoveryMarketObservation(
                    market.close if market else None,
                    sample.above_ma20 / sample.breadth_eligible
                    if sample and sample.breadth_eligible
                    else None,
                    sample.breadth_eligible / sample.members if sample else None,
                ),
            )
        )
    next_days = read_market_calendar(
        source, target + timedelta(days=1), target + timedelta(days=15)
    )
    native = assess_recovery(
        RecoverySnapshot(
            scope, symbol, result.name, target, as_of, (*days, *next_days[:1]), tuple(bars), ()
        ),
        policy,
    )
    observations = native.observations[
        -(MARKET_EVENT_OBSERVATIONS if scope == "D1" else MONITOR_VISIBLE_SESSIONS) :
    ]
    episodes = tuple(
        episode
        for episode in native.episodes
        if episode.timeline[0].day >= observations[0].day
        or episode.timeline[-1].day >= observations[0].day
    )
    data = asdict(replace(native, observations=observations, episodes=episodes))
    latest = native.latest
    return result.model_copy(
        update={
            "status": "ok"
            if latest.close is not None
            and latest.new_low20 is not None
            and latest.breadth20 is not None
            and latest.systemic_veto is not None
            and latest.gates["drawdown"] is not None
            else "partial",
            "price_sessions": len(own),
            "result": RecoveryAssessmentRead.model_validate(data),
        }
    )


def read_recovery_monitor_for_source(
    source: ManagedTushareSource | None, symbol: str, end: date
) -> RecoveryMonitorRead:
    from wealth_quant.providers.tushare import TushareProviderError

    empty = RecoveryMonitorRead(
        status="unavailable" if source else "unconfigured",
        symbol=symbol,
        name=BROAD_NAMES.get(symbol, symbol),
        coverage=(
            "all_a"
            if symbol == MARKET
            else "industry_members"
            if symbol.endswith(".SI")
            else "index_members_pending"
        ),
    )
    if source is None:
        return empty
    try:
        return cached_projection(
            "recovery-monitor:v9",
            (source.key, symbol, end),
            _SCHEMA,
            lambda: _build(source, symbol, end, empty),
            ttl=180,
        )
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        return empty


def read_recovery_monitor(symbol: str, *, as_of: date | None = None) -> RecoveryMonitorRead:
    cutoff = market_data_cutoff()
    end = min(as_of, cutoff) if as_of is not None else cutoff
    monitor = read_recovery_monitor_for_source(enabled_tushare_source(), symbol, end)
    if monitor.result is None:
        return monitor
    observations = monitor.result.observations[-MONITOR_VISIBLE_SESSIONS:]
    episodes = tuple(
        episode
        for episode in monitor.result.episodes
        if episode.timeline
        and episode.timeline[-1].day >= observations[0].day
        or episode.state in {"observing", "confirmed", "continued"}
    )
    return monitor.model_copy(
        update={
            "result": monitor.result.model_copy(
                update={"observations": observations, "episodes": episodes}
            ),
        }
    )


def _history_point(
    row: RecoveryMeasurementRead, phase: RecoveryHistoryPhase
) -> StrategyHistoryPoint:
    diagnostics = row.diagnostics
    values = {
        "close": row.close,
        "low": row.low,
        "breadth": row.breadth20,
        "breadth5": row.breadth_change5,
        "newLow": row.new_low20,
        "breakout": row.previous_high5,
        "limitDown": row.limit_down_ratio,
    }
    if diagnostics:
        values.update(
            drawdown=diagnostics.signed_drawdown60,
            drawdownRank=diagnostics.lower_percentile,
            return10=diagnostics.return10,
            return10Rank=diagnostics.return10_percentile,
            returnZ=diagnostics.z10,
            lowMean=diagnostics.new_low_mean3,
            lowPeak=diagnostics.prior_new_low_mean3_max,
            stable=diagnostics.sessions_without_new_low,
            atr=diagnostics.atr14,
            space=diagnostics.space_ratio,
            marketBreadth=diagnostics.market_breadth_change5,
            residual10=diagnostics.residual10,
            residualRank=diagnostics.residual_percentile,
            frozenResidual=diagnostics.frozen_residual3,
        )
        if exhaustion := diagnostics.exhaustion:
            values.update(
                lowDecline=exhaustion.decline_ratio,
                lowCeiling=exhaustion.mean_ceiling,
                eventLow=exhaustion.event_low,
                downDayAmount=exhaustion.down_day_amount,
                decliningAmountShare=exhaustion.declining_amount_share,
                amplitude=exhaustion.amplitude,
            )
        if confirmation := diagnostics.confirmation:
            geometry = confirmation.geometry
            values.update(
                breadthBefore=confirmation.breadth_before,
                breadthRequired=confirmation.breadth_required,
                breakoutGap=confirmation.breakout_gap,
                recoveryPeak=confirmation.event_peak,
                recoveryLow=confirmation.event_low,
                recoveryStop=geometry.stop if geometry else None,
                recoveryTarget=geometry.target if geometry else None,
                recoveryMaximumEntry=geometry.maximum_entry if geometry else None,
            )
    return StrategyHistoryPoint(date=row.day, values=values, recovery_phase=phase)


def _history_points(
    result: RecoveryAssessmentRead, rows: list[RecoveryMeasurementRead]
) -> list[StrategyHistoryPoint]:
    # 阶段沿用引擎时间线，失效和周期结束只归到触发当日。
    transitions = {
        point.day: point.phase for episode in result.episodes for point in episode.timeline
    }
    changes = iter(sorted(transitions.items()))
    change = next(changes, None)
    active: RecoveryTimelinePhase | None = None
    points = []
    for row in rows:
        while change is not None and change[0] <= row.day:
            active = None if change[1] in {"FAIL", "END"} else change[1]
            change = next(changes, None)
        phase = (
            transitions.get(row.day)
            or active
            or ("unknown" if row.close is None or row.gates.get("drawdown") is None else "none")
        )
        points.append(_history_point(row, phase))
    return points


def read_recovery_history(
    source: ManagedTushareSource, symbol: str, start: date, end: date
) -> StrategyHistoryRead:
    # 每一页使用该页最后一日的历史资料，保留分位数所需的预热期。
    monitor = read_recovery_monitor_for_source(source, symbol, end)
    if monitor.result is None:
        return StrategyHistoryRead(scope="recovery", status=monitor.status, start=start, end=end)
    rows = [row for row in monitor.result.observations if start <= row.day <= end]
    has_earlier = monitor.price_sessions > sum(row.close is not None for row in rows)
    return StrategyHistoryRead(
        scope="recovery",
        status=monitor.status if rows else "empty",
        start=start,
        end=end,
        next_before=start if has_earlier else None,
        points=_history_points(monitor.result, rows),
    )
