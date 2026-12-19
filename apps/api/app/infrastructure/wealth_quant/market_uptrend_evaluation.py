"""用已核验的盘后数据刷新稳涨评估，行情请求只读取已发布结果。"""

import logging
from dataclasses import asdict
from datetime import date, timedelta

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.features.market_anomaly_rules import (
    EARLY_UPTREND_RULE_VERSION,
    RANGE_BREAKOUT_RULE_VERSION,
    REBOUND_RULE_VERSION,
    RULE_VERSION,
    STEADY_UPTREND_RULE_VERSION,
)
from wealth_quant.features.market_box_evaluation import (
    BoxBreakoutSignal,
    box_breakout_signal,
    evaluate_box_breakouts,
    replay_box_breakouts,
)
from wealth_quant.features.market_rebound_evaluation import (
    REBOUND_RECENT_EVALUATION_SESSIONS,
    ReboundSignal,
    evaluate_downtrend_rebounds,
    rebound_signal,
    replay_downtrend_rebounds,
    summarize_recent_rebounds,
)
from wealth_quant.features.market_uptrend import UPTREND_CLOSES
from wealth_quant.features.market_uptrend_evaluation import (
    UptrendSignal,
    evaluate_early_uptrend_timing,
    evaluate_uptrend,
    replay_uptrend_signals,
    uptrend_daily_rate,
    uptrend_speed_band,
)
from wealth_quant.providers.tushare import TushareProviderError

from app.core.time import now_china
from app.domain.financial_objects import is_sh_sz_a_stock
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_anomalies import (
    _READ_RULE_VERSIONS,
    _STATE,
    _Scan,
    _state_key,
)
from app.infrastructure.wealth_quant.market_cache import (
    _read_cache,
    _write_cache,
    read_cache_batch,
    refresh_lock,
)
from app.infrastructure.wealth_quant.market_monitor import (
    read_cached_equity_sessions,
    read_market_calendar,
)
from app.schemas.market_anomalies import (
    MarketBoxBreakoutEvaluationRead,
    MarketEarlyUptrendEvaluationRead,
    MarketReboundEvaluationRead,
    MarketUptrendEvaluationRead,
)

_LOG = logging.getLogger(__name__)
_REPORT = TypeAdapter(MarketUptrendEvaluationRead)
_HISTORY_SESSIONS = 257
_READ_BATCH = 32
_RETENTION_SECONDS = 14 * 86_400


def _report_key(source: ManagedTushareSource, edition: int = 8) -> str:
    return (
        f"wealth-os:market:steady-uptrend-evaluation:v{edition}:"
        f"{EARLY_UPTREND_RULE_VERSION}:{source.key}"
    )


def _archived_scans(
    source: ManagedTushareSource, days: tuple[date, ...], version: int
) -> dict[date, _Scan]:
    keys = [_state_key(source, stamp, version) for stamp in days]
    rows = {}
    for index in range(0, len(keys), _READ_BATCH):
        rows.update(read_cache_batch(keys[index : index + _READ_BATCH], _STATE))
    valid = {}
    for index, (day, key) in enumerate(zip(days, keys, strict=True)):
        archive = rows.get(key)
        if (
            archive is None
            or archive.trade_date != day
            or not archive.stock_done
            or archive.stock_missing_session
        ):
            continue
        published = archive.stock_scanned_at or archive.updated_at
        if index + 1 < len(days) and (
            published.date() > days[index + 1]
            or (published.date() == days[index + 1] and published.hour >= 15)
        ):
            continue
        valid[day] = archive
    return valid


def _archived_signals(
    days: tuple[date, ...], archives: dict[date, _Scan], *, early: bool = False
) -> list[UptrendSignal]:
    code = "early_steady_uptrend" if early else "sustained_uptrend"
    signals = []
    for index, day in enumerate(days):
        if (archive := archives.get(day)) is None:
            continue
        for row in archive.items:
            if (
                row.scope == "stock"
                and row.code == code
                and row.uptrend_stage is not None
                and row.move is not None
                and row.move > 0
                and row.window > 0
                and is_sh_sz_a_stock(row.symbol)
            ):
                speed = uptrend_speed_band(uptrend_daily_rate(row.move, row.window))
                signals.append(UptrendSignal(index, row.symbol, row.uptrend_stage, speed))
    return signals


def _archived_breakouts(
    days: tuple[date, ...], archives: dict[date, _Scan]
) -> list[BoxBreakoutSignal]:
    signals = []
    for index, day in enumerate(days):
        if (archive := archives.get(day)) is None:
            continue
        for row in archive.items:
            box = row.box_breakout
            if (
                row.scope == "stock"
                and row.code == "range_turn_up"
                and box is not None
                and box.ma_confirmation is not None
                and box.current_clearance > 0
                and is_sh_sz_a_stock(row.symbol)
            ):
                signal = box_breakout_signal(index, row.symbol, box)
                if 0 <= signal.breakout_session <= index and (
                    days[signal.breakout_session] == row.breakout_date
                ):
                    signals.append(signal)
    return signals


def _archived_rebounds(
    days: tuple[date, ...], archives: dict[date, _Scan]
) -> list[ReboundSignal]:
    signals = []
    for index, day in enumerate(days):
        if (archive := archives.get(day)) is None:
            continue
        for row in archive.items:
            rebound = row.rebound
            if (
                row.scope == "stock"
                and row.code == "downtrend_rebound"
                and rebound is not None
                and rebound.recovery > 0
                and is_sh_sz_a_stock(row.symbol)
            ):
                signal = rebound_signal(index, row.symbol, rebound)
                low_index = index - rebound.low_sessions_ago
                if (
                    0 <= low_index < signal.origin_session <= index
                    and days[signal.origin_session] == row.rebound_date
                    and days[low_index] == row.rebound_low_date
                ):
                    signals.append(signal)
    return signals


def read_market_uptrend_evaluation() -> MarketUptrendEvaluationRead:
    source = enabled_tushare_source()
    if source is None:
        return MarketUptrendEvaluationRead(
            status="unconfigured", rule_version=EARLY_UPTREND_RULE_VERSION
        )
    return (
        _read_cache(_report_key(source), _REPORT)
        or _read_cache(_report_key(source, 7), _REPORT)
        or _read_cache(_report_key(source, 6), _REPORT)
        or _read_cache(_report_key(source, 4), _REPORT)
        or _read_cache(_report_key(source, 3), _REPORT)
        or MarketUptrendEvaluationRead(status="waiting", rule_version=EARLY_UPTREND_RULE_VERSION)
    )


def refresh_market_uptrend_evaluation() -> None:
    now = now_china()
    source = enabled_tushare_source()
    if source is None or now.hour < 17:
        return
    try:
        _refresh(source)
    except (RedisError, TushareProviderError, ValueError):
        _LOG.warning("稳涨评估数据未就绪，将在下次盘后刷新时重试。", exc_info=True)


def _refresh(source: ManagedTushareSource) -> None:
    now = now_china()
    key = _report_key(source)
    with refresh_lock(key, timeout=210, wait=0, allow_uncached=False) as acquired:
        if not acquired:
            return
        previous = _read_cache(key, _REPORT)
        if previous is not None and previous.as_of != now.date():
            previous = None
        if previous is not None and previous.available_sessions == previous.history_sessions:
            return
        days = read_market_calendar(source, now.date() - timedelta(days=410), now.date())
        days = days[-_HISTORY_SESSIONS:]
        if len(days) < UPTREND_CLOSES or days[-1] != now.date():
            return
        today = _read_cache(_state_key(source, days[-1], RULE_VERSION), _STATE)
        if today is None or not today.stock_done or today.stock_missing_session:
            return
        sessions = {}
        for index in range(0, len(days), _READ_BATCH):
            sessions.update(read_cached_equity_sessions(source, days[index : index + _READ_BATCH]))
        if days[-1] not in sessions:
            return
        market = [
            {
                symbol: value
                for symbol, value in sessions[day].returns.items()
                if is_sh_sz_a_stock(symbol)
            }
            if day in sessions
            else {}
            for day in days
        ]
        if not market[-1]:
            return
        available_sessions = sum(bool(session) for session in market)
        if previous is not None and available_sessions <= previous.available_sessions:
            return

        early_archives: dict[date, _Scan] = {}
        box_archives: dict[date, _Scan] = {}
        rebound_archives: dict[date, _Scan] = {}
        for version in reversed(_READ_RULE_VERSIONS):
            if version >= EARLY_UPTREND_RULE_VERSION:
                scans = _archived_scans(source, days, version)
                early_archives.update(scans)
                if version >= RANGE_BREAKOUT_RULE_VERSION:
                    box_archives.update(scans)
                if version >= REBOUND_RULE_VERSION:
                    rebound_archives.update(scans)
        early_archives[days[-1]] = today
        box_archives[days[-1]] = today
        rebound_archives[days[-1]] = today
        steady_archives = (
            _archived_scans(source, days, STEADY_UPTREND_RULE_VERSION) | early_archives
        )
        sustained_replay = replay_uptrend_signals(market)
        early_replay = replay_uptrend_signals(market, early=True)
        evaluation = evaluate_uptrend(
            market, sustained_replay, _archived_signals(days, steady_archives)
        )
        early = evaluate_uptrend(
            market, early_replay, _archived_signals(days, early_archives, early=True)
        )
        timing = evaluate_early_uptrend_timing(market, early_replay, sustained_replay)
        breakout = evaluate_box_breakouts(
            market, replay_box_breakouts(market), _archived_breakouts(days, box_archives)
        )
        rebound_replay = replay_downtrend_rebounds(market)
        rebound = evaluate_downtrend_rebounds(
            market, rebound_replay, _archived_rebounds(days, rebound_archives)
        )
        report = MarketUptrendEvaluationRead(
            status="ready",
            rule_version=EARLY_UPTREND_RULE_VERSION,
            as_of=days[-1],
            window_from=days[0],
            history_sessions=len(days),
            available_sessions=available_sessions,
            archived_sessions=len(steady_archives),
            replay=evaluation.replay,
            recorded=evaluation.recorded,
            forecasts=evaluation.forecasts,
            checks=evaluation.checks,
            early=MarketEarlyUptrendEvaluationRead(
                archived_sessions=len(early_archives),
                replay=early.replay,
                recorded=early.recorded,
                forecasts=early.forecasts,
                checks=early.checks,
                timing=timing,
            ),
            breakout=MarketBoxBreakoutEvaluationRead(
                rule_version=RANGE_BREAKOUT_RULE_VERSION,
                archived_sessions=len(box_archives),
                **asdict(breakout),
            ),
            rebound=MarketReboundEvaluationRead(
                rule_version=REBOUND_RULE_VERSION,
                archived_sessions=len(rebound_archives),
                recent_window_from=days[-min(len(days), REBOUND_RECENT_EVALUATION_SESSIONS)],
                recent_replay=summarize_recent_rebounds(market, rebound_replay),
                **asdict(rebound),
            ),
        )
        _write_cache(key, _REPORT.dump_json(report), _RETENTION_SECONDS)
