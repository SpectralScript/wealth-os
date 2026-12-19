"""用受管日线和限价生成盘后异动快照，页面只读取计算结果。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict
from datetime import date, datetime, timedelta
from math import isclose
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat, TypeAdapter
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from wealth_quant.data.market.equity_session import EquityMarketSession
from wealth_quant.features.index_anomalies import (
    INDEX_MIN_CLOSES,
    IndexBreadth,
    measure_index_breadth,
    scan_index_anomalies,
)
from wealth_quant.features.market_anomalies import (
    AMOUNT_WINDOW,
    BASELINE_RULE,
    LIMIT_LOOKBACK,
    MIN_PRICE_CLOSES,
    OPPORTUNITY_VOLUME_SESSIONS,
    PRICE_CLOSES,
    RULE_VERSION,
    RULES,
    TURN_CLOSES,
    UPTREND_CLOSES,
    VOLATILITY_CLOSES,
    VOLUME_WINDOW,
    AnomalyBar,
    AnomalyCode,
    Family,
    PriceAnomaly,
    first_limit_anomaly,
    limit_streak_anomaly,
    scan_equity_anomalies,
    scan_equity_volume_spikes,
    scan_weekly_pullback_anomalies,
)
from wealth_quant.features.market_anomaly_rules import (
    BOX_SESSIONS,
    EARLY_UPTREND_RULE_VERSION,
    HISTORICAL_RANGE_BREAKOUT_DESCRIPTIONS,
    HISTORICAL_REBOUND_DESCRIPTIONS,
    HISTORICAL_UPTREND_DESCRIPTIONS,
    HISTORICAL_VOLUME_SPIKE_DESCRIPTIONS,
    HISTORICAL_WEEKLY_PULLBACK_DESCRIPTIONS,
    INDUSTRY_VOLUME_SPIKE_RULE_VERSION,
    MA20_VOLUME_RULE_VERSION,
    PHASED_REBOUND_RULE_VERSION,
    REBOUND_RULE_VERSION,
    VOLUME_FIRST_SIGNAL_LOOKBACK,
    VOLUME_INDUSTRY_LEVEL,
    WEEKLY_PULLBACK_RULE_VERSION,
)
from wealth_quant.features.market_box_evaluation import box_clearance_band
from wealth_quant.features.market_rebound_evaluation import rebound_recovery_band
from wealth_quant.features.market_sentiment import SentimentSession
from wealth_quant.features.market_structure import cumulative_return
from wealth_quant.features.market_uptrend import EARLY_UPTREND_CLOSES
from wealth_quant.features.market_uptrend_evaluation import (
    UPTREND_REFERENCE_LOW_SESSIONS,
    UptrendForecast,
    measure_uptrend_contexts,
    uptrend_daily_rate,
    uptrend_speed_band,
)
from wealth_quant.features.market_volume import (
    VOLUME_LIMIT_WINDOW,
    VolumePriceRange,
    first_volume_spike_symbols,
    gain_from_session_high,
    gain_from_session_low,
    measure_industry_volume,
    measure_volume_price_range,
    rank_industry_volume,
    volume_price_range_start,
)
from wealth_quant.features.weekly_pullback import (
    WEEKLY_PULLBACK_HISTORY_DAYS,
    WEEKLY_PULLBACK_HISTORY_SESSIONS,
    weekly_pullback_window,
)
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.instrument_details import (
    stock_session_indicators,
    stock_session_quotes,
)
from wealth_quant.providers.tushare.market_monitor import EquityListing, chain_equal_weight

from app.core.time import now_china
from app.db.session import SessionLocal
from app.domain.financial_objects import (
    has_only_beijing_stocks,
    is_beijing_exchange_index,
    is_sh_sz_a_stock,
)
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_board_index import project_board_index
from app.infrastructure.wealth_quant.market_board_scope import beijing_only_boards
from app.infrastructure.wealth_quant.market_breadth import read_equal_history
from app.infrastructure.wealth_quant.market_cache import (
    _read_cache,
    _write_cache,
    cached_projection,
    refresh_lock,
)
from app.infrastructure.wealth_quant.market_chart_adjustment import project_adjusted_market_series
from app.infrastructure.wealth_quant.market_equity_snapshot import _read_dataset
from app.infrastructure.wealth_quant.market_industry_directory import (
    directory_members,
    read_industry_directory,
    refresh_industry_directories,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    BROAD_BENCHMARKS,
    _market_series,
    _wind_series,
    read_cached_equity_sessions,
    read_equity_session,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.market_sentiment import (
    read_cached_sentiment_sessions,
    read_or_load_sentiment_session,
    read_sentiment_warning_codes,
)
from app.infrastructure.wealth_quant.market_theme_indices import (
    read_theme_index_catalog,
    read_theme_observations,
)
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_level_two,
    shenwan_catalog,
)
from app.models.watchlist import Watchlist
from app.schemas.market_anomalies import (
    AnomalyScope,
    AnomalyScopeFilter,
    AnomalySort,
    AnomalySortDirection,
    BoxBreakoutFilter,
    MarketAnomaliesRead,
    MarketAnomalyCoverage,
    MarketAnomalyRead,
    MarketAnomalyRuleRead,
    MarketUptrendContextRead,
    MarketUptrendEvaluationRead,
    MarketVolumeIndustryRead,
    MarketVolumeIndustryScanRead,
    MarketVolumeStockRead,
    UptrendPhaseFilter,
)
from app.schemas.market_equity_snapshot import EquitySnapshotStatus
from app.services.watchlist import list_watchlists, watchlist_stock_symbol

_BATCH = 36
_HISTORY_BATCH = 8
_VOLUME_PRICE_ATTEMPTS = 3
_VOLUME_TRIGGER_SYMBOLS = TypeAdapter(frozenset[str])
_MARKET_VOLUME_RATIO = TypeAdapter(FiniteFloat)
_STOCK_HISTORY_SESSIONS = max(PRICE_CLOSES, WEEKLY_PULLBACK_HISTORY_SESSIONS)
_STOCK_CALENDAR_DAYS = max(215, WEEKLY_PULLBACK_HISTORY_DAYS)
_RETAIN_SECONDS = 90 * 86_400
_PREVIOUS_RULE_VERSION = 6
_HISTORICAL_RULE_DESCRIPTIONS = (
    HISTORICAL_UPTREND_DESCRIPTIONS
    + HISTORICAL_RANGE_BREAKOUT_DESCRIPTIONS
    + HISTORICAL_REBOUND_DESCRIPTIONS
    + HISTORICAL_VOLUME_SPIKE_DESCRIPTIONS
    + HISTORICAL_WEEKLY_PULLBACK_DESCRIPTIONS
)
_READ_RULE_VERSIONS = (
    RULE_VERSION,
    *sorted(
        {REBOUND_RULE_VERSION} | {version for version, _ in _HISTORICAL_RULE_DESCRIPTIONS},
        reverse=True,
    ),
    _PREVIOUS_RULE_VERSION,
)
_ERRORS = (TushareProviderError, RedisError, KeyError, TypeError, ValueError)
_RULES = [
    MarketAnomalyRuleRead(
        **(asdict(rule) | {"description": rule.description.replace("全市场等权", "沪深 A 股等权")})
        if rule.profiles == ("stock",)
        else asdict(rule)
    )
    for rule in RULES
]
_BASELINE = BASELINE_RULE.replace("其他有效 A 股", "其他有效沪深 A 股").replace(
    "且全市场等权日收益", "且沪深 A 股等权日收益"
)
_RULE_ORDER = {rule.code: index for index, rule in enumerate(RULES)}
_RULE_FAMILY = {rule.code: rule.family for rule in RULES}
_UPTREND_STAGE_ORDER = {"confirmed": 0, "structure_watch": 1, "pullback": 2}
_UPTREND_CODES = {"sustained_uptrend", "early_steady_uptrend"}
_VOLUME_STOCK_SORTS = {
    "volume_return_5d", "volume_gain_from_low_5d", "volume_gain_from_high_5d",
    "volume_pe_ttm", "volume_float_market_cap",
    "volume_dividend_yield_ttm", "volume_turnover_rate",
}
_FORECAST_CODES = _UPTREND_CODES | {"range_turn_up", "downtrend_rebound"}
_TREND_ORDER = {"down": 0, "mixed": 1, "range": 2, "up": 3}
_HISTORICAL_STEADY_DESCRIPTIONS = dict(HISTORICAL_UPTREND_DESCRIPTIONS)


def _rules_for_version(version: int) -> list[MarketAnomalyRuleRead]:
    if version >= RULE_VERSION:
        return _RULES
    legacy_breakout = next(
        (description for last_version, description in HISTORICAL_RANGE_BREAKOUT_DESCRIPTIONS
         if version <= last_version),
        None,
    )
    descriptions = {
        "range_turn_up": legacy_breakout,
        "downtrend_rebound": next(
            (description for cutoff, description in HISTORICAL_REBOUND_DESCRIPTIONS
             if version <= cutoff),
            None,
        ),
        "sustained_uptrend": _HISTORICAL_STEADY_DESCRIPTIONS.get(version),
        "volume_spike_ma5": next(
            (description for cutoff, description in HISTORICAL_VOLUME_SPIKE_DESCRIPTIONS
             if version <= cutoff),
            None,
        ),
        "weekly_uptrend_pullback": dict(HISTORICAL_WEEKLY_PULLBACK_DESCRIPTIONS).get(version),
    }
    return [
        rule.model_copy(update={"description": description})
        if (description := descriptions.get(rule.code))
        else rule
        for rule in _RULES
        if (version >= EARLY_UPTREND_RULE_VERSION or rule.code != "early_steady_uptrend")
        and (version >= WEEKLY_PULLBACK_RULE_VERSION or rule.code != "weekly_uptrend_pullback")
    ]


class _Target(BaseModel):
    symbol: str
    name: str
    scope: AnomalyScope
    target: Literal["stock", "index", "equal-weight", "industry", "theme", "stock-group"]
    calculated: bool = False


class _Scan(BaseModel):
    trade_date: date
    updated_at: datetime
    sh_sz_stocks: bool = False
    catalog: dict[str, _Target] = Field(default_factory=dict)
    catalog_complete: bool = False
    boards: dict[str, bool] = Field(default_factory=dict)
    board_attempts: dict[str, int] = Field(default_factory=dict)
    board_market_returns: dict[date, float] = Field(default_factory=dict)
    equity_attempts: dict[date, int] = Field(default_factory=dict)
    limit_attempts: dict[date, int] = Field(default_factory=dict)
    equity_done: bool = False
    stock_done: bool = False
    stock_missing_session: bool = False
    stock_scanned_at: datetime | None = None
    stock_uptrend_context_ready: bool = False
    limits_done: bool = False
    custom_done: bool = False
    stock_eligible: int = 0
    stock_analyzed: int = 0
    stock_session_analyzed: int = 0
    stock_amount_analyzed: int = 0
    stock_volatility_analyzed: int = 0
    stock_rounding_analyzed: int = 0
    stock_turn_analyzed: int = 0
    stock_box_breakout_analyzed: int | None = None
    stock_uptrend_analyzed: int = 0
    stock_early_uptrend_analyzed: int = 0
    stock_weekly_pullback_analyzed: int | None = None
    stock_weekly_pullback_done: bool = False
    stock_weekly_pullback_valuation_status: EquitySnapshotStatus | None = None
    stock_volume_analyzed: int = 0
    stock_volume_industries_ready: bool = False
    stock_volume_scan: MarketVolumeIndustryScanRead | None = None
    stock_volume_price_attempts: int = 0
    stock_volume_price_pending: tuple[str, ...] = ()
    stock_quote_attempts: int = 0
    limit_days: int = 0
    limit_eligible: int = 0
    limit_analyzed: int = 0
    items: list[MarketAnomalyRead] = Field(default_factory=list)

    def with_sh_sz_stocks(self) -> _Scan:
        if self.sh_sz_stocks:
            return self
        # 保留已核验的板块进度，只清空旧个股口径的统计和重试状态。
        defaults = _Scan(trade_date=self.trade_date, updated_at=self.updated_at, sh_sz_stocks=True)
        fields = {
            key
            for key in _Scan.model_fields
            if key.startswith(("stock_", "limit_", "equity_")) or key == "sh_sz_stocks"
        }
        return self.model_copy(
            update=defaults.model_dump(include=fields)
            | {
                "items": [row for row in self.items if row.scope != "stock"],
            }
        )


class _Custom(BaseModel):
    coverage: MarketAnomalyCoverage
    items: list[MarketAnomalyRead]


_STATE = TypeAdapter(_Scan)
_CUSTOM = TypeAdapter(_Custom)
_DATES = TypeAdapter(list[date])


def _exclude_boards(state: _Scan, excluded: set[str]) -> None:
    for symbol in state.catalog.keys() & excluded:
        state.catalog.pop(symbol)
        state.boards.pop(symbol, None)
        state.board_attempts.pop(symbol, None)
    state.items = [
        row
        for row in state.items
        if row.scope == "stock"
        or (not is_beijing_exchange_index(row.symbol) and row.symbol not in excluded)
    ]


def _key(source: ManagedTushareSource, version: int = RULE_VERSION) -> str:
    return f"{_SERIES_CACHE}:anomalies:v{version}:{source.key}"


def _state_key(source: ManagedTushareSource, day: date, version: int = RULE_VERSION) -> str:
    return f"{_key(source, version)}:{day}"


def _volume_history_key(source: ManagedTushareSource, version: int = RULE_VERSION) -> str:
    return f"{_key(source, version)}:volume-history"


def _event_rows(target: _Target, events: tuple[PriceAnomaly, ...]) -> list[MarketAnomalyRead]:
    return [
        MarketAnomalyRead(
            symbol=target.symbol,
            name=target.name,
            scope=target.scope,
            target=target.target,
            **asdict(event),
        )
        for event in events
    ]


def _project_opportunity_metrics(row: MarketAnomalyRead) -> MarketAnomalyRead:
    if row.rebound is not None:
        return row.model_copy(update={"rebound_band": rebound_recovery_band(row.rebound.recovery)})
    if row.box_breakout is not None:
        return row.model_copy(update={
            "box_breakout_band": box_clearance_band(row.box_breakout.current_clearance),
        })
    if (
        row.code not in _UPTREND_CODES
        or row.move is None
        or row.move <= -1
        or row.window < 1
    ):
        return row
    rate = uptrend_daily_rate(row.move, row.window)
    return row.model_copy(update={
        "uptrend_daily_rate": rate, "uptrend_speed_band": uptrend_speed_band(rate),
    })


def _forecast_index(
    report: MarketUptrendEvaluationRead,
    rebound_version: int | None,
) -> dict[tuple[str, str, str], tuple[UptrendForecast, ...]]:
    grouped: dict[tuple[str, str, str], list[UptrendForecast]] = {}
    rebound = report.rebound
    for code, estimates in (
        ("sustained_uptrend", report.forecasts),
        ("early_steady_uptrend", report.early.forecasts if report.early else ()),
        ("range_turn_up", report.breakout.forecasts if report.breakout else ()),
        (
            "downtrend_rebound",
            rebound.forecasts if rebound is not None and rebound.rule_version == rebound_version
            else (),
        ),
    ):
        for estimate in estimates:
            grouped.setdefault((code, estimate.stage, estimate.band), []).append(estimate)
    return {key: tuple(values) for key, values in grouped.items()}


def _attach_forecasts(
    row: MarketAnomalyRead,
    forecasts: dict[tuple[str, str, str], tuple[UptrendForecast, ...]],
) -> MarketAnomalyRead:
    if not forecasts:
        return row
    if row.rebound and row.rebound_band:
        phase = "rebound_confirmed" if row.rebound.stage == "confirmed" else "rebound_observation"
        band = row.rebound_band
    elif row.box_breakout and row.box_breakout.ma_confirmation and row.box_breakout_band:
        phase = (
            "breakout_confirmed"
            if row.box_breakout.stage == "confirmed"
            else "breakout_observation"
        )
        band = row.box_breakout_band
    elif row.uptrend_stage and row.uptrend_speed_band:
        phase, band = row.uptrend_stage, row.uptrend_speed_band
    else:
        return row
    estimates = forecasts.get((row.code, phase, band))
    return row.model_copy(update={"forecasts": estimates}) if estimates else row


def _event_order(row: MarketAnomalyRead) -> tuple[int, int]:
    if evidence := row.rebound or row.box_breakout or row.weekly_pullback:
        phase = int(evidence.stage != "confirmed")
    else:
        phase = _UPTREND_STAGE_ORDER.get(row.uptrend_stage or "", 0)
    return _RULE_ORDER[row.code], phase


def _forecast_probability(row: MarketAnomalyRead, estimate: UptrendForecast) -> float | None:
    if row.rebound is not None:
        return estimate.rebound_low_hold_probability
    if row.box_breakout is not None:
        return estimate.box_hold_probability
    return estimate.steady_probability


type _SortValue = float | str | date | tuple[int, int]

_SORT_KEYS: dict[AnomalySort, Callable[[MarketAnomalyRead], _SortValue | None]] = {
    "symbol": lambda row: row.symbol,
    "event": _event_order,
    "move": lambda row: row.move,
    "window": lambda row: (
        row.rebound.age if row.rebound else row.box_breakout.age if row.box_breakout
        else None if row.weekly_pullback else row.window
    ),
    "trend": lambda row: _TREND_ORDER.get(row.trend or ""),
    "gain_since_low": lambda row: (
        row.uptrend_context.gain_since_low if row.uptrend_context else None
    ),
    "path_efficiency": lambda row: row.uptrend_path_efficiency,
    "daily_rate": lambda row: row.uptrend_daily_rate,
    "daily_volatility": lambda row: row.uptrend_daily_volatility,
    "max_drawdown": lambda row: row.uptrend_max_drawdown,
    "excess_return": lambda row: row.uptrend_context.excess_return if row.uptrend_context else None,
    "box_top": lambda row: row.box_breakout.box_top_price if row.box_breakout else None,
    "box_bottom": lambda row: row.box_breakout.box_bottom_price if row.box_breakout else None,
    "clearance": lambda row: row.box_breakout.current_clearance if row.box_breakout else None,
    "breakout_volume_ratio": lambda row: (
        row.box_breakout.breakout_volume_ratio if row.box_breakout else None
    ),
    "rebound_loss": lambda row: row.rebound.previous_return if row.rebound else None,
    "rebound_low": lambda row: row.rebound.low_price if row.rebound else None,
    "rebound_ma10": lambda row: row.rebound.close_to_ma10 if row.rebound else None,
    "rebound_followthrough": lambda row: row.rebound.followthrough_return if row.rebound else None,
    "rebound_invalidation": lambda row: row.rebound.invalidation_price if row.rebound else None,
    "volume_ratio": lambda row: row.volume_ratio,
    "volume_price_position": lambda row: (
        row.volume_price_range.position if row.volume_price_range else None
    ),
    "volume_shares": lambda row: row.volume_shares,
    "volume_ma5": lambda row: row.volume_ma5,
    "volume_ma20": lambda row: row.volume_ma20,
    "volume_return_5d": lambda row: row.volume_stock.return_5d if row.volume_stock else None,
    "volume_gain_from_low_5d": lambda row: (
        row.volume_stock.gain_from_low_5d if row.volume_stock else None
    ),
    "volume_gain_from_high_5d": lambda row: (
        row.volume_stock.gain_from_high_5d if row.volume_stock else None
    ),
    "volume_pe_ttm": lambda row: row.volume_stock.pe_ttm if row.volume_stock else None,
    "volume_float_market_cap": lambda row: (
        row.volume_stock.float_market_cap_cny if row.volume_stock else None
    ),
    "volume_dividend_yield_ttm": lambda row: (
        row.volume_stock.dividend_yield_ttm if row.volume_stock else None
    ),
    "volume_turnover_rate": lambda row: (
        row.volume_stock.turnover_rate if row.volume_stock else None
    ),
    "volume_industry": lambda row: row.volume_industry.name if row.volume_industry else None,
    "industry_volume_ratio": lambda row: (
        row.volume_industry.volume_ratio if row.volume_industry else None
    ),
    "industry_volume_breakout_ratio": lambda row: (
        row.volume_industry.breakout_ratio if row.volume_industry else None
    ),
    "volume_industry_level_two": lambda row: (
        row.volume_industry_level_two.name if row.volume_industry_level_two else None
    ),
    "industry_level_two_volume_ratio": lambda row: (
        row.volume_industry_level_two.volume_ratio if row.volume_industry_level_two else None
    ),
    "industry_level_two_volume_breakout_ratio": lambda row: (
        row.volume_industry_level_two.breakout_ratio if row.volume_industry_level_two else None
    ),
    "weekly_rising_weeks": lambda row: (
        row.weekly_pullback.rising_weeks if row.weekly_pullback else None
    ),
    "weekly_drawdown": lambda row: (
        row.weekly_pullback.weekly_drawdown if row.weekly_pullback else None
    ),
    "weekly_efficiency": lambda row: (
        row.weekly_pullback.weekly_efficiency if row.weekly_pullback else None
    ),
    "weekly_support": lambda row: (
        row.weekly_pullback.support_period if row.weekly_pullback else None
    ),
    "weekly_support_distance": lambda row: (
        row.weekly_pullback.close_to_support if row.weekly_pullback else None
    ),
    "weekly_long_trend_return": lambda row: (
        row.weekly_pullback.long_trend_return if row.weekly_pullback else None
    ),
    "weekly_long_trend_shape": lambda row: (
        row.weekly_pullback.long_trend_shape if row.weekly_pullback else None
    ),
    "weekly_pullback_depth": lambda row: row.weekly_pullback.pullback if row.weekly_pullback
    else None,
    "weekly_touch_date": lambda row: row.weekly_touch_date,
    "forecast_return": lambda row: next(
        (estimate.expected_return for estimate in row.forecasts if estimate.horizon == 10), None
    ),
    "forecast_probability": lambda row: next(
        (
            _forecast_probability(row, estimate)
            for estimate in row.forecasts
            if estimate.horizon == 10
        ),
        None,
    ),
}
_DEFAULT_VOLUME_SORT: tuple[tuple[AnomalySort, AnomalySortDirection], ...] = (
    ("volume_ratio", "desc"),
    ("volume_price_position", "asc"),
    ("volume_return_5d", "desc"),
    ("move", "desc"),
    ("volume_float_market_cap", "desc"),
    ("volume_dividend_yield_ttm", "desc"),
    ("symbol", "asc"),
)


def _sort_anomalies(
    rows: list[MarketAnomalyRead], sort_by: AnomalySort, direction: AnomalySortDirection
) -> list[MarketAnomalyRead]:
    key = _SORT_KEYS[sort_by]
    present = []
    missing = []
    for row in rows:
        value = key(row)
        if value is None:
            missing.append(row)
        else:
            present.append((value, row))
    # 同值保留默认顺序，空值在两个方向都放在末尾。
    present.sort(key=lambda item: item[0], reverse=direction == "desc")
    return [row for _, row in present] + missing


def _append(state: _Scan, rows: list[MarketAnomalyRead]) -> None:
    # 任务重试只更新该标的和事件，不累积重复行。
    known = {(row.scope, row.symbol, row.code): row for row in state.items}
    known.update({(row.scope, row.symbol, row.code): row for row in rows})
    state.items = list(known.values())


def _coverage(state: _Scan) -> dict[AnomalyScope, MarketAnomalyCoverage]:
    result: dict[AnomalyScope, MarketAnomalyCoverage] = {
        "market": MarketAnomalyCoverage(),
        "industry": MarketAnomalyCoverage(),
        "theme": MarketAnomalyCoverage(),
    }
    for code, target in state.catalog.items():
        group = result[target.scope]
        group.eligible += 1
        group.analyzed += state.boards.get(code, False)
        group.pending += code not in state.boards
    return {
        **result,
        "stock": MarketAnomalyCoverage(
            eligible=state.stock_eligible,
            analyzed=state.stock_analyzed,
            pending=(
                0
                if state.stock_done and not state.stock_missing_session
                else max(0, state.stock_eligible - state.stock_analyzed)
            ),
        ),
    }


def read_market_anomalies(
    day: date | None,
    scope: AnomalyScopeFilter | None,
    code: AnomalyCode | None,
    keyword: str | None,
    offset: int,
    limit: int,
    user_id: str,
    *,
    family: Family | None = None,
    breakout_stage: BoxBreakoutFilter | None = None,
    rebound_stage: BoxBreakoutFilter | None = None,
    weekly_pullback_stage: BoxBreakoutFilter | None = None,
    uptrend_phase: UptrendPhaseFilter | None = None,
    sort_by: AnomalySort | None = None,
    direction: AnomalySortDirection = "desc",
    forecast_reader: Callable[[], MarketUptrendEvaluationRead] | None = None,
) -> MarketAnomaliesRead:
    source = enabled_tushare_source()
    if source is None:
        return MarketAnomaliesRead(status="unconfigured", rules=_RULES, baseline_rule=_BASELINE)
    volume_view = code == "volume_spike_ma5"
    date_keys = [_key(source, version) for version in _READ_RULE_VERSIONS]
    if volume_view:
        date_keys.extend(_volume_history_key(source, version) for version in _READ_RULE_VERSIONS)
    dates = sorted(
        {
            stamp
            for key in date_keys
            for stamp in (_read_cache(f"{key}:days", _DATES) or [])
        },
        reverse=True,
    )[:45]
    target = day or (dates[0] if dates else None)
    state = None
    version = RULE_VERSION
    if target:
        for version in _READ_RULE_VERSIONS:
            state = _read_cache(_state_key(source, target, version), _STATE)
            if volume_view and (state is None or state.stock_volume_scan is None):
                history_key = f"{_volume_history_key(source, version)}:{target}"
                state = _read_cache(history_key, _STATE) or state
            if state is not None:
                break
    if state is None:
        return MarketAnomaliesRead(
            status="unavailable" if day and day not in dates else "waiting",
            trade_date=target,
            trading_days=dates,
            rules=_RULES,
            baseline_rule=_BASELINE,
        )
    state = state.with_sh_sz_stocks()
    excluded = beijing_only_boards(source, state.trade_date)
    visible = state.model_copy(
        update={
            "catalog": {
                code: row
                for code, row in state.catalog.items()
                if code not in excluded and not is_beijing_exchange_index(code)
            },
        },
    )
    coverage = _coverage(visible)
    custom = _read_cache(f"{_state_key(source, state.trade_date, version)}:user:{user_id}", _CUSTOM)
    if custom is not None and custom.items:
        with SessionLocal() as db:
            excluded |= {
                group.id
                for group in list_watchlists(db, user_id)
                if not group.is_default
                and has_only_beijing_stocks(
                    stock_code
                    for item in group.items
                    if (stock_code := watchlist_stock_symbol(item))
                )
            }
    if custom is not None and all(row.symbol not in excluded for row in custom.items):
        coverage["custom"] = custom.coverage
    running = (
        not state.stock_done
        or state.stock_missing_session
        or not state.limits_done
        or not state.custom_done
        or not state.catalog_complete
        or any(group.pending for group in coverage.values())
    )
    # 未处理完的历史快照保留截至当时的结果与覆盖。
    partial = (
        running
        or state.limit_days < LIMIT_LOOKBACK + 1
        or state.limit_analyzed < state.limit_eligible
        or any(group.analyzed < group.eligible for group in coverage.values())
    )
    query = (keyword or "").strip().upper()
    events = [*state.items, *(custom.items if custom else ())]
    requested_codes = _UPTREND_CODES if code == "sustained_uptrend" else {code}
    filtered = [
        row
        for row in events
        if (scope is None or row.scope == scope or (scope == "index" and row.scope != "stock"))
        and (
            row.scope == "stock"
            or (not is_beijing_exchange_index(row.symbol) and row.symbol not in excluded)
        )
        and (row.scope != "stock" or is_sh_sz_a_stock(row.symbol))
        and (code is None or row.code in requested_codes)
        and (family is None or _RULE_FAMILY[row.code] == family)
        and (
            breakout_stage is None
            or row.box_breakout is not None
            and (row.box_breakout.stage == "confirmed") == (breakout_stage == "confirmed")
        )
        and (
            rebound_stage is None
            or row.rebound is not None
            and (row.rebound.stage == "confirmed") == (rebound_stage == "confirmed")
        )
        and (
            weekly_pullback_stage is None
            or row.weekly_pullback is not None
            and row.weekly_pullback.stage == weekly_pullback_stage
        )
        and (not query or query in row.symbol.upper() or query in row.name.upper())
    ]
    if code is None or code == "sustained_uptrend":
        # 仍处于启动窗口的股票优先保留初期证据，在筛选阶段和分页前去重。
        early = {
            (row.scope, row.symbol) for row in filtered if row.code == "early_steady_uptrend"
        }
        filtered = [
            row for row in filtered
            if row.code != "sustained_uptrend" or (row.scope, row.symbol) not in early
        ]
    if uptrend_phase is not None:
        phase_code = "early_steady_uptrend" if uptrend_phase == "early" else "sustained_uptrend"
        filtered = [row for row in filtered if row.code == phase_code]
    filtered.sort(
        key=lambda row: (
            _RULE_ORDER[row.code],
            row.box_breakout.age if row.box_breakout is not None else 0,
            row.rebound.age if row.rebound is not None else 0,
            -row.box_breakout.current_clearance if row.box_breakout is not None else 0,
            row.window if row.code == "early_steady_uptrend" else 0,
            -int(row.ma5_crossed_ma20),
            -int(row.ma5_crossed_ma10),
            _UPTREND_STAGE_ORDER.get(row.uptrend_stage or "", 0),
            row.uptrend_close_to_ma20 is not None and row.uptrend_close_to_ma20 < 0,
            row.uptrend_daily_volatility or 0,
            row.uptrend_recent_daily_volatility or 0,
            row.uptrend_max_drawdown or 0,
            -(row.trend_days or 0),
            -(row.volume_ratio or 0),
            row.market_breadth is not None and row.market_residual is None,
            -(row.volatility_multiple or 0),
            -abs(row.move or 0),
            row.symbol,
        )
    )
    forecast_sort = sort_by in {"forecast_return", "forecast_probability"}
    rebound_version = next(
        (rule for rule in (REBOUND_RULE_VERSION, PHASED_REBOUND_RULE_VERSION) if version >= rule),
        None,
    )
    forecasts = {}
    if filtered and forecast_reader is not None and (code in _FORECAST_CODES or forecast_sort):
        report = forecast_reader()
        if report.as_of == state.trade_date:
            forecasts = _forecast_index(report, rebound_version)

    def project(row: MarketAnomalyRead) -> MarketAnomalyRead:
        return _attach_forecasts(_project_opportunity_metrics(row), forecasts)

    sort_needs_projection = sort_by == "daily_rate" or forecast_sort
    if sort_needs_projection:
        filtered = [project(row) for row in filtered]
    if volume_view or sort_by in _VOLUME_STOCK_SORTS:
        filtered = _project_volume_stocks(filtered, source, state.trade_date)
    if volume_view:
        # 稳定排序从最低优先级开始，沿用单列排序的空值处理。
        for column, order in reversed(_DEFAULT_VOLUME_SORT):
            filtered = _sort_anomalies(filtered, column, order)
        leader = state.stock_volume_scan.leader if state.stock_volume_scan else None
        industry_sort: AnomalySort = (
            "industry_level_two_volume_ratio" if leader and leader.level == 2
            else "industry_volume_ratio"
        )
        filtered = _sort_anomalies(filtered, industry_sort, "desc")
    if sort_by is not None:
        filtered = _sort_anomalies(filtered, sort_by, direction)
    page = filtered[offset : offset + limit]
    now = now_china()
    current_target = state.trade_date == now.date() and now.hour >= 17
    volume_scan = None
    if version >= INDUSTRY_VOLUME_SPIKE_RULE_VERSION:
        volume_scan = state.stock_volume_scan or MarketVolumeIndustryScanRead(status="pending")
        if volume_view and volume_scan.status != "pending":
            volume_scan = volume_scan.model_copy(update={
                "market_volume_ratio": _read_market_volume_ratio(source, state.trade_date, version),
            })
    return MarketAnomaliesRead(
        status="running" if running and current_target else "partial" if partial else "ready",
        trade_date=state.trade_date,
        trading_days=dates,
        rule_version=version,
        updated_at=state.updated_at,
        coverage=coverage,
        limit_days=state.limit_days,
        limit_eligible=state.limit_eligible,
        limit_analyzed=state.limit_analyzed,
        stock_session_analyzed=state.stock_session_analyzed,
        stock_amount_analyzed=state.stock_amount_analyzed,
        stock_volatility_analyzed=state.stock_volatility_analyzed,
        stock_rounding_analyzed=state.stock_rounding_analyzed,
        stock_turn_analyzed=state.stock_turn_analyzed,
        stock_rebound_analyzed=state.stock_turn_analyzed if rebound_version is not None else None,
        rebound_rule_version=rebound_version,
        stock_box_breakout_analyzed=state.stock_box_breakout_analyzed,
        stock_uptrend_analyzed=state.stock_uptrend_analyzed,
        stock_early_uptrend_analyzed=state.stock_early_uptrend_analyzed,
        stock_weekly_pullback_analyzed=state.stock_weekly_pullback_analyzed,
        weekly_pullback_valuation_status=state.stock_weekly_pullback_valuation_status,
        stock_volume_analyzed=state.stock_volume_analyzed,
        volume_industry_scan=volume_scan,
        opportunities_available=(
            (volume_view and volume_scan is not None and volume_scan.status != "pending")
            or (
                version != _PREVIOUS_RULE_VERSION
                and state.stock_done
                and not state.stock_missing_session
            )
        ),
        board_benchmark_days=len(state.board_market_returns),
        catalog_complete=state.catalog_complete,
        items=page if sort_needs_projection else [project(row) for row in page],
        total=len(filtered),
        rules=_rules_for_version(version),
        baseline_rule=_BASELINE,
    )


def _read_market_volume_ratio(
    source: ManagedTushareSource, day: date, version: int = RULE_VERSION,
) -> float | None:
    window: Literal[5, 20] = VOLUME_WINDOW if version >= MA20_VOLUME_RULE_VERSION else 5

    def calculate() -> float:
        days = read_market_calendar(source, day - timedelta(days=60), day)[-(window + 1):]
        if len(days) != window + 1 or days[-1] != day:
            raise ValueError("大盘量比缺少完整交易日历。")
        sessions = read_cached_equity_sessions(source, days)
        if set(days) != sessions.keys():
            raise ValueError("大盘量比缺少已核验的全市场日线。")
        volumes = [sessions[stamp].volumes_shares or {} for stamp in days]
        members = {symbol for symbol in volumes[-1] if is_sh_sz_a_stock(symbol)}
        result = measure_industry_volume(volumes, {"market": members}, window=window).get("market")
        if result is None:
            raise ValueError("大盘量比缺少共同可比的成交股数。")
        return result.volume_ratio

    with suppress(*_ERRORS):
        return cached_projection(
            f"market-volume-ma{window}:v1",
            (source.key, day),
            _MARKET_VOLUME_RATIO,
            calculate,
            ttl=300 if day == now_china().date() else 86_400,
        )
    return None


def _project_volume_stocks(
    rows: list[MarketAnomalyRead], source: ManagedTushareSource, day: date,
) -> list[MarketAnomalyRead]:
    if not any(row.code == "volume_spike_ma5" for row in rows):
        return rows

    # 估值、累计收益和 K 线实体高低点各自缺数时留空。
    valuations = {}
    with suppress(*_ERRORS):
        valuations = _read_dataset(source, day, "daily-basic", stock_session_indicators).rows
    days: tuple[date, ...] = ()
    quote_days: tuple[date, ...] = ()
    sessions: dict[date, EquityMarketSession] = {}
    with suppress(*_ERRORS):
        quote_days = read_market_calendar(source, day - timedelta(days=30), day)[-6:]
        days = quote_days[-5:]
        if len(days) == 5 and days[-1] == day:
            sessions = read_cached_equity_sessions(source, days)
    quotes: list[dict[str, dict[str, float]]] = []
    if len(quote_days) == 6 and quote_days[-1] == day:
        with suppress(*_ERRORS):
            for stamp in quote_days:
                daily = _read_dataset(source, stamp, "daily", stock_session_quotes)
                quotes.append(daily.rows)

    def project(row: MarketAnomalyRead) -> MarketAnomalyRead:
        if row.code != "volume_spike_ma5":
            return row
        fields = valuations.get(row.symbol, {})
        returns = {
            stamp: value
            for stamp, session in sessions.items()
            if (value := session.returns.get(row.symbol)) is not None
        }
        stock_quotes = [daily.get(row.symbol, {}) for daily in quotes] if len(quotes) == 6 else []
        stock = MarketVolumeStockRead(
            return_5d=cumulative_return(days, returns, 5),
            gain_from_low_5d=gain_from_session_low(
                stock_quotes, use_candle_body=True, include_last_in_range=False,
            ),
            gain_from_high_5d=gain_from_session_high(
                stock_quotes, use_candle_body=True, include_last_in_range=False,
            ),
            pe_ttm=fields.get("pe_ttm"),
            float_market_cap_cny=(
                row.volume_stock.float_market_cap_cny
                if row.volume_stock and row.volume_stock.float_market_cap_cny is not None
                else fields.get("circ_mv")
            ),
            dividend_yield_ttm=fields.get("dv_ttm"),
            turnover_rate=fields.get("turnover_rate"),
        )
        return row.model_copy(update={"volume_stock": stock})

    return [project(row) for row in rows]


def _fetch_days[T](
    days: tuple[date, ...],
    cached: dict[date, T],
    attempts: dict[date, int],
    load: Callable[[date], T],
) -> bool:
    def can_retry(day: date) -> bool:
        return day not in cached and attempts.get(day, 0) < (12 if day == days[-1] else 3)

    remaining = [day for day in reversed(days) if can_retry(day)]

    def fetch(day: date) -> T | None:
        with suppress(*_ERRORS):
            return load(day)
        return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        batch = remaining[:_HISTORY_BATCH]
        for day, item in zip(batch, pool.map(fetch, batch), strict=True):
            if item is None:
                attempts[day] = attempts.get(day, 0) + 1
            else:
                cached[day] = item
    return not any(map(can_retry, days))


def _stock_rows(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    listings: tuple[EquityListing, ...],
    equity: dict[date, EquityMarketSession],
    *,
    week_closed: bool = False,
) -> None:
    day = state.trade_date
    namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    if not state.equity_done:
        state.stock_eligible = sum(
            is_sh_sz_a_stock(row.symbol)
            and row.listed_on <= day
            and (row.delisted_on is None or day < row.delisted_on)
            for row in listings
        )
        state.equity_done = _fetch_days(
            days[1:],
            equity,
            state.equity_attempts,
            lambda stamp: read_equity_session(namespace, stamp, source.provider(), listings),
        )
    names = {row.symbol: row.name or row.symbol for row in listings}

    def target(symbol: str) -> _Target:
        return _Target(symbol=symbol, name=names.get(symbol, symbol), scope="stock", target="stock")

    if state.equity_done and not state.stock_done:
        _scan_stock_prices(state, source, days, equity, target)
    if state.stock_done and not (state.stock_missing_session or state.stock_weekly_pullback_done):
        _scan_weekly_pullbacks(state, source, days, equity, target, week_closed=week_closed)

    limit_days = days[-(LIMIT_LOOKBACK + 1) :]
    available_days = tuple(stamp for stamp in limit_days if stamp in equity)
    if not state.limits_done and available_days:
        limits = read_cached_sentiment_sessions(source, available_days)
        exhausted = _fetch_days(
            available_days,
            limits,
            state.limit_attempts,
            lambda stamp: read_or_load_sentiment_session(source, equity[stamp]),
        )
        state.limit_days = len(limits)
        state.limits_done = exhausted and (
            len(available_days) == len(limit_days) or state.equity_done
        )
        if current := limits.get(day):
            _limit_rows(state, limit_days, limits, current, target)
    elif state.equity_done and not available_days:
        state.limits_done = True


def _scan_stock_prices(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    target: Callable[[str], _Target],
) -> None:
    if state.trade_date not in equity:
        state.stock_done = True
        state.stock_missing_session = True
        return
    daily = _read_dataset(source, state.trade_date, "daily", stock_session_quotes)
    if daily.status in {"empty", "unavailable"} and state.stock_quote_attempts < 3:
        state.stock_quote_attempts += 1
        return
    fields = ("open", "high", "low", "close", "previous_close")
    bars = {
        symbol: AnomalyBar(*(row[field] for field in fields))
        for symbol, row in daily.rows.items()
        if is_sh_sz_a_stock(symbol) and all(field in row for field in fields)
    }
    amounts = [
        {
            symbol: value
            for symbol, value in (equity[day].amounts_cny or {}).items()
            if is_sh_sz_a_stock(symbol)
        }
        if day in equity
        else {}
        for day in days[-(AMOUNT_WINDOW + 2) :]
    ]
    returns = [
        {symbol: value for symbol, value in equity[day].returns.items() if is_sh_sz_a_stock(symbol)}
        if day in equity
        else {}
        for day in days[1:]
    ]
    volumes = [
        (equity[day].volumes_shares or {}) if day in equity else {}
        for day in days[-OPPORTUNITY_VOLUME_SESSIONS:]
    ]
    events = scan_equity_anomalies(returns, bars=bars, amounts=amounts, volumes=volumes)

    state.stock_done = True
    state.stock_box_breakout_analyzed = 0
    included = set(returns[-1])
    for count, session in enumerate(reversed(returns), 2):
        included.intersection_update(session)
        if count == UPTREND_CLOSES:
            state.stock_uptrend_analyzed = len(included)
        if count == EARLY_UPTREND_CLOSES:
            state.stock_early_uptrend_analyzed = len(included)
        if count == TURN_CLOSES:
            state.stock_turn_analyzed = len(included)
        if count == BOX_SESSIONS + 1:
            state.stock_box_breakout_analyzed = len(included)
        if count == MIN_PRICE_CLOSES:
            state.stock_analyzed = len(included)
            state.stock_session_analyzed = len(included & bars.keys())
        if count == VOLATILITY_CLOSES:
            state.stock_volatility_analyzed = len(included)
        if count == PRICE_CLOSES:
            state.stock_rounding_analyzed = len(included)
    state.stock_amount_analyzed = sum(
        amounts[-1][symbol] > 0
        and sum(stamp.get(symbol, 0) > 0 for stamp in amounts[-(AMOUNT_WINDOW + 1) : -1]) >= 16
        for symbol in returns[-1].keys() & amounts[-1].keys()
    )
    _append(
        state,
        [
            _date_opportunity(row, days)
            for symbol, found in events.items()
            for row in _event_rows(target(symbol), found)
        ],
    )
    state.stock_scanned_at = now_china()


def _read_volume_price_range(
    source: ManagedTushareSource, symbol: str, day: date,
) -> VolumePriceRange | None:
    start = volume_price_range_start(day)
    raw = _market_series(symbol, "stock", start, day, source)
    if raw.status != "ok" or not raw.rows or raw.rows[-1].trade_date != day:
        raise ValueError("价格区间缺少可核验的日线。")
    adjusted = project_adjusted_market_series(
        raw, source, "forward_adjusted", day, listing_date=lambda *_: None, visible_start=start,
    )
    if adjusted.adjustment_status != "ok" or len(adjusted.rows) != len(raw.rows):
        raise ValueError("价格区间缺少可核验的复权因子。")
    return measure_volume_price_range(
        adjusted.rows[-1].close, [row.close for row in adjusted.rows[:-1]],
    )


def _collect_stock_volume(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: Mapping[date, EquityMarketSession] | None = None,
    *,
    load_missing_limits: bool = False,
) -> bool:
    saved = state.stock_volume_scan
    augment_ranking = saved is not None and saved.qualifying_industries is None
    if saved is not None and not augment_ranking:
        return False
    if not augment_ranking and (not state.limits_done or state.stock_missing_session):
        return False
    recent_days = days[-(VOLUME_WINDOW + 1) :]
    if equity is None or any(day not in equity for day in recent_days):
        equity = read_cached_equity_sessions(source, recent_days)
    volumes = [equity[day].volumes_shares or {} for day in recent_days if day in equity]
    if len(volumes) != VOLUME_WINDOW + 1 or not all(volumes):
        return False
    day = state.trade_date
    directory = read_industry_directory(source, day)
    if directory.status != "ok" or directory.as_of != day:
        directory, _ = refresh_industry_directories(source, day, day, shenwan_catalog(source))
    if directory.status != "ok" or directory.as_of != day:
        return False
    if not directory.level_two:
        return False

    def sh_sz_members(level: Literal[1, 2]) -> dict[str, set[str]]:
        return {
            code: stocks for code, symbols in directory_members(directory, level=level).items()
            if (stocks := {symbol for symbol in symbols if is_sh_sz_a_stock(symbol)})
        }

    members = sh_sz_members(VOLUME_INDUSTRY_LEVEL)
    ranked = rank_industry_volume(volumes, members, require_full_coverage=False)
    if not ranked:
        return False
    industries = [
        (
            volume.qualifies,
            MarketVolumeIndustryRead(
                code=code, name=directory.level_two[code].name,
                level=VOLUME_INDUSTRY_LEVEL, **asdict(volume),
            ),
        )
        for code, volume in ranked
    ]
    _, leader = industries[0]
    qualifying_industries = tuple(row for eligible, row in industries if eligible)
    if saved is not None and augment_ranking:
        # 补榜单时先核对已归档的行业证据，保留当时的个股判定。
        if saved.leader != leader:
            return False
        state.stock_volume_scan = saved.model_copy(
            update={"qualifying_industries": qualifying_industries},
        )
        return True
    limit_days = recent_days[-(VOLUME_LIMIT_WINDOW + 1):]
    limits = read_cached_sentiment_sessions(source, limit_days)
    if load_missing_limits:
        for stamp in limit_days:
            if stamp not in limits:
                limits[stamp] = read_or_load_sentiment_session(source, equity[stamp])
    if any(day not in limits for day in limit_days):
        return False
    warning_codes = read_sentiment_warning_codes(source, limits[day])
    if warning_codes is None:
        return False
    valuation = _read_dataset(source, day, "daily-basic", stock_session_indicators)
    if valuation.status != "ok":
        return False
    quotes = _read_dataset(source, day, "daily", stock_session_quotes)
    if quotes.status != "ok":
        return False
    session_prices = {
        symbol: (opening, closing)
        for symbol, fields in quotes.rows.items()
        if (opening := fields.get("open")) is not None
        and (closing := fields.get("close")) is not None
    }
    float_market_caps = {
        symbol: cap for symbol, fields in valuation.rows.items()
        if (cap := fields.get("circ_mv")) is not None
    }
    closing_limits = [
        {symbol: quote.sealed for symbol, quote in limits[stamp].quotes.items()
         if is_sh_sz_a_stock(symbol)}
        for stamp in limit_days
    ]
    analyzed, events = scan_equity_volume_spikes(
        equity[day].returns, volumes, closing_limits[-1], prior_close_limit_up=closing_limits[:-1],
        risk_warning_symbols=warning_codes, float_market_cap_cny=float_market_caps,
        session_prices=session_prices,
    )
    primary_industries = {
        code: MarketVolumeIndustryRead(code=code, name=directory.level_one[code], **asdict(volume))
        for code, volume in measure_industry_volume(volumes, sh_sz_members(1)).items()
    }
    rows = []
    for industry in qualifying_industries:
        for symbol in sorted(members[industry.code].intersection(events)):
            stock = directory.stocks[symbol]
            target = _Target(
                symbol=symbol, name=stock.name, scope="stock", target="stock",
            )
            row, = _event_rows(target, (events[symbol],))
            row.volume_industry_level_two = industry
            row.volume_industry = (
                primary_industries.get(stock.level_one) if stock.level_one is not None else None
            )
            row.volume_stock = MarketVolumeStockRead(float_market_cap_cny=float_market_caps[symbol])
            rows.append(row)
    state.items = [row for row in state.items if row.code != "volume_spike_ma5"] + rows
    state.stock_volume_analyzed = analyzed
    state.stock_volume_industries_ready = True
    state.stock_volume_price_attempts = 0
    state.stock_volume_price_pending = tuple(row.symbol for row in rows)
    state.stock_volume_scan = MarketVolumeIndustryScanRead(
        status="ready" if qualifying_industries else "below_threshold", leader=leader,
        qualifying_industries=qualifying_industries, price_history_unavailable=len(rows),
    )
    return True


def _volume_trigger_key(source: ManagedTushareSource, day: date) -> str:
    return f"{_state_key(source, day)}:volume-triggers"


def _volume_trigger_symbols(state: _Scan) -> frozenset[str]:
    return frozenset(row.symbol for row in state.items if row.code == "volume_spike_ma5")


def _read_prior_volume_triggers(
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: Mapping[date, EquityMarketSession] | None,
) -> list[frozenset[str]] | None:
    required = VOLUME_FIRST_SIGNAL_LOOKBACK + VOLUME_WINDOW + 1
    if len(days) < required:
        return None
    history = days[-required:-1]
    triggers = []
    # 冷启动时一次读取完整回看区间，常规扫描复用已保存的每日基础触发。
    replay_equity = None
    for index, day in enumerate(history[VOLUME_WINDOW:], start=VOLUME_WINDOW):
        key = _volume_trigger_key(source, day)
        symbols = _read_cache(key, _VOLUME_TRIGGER_SYMBOLS)
        if symbols is None:
            if replay_equity is None:
                replay_equity = equity
                if replay_equity is None or not set(history) <= replay_equity.keys():
                    replay_equity = read_cached_equity_sessions(source, history)
            state = _Scan(trade_date=day, updated_at=now_china(), limits_done=True)
            window = history[index - VOLUME_WINDOW:index + 1]
            if not _collect_stock_volume(
                state, source, window, replay_equity, load_missing_limits=True,
            ):
                return None
            symbols = _volume_trigger_symbols(state)
            _write_cache(key, _VOLUME_TRIGGER_SYMBOLS.dump_json(symbols), _RETAIN_SECONDS)
        triggers.append(symbols)
    return triggers


def _refresh_stock_volume(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: Mapping[date, EquityMarketSession] | None = None,
) -> bool:
    if state.stock_volume_scan is not None:
        return _collect_stock_volume(state, source, days, equity)
    draft = state.model_copy()
    if not _collect_stock_volume(draft, source, days, equity):
        return False
    symbols = _volume_trigger_symbols(draft)
    # 回看使用基础触发，避免因今天没有展示重复信号而漏掉明天的重复。
    _write_cache(
        _volume_trigger_key(source, state.trade_date),
        _VOLUME_TRIGGER_SYMBOLS.dump_json(symbols),
        _RETAIN_SECONDS,
    )
    if symbols:
        prior = _read_prior_volume_triggers(source, days, equity)
        if prior is None:
            return False
        first = first_volume_spike_symbols(symbols, prior)
        draft.items = [
            row for row in draft.items if row.code != "volume_spike_ma5" or row.symbol in first
        ]
        draft.stock_volume_price_pending = tuple(
            symbol for symbol in draft.stock_volume_price_pending if symbol in first
        )
        if (scan := draft.stock_volume_scan) is not None:
            scan.price_history_unavailable = len(draft.stock_volume_price_pending)
    state.items = draft.items
    state.stock_volume_analyzed = draft.stock_volume_analyzed
    state.stock_volume_industries_ready = draft.stock_volume_industries_ready
    state.stock_volume_scan = draft.stock_volume_scan
    state.stock_volume_price_attempts = draft.stock_volume_price_attempts
    state.stock_volume_price_pending = draft.stock_volume_price_pending
    return True


def _refresh_stock_volume_prices(state: _Scan, source: ManagedTushareSource) -> bool:
    scan = state.stock_volume_scan
    if (
        scan is None
        or not state.stock_volume_price_pending
        or state.stock_volume_price_attempts >= _VOLUME_PRICE_ATTEMPTS
    ):
        return False
    pending = set(state.stock_volume_price_pending)
    rows = [row for row in state.items if row.code == "volume_spike_ma5" and row.symbol in pending]

    def read_range(symbol: str) -> tuple[VolumePriceRange | None, bool]:
        try:
            return _read_volume_price_range(source, symbol, state.trade_date), True
        except _ERRORS:
            return None, False

    unavailable = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = pool.map(read_range, (row.symbol for row in rows))
        for row, (price_range, verified) in zip(rows, results, strict=True):
            if verified:
                row.volume_price_range = price_range
            else:
                unavailable.append(row.symbol)
    state.stock_volume_price_attempts += 1
    state.stock_volume_price_pending = tuple(unavailable)
    scan.price_history_unavailable = len(unavailable)
    return True


def _publish_stock_volume(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    key: str,
    equity: Mapping[date, EquityMarketSession] | None = None,
) -> None:
    # 先发布量价规则的命中清单，区间证据回补时不改动入选范围。
    if _refresh_stock_volume(state, source, days, equity):
        _write_cache(key, _STATE.dump_json(state), _RETAIN_SECONDS)
    if _refresh_stock_volume_prices(state, source):
        _write_cache(key, _STATE.dump_json(state), _RETAIN_SECONDS)


def _scan_weekly_pullbacks(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    target: Callable[[str], _Target],
    *,
    week_closed: bool,
) -> None:
    window = weekly_pullback_window(days, week_closed=week_closed)
    if window is None:
        state.stock_weekly_pullback_done = True
        return
    history = days[-(window.required_closes - 1) :]
    if any(day not in equity for day in history):
        state.stock_weekly_pullback_analyzed = 0
        state.stock_weekly_pullback_done = True
        return

    estimates = _read_dataset(source, state.trade_date, "daily-basic", stock_session_indicators)
    state.stock_weekly_pullback_valuation_status = estimates.status
    if estimates.status != "ok":
        state.stock_weekly_pullback_done = estimates.status == "permission"
        return

    pe_ttm = {
        symbol: pe
        for symbol, row in estimates.rows.items()
        if is_sh_sz_a_stock(symbol) and (pe := row.get("pe_ttm")) is not None
    }
    if not pe_ttm:
        state.stock_weekly_pullback_valuation_status = "empty"
        return

    returns = [equity[day].returns for day in history]
    covered = set(pe_ttm).intersection(*returns)
    events = scan_weekly_pullback_anomalies(returns, window, pe_ttm)
    _append(
        state,
        [
            _date_opportunity(row, days)
            for symbol, event in events.items()
            for row in _event_rows(target(symbol), (event,))
        ],
    )
    state.stock_weekly_pullback_analyzed = len(covered)
    state.stock_weekly_pullback_done = True


def _date_opportunity(row: MarketAnomalyRead, days: tuple[date, ...]) -> MarketAnomalyRead:
    if row.rebound is not None:
        return row.model_copy(update={
            "rebound_date": days[-row.rebound.age],
            "rebound_low_date": days[-row.rebound.low_sessions_ago - 1],
        })
    if row.box_breakout is not None:
        age = row.box_breakout.age
        return row.model_copy(update={
            "breakout_date": days[-age],
            "box_from": days[-age - BOX_SESSIONS],
            "box_to": days[-age - 1],
        })
    if row.code == "early_steady_uptrend":
        return row.model_copy(update={"uptrend_started_on": days[-row.window]})
    if row.weekly_pullback is not None:
        return row.model_copy(update={
            "weekly_touch_date": days[-1 - row.weekly_pullback.touch_sessions_ago],
        })
    return row


def _fill_uptrend_context(
    state: _Scan, days: tuple[date, ...], equity: dict[date, EquityMarketSession]
) -> None:
    candidates = [
        row
        for row in state.items
        if row.scope == "stock" and row.code in _UPTREND_CODES and row.window > 0
    ]
    if candidates:
        sessions = [
            {
                symbol: value
                for symbol, value in equity[day].returns.items()
                if is_sh_sz_a_stock(symbol)
            }
            if day in equity
            else {}
            for day in days[1:][-UPTREND_REFERENCE_LOW_SESSIONS:]
        ]
        metrics = measure_uptrend_contexts(
            sessions, ((row.symbol, row.window) for row in candidates)
        )
        for row in candidates:
            result = metrics[row.symbol, row.window]
            if (
                row.move is not None
                and result.benchmark_return is not None
                and result.excess_return is not None
                and not isclose(
                    row.move, result.benchmark_return + result.excess_return, abs_tol=1e-9
                )
            ):
                continue
            row.uptrend_context = MarketUptrendContextRead(
                low_date=days[-1 - result.low_sessions_ago]
                if result.low_sessions_ago is not None
                else None,
                gain_since_low=result.gain_since_low,
                benchmark_return=result.benchmark_return,
                excess_return=result.excess_return,
            )
    state.stock_uptrend_context_ready = True


def _limit_rows(
    state: _Scan,
    dates: tuple[date, ...],
    limits: dict[date, SentimentSession],
    current: SentimentSession,
    target: Callable[[str], _Target],
) -> None:
    quotes = {symbol: row for symbol, row in current.quotes.items() if is_sh_sz_a_stock(symbol)}
    state.limit_eligible = len(quotes) + sum(is_sh_sz_a_stock(symbol) for symbol in current.unknown)
    prior = [limits[day].quotes if day in limits else {} for day in dates[:-1]]
    state.limit_analyzed = sum(all(symbol in session for session in prior) for symbol in quotes)
    found = []
    for symbol, quote in quotes.items():
        for up, hit, attr in (
            (True, quote.sealed, "sealed"),
            (False, quote.limit_down, "limit_down"),
        ):
            if not hit:
                continue
            history = [
                getattr(session[symbol], attr) if symbol in session else None for session in prior
            ]
            event = first_limit_anomaly(hit, history, up=up, move=quote.close_return)
            if event is not None:
                found.extend(_event_rows(target(symbol), (event,)))
            if len(history) >= 3 and history[-3:] == [False, True, True]:
                moves = [prior_day[symbol].close_return for prior_day in prior[-2:]]
                streak = limit_streak_anomaly(
                    [*history[-3:], hit], [*moves, quote.close_return], up=up
                )
                if streak is not None:
                    found.extend(_event_rows(target(symbol), (streak,)))
    _append(state, found)


def _fill_catalog(source: ManagedTushareSource, state: _Scan) -> None:
    if state.catalog_complete:
        return
    targets = {
        row.symbol: _Target(symbol=row.symbol, name=row.name, scope="market", target="index")
        for row in BROAD_BENCHMARKS
    }
    targets["CN-A-EW"] = _Target(
        symbol="CN-A-EW",
        name="全市场等权指数",
        scope="market",
        target="equal-weight",
        calculated=True,
    )
    industries_complete = False
    with suppress(*_ERRORS):
        level_one = shenwan_catalog(source)
        level_two = read_shenwan_level_two(source)
        for symbol, name in level_one.items():
            targets[symbol] = _Target(symbol=symbol, name=name, scope="industry", target="industry")
        for child in level_two:
            targets[child.code] = _Target(
                symbol=child.code,
                name=child.name,
                scope="industry",
                target="industry",
                calculated=not child.index_published,
            )
        industries_complete = bool(level_one and level_two)
    themes, themes_complete = read_theme_index_catalog(source, state.trade_date)
    for symbol, name in themes.items():
        targets.setdefault(symbol, _Target(symbol=symbol, name=name, scope="theme", target="theme"))
    state.catalog = state.catalog | targets
    state.catalog_complete = industries_complete and themes_complete


def _published_board(
    source: ManagedTushareSource,
    target: _Target,
    days: tuple[date, ...],
    *,
    benchmark: tuple[float | None, ...] = (),
    breadth: IndexBreadth | None = None,
) -> tuple[bool, list[MarketAnomalyRead]]:
    series = (
        _wind_series(days[0], days[-1])
        if target.symbol == "881001.WI"
        else _market_series(target.symbol, "index", days[0], days[-1], source)
    )
    indexed = {bar.trade_date: bar for bar in series.rows}
    if days[-1] not in indexed:
        return False, []
    complete = all(day in indexed for day in days[-INDEX_MIN_CLOSES:])
    current = indexed[days[-1]]
    previous_close = current.previous_close
    bar = (
        AnomalyBar(current.open, current.high, current.low, current.close, previous_close)
        if previous_close is not None
        else None
    )
    return complete, _event_rows(
        target,
        scan_index_anomalies(
            [indexed[day].close if day in indexed else float("nan") for day in days],
            bar=bar,
            amounts=[indexed[day].amount if day in indexed else None for day in days],
            benchmark=benchmark,
            breadth=breadth,
        ),
    )


def _member_breadth(
    session: EquityMarketSession | None,
    members: set[str] | frozenset[str],
) -> IndexBreadth | None:
    if session is None:
        return None
    return measure_index_breadth(
        (session.returns[symbol] for symbol in members.intersection(session.returns)), len(members)
    )


def _calculated_board(
    target: _Target,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    members: frozenset[str] | None,
    *,
    benchmark: tuple[float | None, ...] = (),
) -> tuple[bool, list[MarketAnomalyRead]]:
    if target.target == "equal-weight":
        if any(day not in equity for day in days[1:]):
            return False, []
        points = chain_equal_weight(equity[day].equal_weight() for day in days[1:])
        closes = [points[0].previous_close, *(row.close for row in points)]
        breadth = measure_index_breadth(equity[days[-1]].returns.values(), points[-1].constituents)
        benchmark = ()
    else:
        if not members:
            return False, []
        market = project_board_index(days, equity, members, days[-1], "equal")
        if market.status != "ok" or market.trade_date != days[-1] or market.base_level is None:
            return False, []
        closes = [market.base_level, *(row.close for row in market.rows)]
        breadth = _member_breadth(equity.get(days[-1]), members)
    return True, _event_rows(
        target,
        scan_index_anomalies(closes, benchmark=benchmark, breadth=breadth),
    )


def _board_rows(
    state: _Scan,
    source: ManagedTushareSource,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    benchmark: tuple[float | None, ...],
) -> None:
    _fill_catalog(source, state)
    excluded = beijing_only_boards(source, state.trade_date) | {
        code for code in state.catalog if is_beijing_exchange_index(code)
    }
    _exclude_boards(state, excluded)
    catalog = state.catalog
    reference_ready = state.equity_done or all(x is not None for x in benchmark)
    pending = [
        code
        for code, target in catalog.items()
        if reference_ready and code not in state.boards and not target.calculated
    ]
    directory = None
    if pending:
        pending.sort(key=lambda code: state.board_attempts.get(code, 0))

        batch = pending[:_BATCH]
        day = state.trade_date
        session = equity.get(day)
        if session is None and any(catalog[code].scope != "market" for code in batch):
            session = read_cached_equity_sessions(source, (day,)).get(day)
        published_members: dict[str, set[str]] = {}
        if session is not None and any(catalog[code].scope == "industry" for code in batch):
            directory = read_industry_directory(source, day)
            if directory.status == "ok" and directory.as_of == day:
                published_members.update(directory_members(directory, level=1))
                published_members.update(directory_members(directory, level=2))
        if session is not None:
            themes = tuple(code for code in batch if catalog[code].scope == "theme")
            if themes:
                for code, observation in read_theme_observations(source, day, themes).items():
                    stamp = observation.membership_date
                    if stamp is not None and day - timedelta(days=45) <= stamp <= day:
                        published_members[code] = observation.members

        def load(code: str) -> tuple[bool, list[MarketAnomalyRead]]:
            with suppress(*_ERRORS):
                return _published_board(
                    source,
                    catalog[code],
                    days,
                    benchmark=benchmark,
                    breadth=(
                        _member_breadth(session, published_members[code])
                        if code in published_members
                        else None
                    ),
                )
            return False, []

        rows = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for code, (ready, found) in zip(batch, pool.map(load, batch), strict=True):
                attempts = state.board_attempts.get(code, 0) + 1
                if ready or attempts >= 2:
                    state.boards[code] = ready
                state.board_attempts[code] = attempts
                rows.extend(found)
        _append(state, rows)
    if not state.equity_done:
        return
    calculated = [
        target for code, target in catalog.items() if target.calculated and code not in state.boards
    ]
    if not calculated:
        return
    directory = directory or read_industry_directory(source, state.trade_date)
    for target in calculated:
        if target.target == "industry" and (
            directory.status != "ok" or directory.as_of != state.trade_date
        ):
            continue
        members = (
            frozenset(
                code for code, row in directory.stocks.items() if row.level_two == target.symbol
            )
            if target.target == "industry"
            else None
        )
        ready, found = _calculated_board(target, days, equity, members, benchmark=benchmark)
        state.boards[target.symbol] = ready
        _append(state, found)


def _custom_rows(
    source: ManagedTushareSource,
    day: date,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
    benchmark: tuple[float | None, ...],
) -> None:
    with SessionLocal() as db:
        groups = db.scalars(
            select(Watchlist)
            .where(Watchlist.strategy_code.is_(None))
            .options(selectinload(Watchlist.items))
        ).all()
        work = [
            (
                group.user_id,
                group.id,
                group.name,
                frozenset(
                    symbol for item in group.items if (symbol := watchlist_stock_symbol(item))
                ),
            )
            for group in groups
            if not group.is_default
        ]

    by_owner: dict[str, _Custom] = {}
    for user_id, symbol, name, members in work:
        if has_only_beijing_stocks(members):
            continue
        account = by_owner.setdefault(user_id, _Custom(coverage=MarketAnomalyCoverage(), items=[]))
        target = _Target(symbol=symbol, name=name, scope="custom", target="stock-group")
        ready, rows = _calculated_board(target, days, equity, members, benchmark=benchmark)
        account.coverage.eligible += 1
        account.coverage.analyzed += ready
        account.items.extend(rows)
    for user_id, account in by_owner.items():
        _write_cache(
            f"{_state_key(source, day)}:user:{user_id}", _CUSTOM.dump_json(account), _RETAIN_SECONDS
        )


def _stock_price_days(calendar: tuple[date, ...], *, week_closed: bool) -> tuple[date, ...]:
    window = weekly_pullback_window(
        calendar[-_STOCK_HISTORY_SESSIONS:], week_closed=week_closed,
    )
    return calendar[-max(PRICE_CLOSES, window.required_closes if window else 0):]


def refresh_market_anomalies() -> None:
    now = now_china()
    source = enabled_tushare_source()
    if source is None or now.hour < 17:
        return
    with suppress(*_ERRORS):
        today = now.date()
        friday = today + timedelta(days=max(0, 4 - today.weekday()))
        schedule = read_market_calendar(
            source, today - timedelta(days=_STOCK_CALENDAR_DAYS), friday,
        )
        calendar = tuple(day for day in schedule if day <= today)
        if not calendar or calendar[-1] != today or len(calendar) < PRICE_CLOSES:
            return
        week_closed = schedule[-1] == today
        days = _stock_price_days(calendar, week_closed=week_closed)
        _refresh_session(source, now, days, week_closed=week_closed)
        _refresh_stock_history(source, now, calendar)


def _refresh_stock_history(
    source: ManagedTushareSource,
    now: datetime,
    calendar: tuple[date, ...],
) -> None:
    key = f"{_key(source)}:sh-sz-history:v2"
    checked = _read_cache(key, _DATES) or []
    saved = _read_cache(f"{_key(source)}:days", _DATES) or []
    done, saved_days = set(checked), set(saved)
    for index in range(len(calendar) - 2, PRICE_CLOSES - 2, -1):
        day = calendar[index]
        if day not in saved_days or day in done:
            continue
        week_closed = day.isocalendar()[:2] != calendar[index + 1].isocalendar()[:2]
        days = _stock_price_days(calendar[: index + 1], week_closed=week_closed)
        if _refresh_session(
            source,
            now,
            days,
            stocks_only=True,
            week_closed=week_closed,
        ):
            _write_cache(
                key, _DATES.dump_json(sorted((done | {day}) & saved_days)), _RETAIN_SECONDS
            )
        break


def _index_reference_returns(
    source: ManagedTushareSource,
    state: _Scan,
    days: tuple[date, ...],
    equity: dict[date, EquityMarketSession],
) -> tuple[float | None, ...]:
    if not state.board_market_returns:
        history = read_equal_history(source.key)
        if history is not None:
            requested = set(days[1:])
            state.board_market_returns.update(
                (sample.trade_date, sample.return_ratio)
                for sample in history.samples
                if sample.trade_date in requested
            )
    for day in days[1:]:
        if (
            day not in state.board_market_returns
            and (session := equity.get(day))
            and session.returns
        ):
            state.board_market_returns[day] = session.equal_weight().return_ratio
    return tuple(state.board_market_returns.get(day) for day in days[1:])


def _refresh_session(
    source: ManagedTushareSource,
    now: datetime,
    days: tuple[date, ...],
    *,
    stocks_only: bool = False,
    week_closed: bool = False,
) -> bool:
    day = days[-1]
    key = _state_key(source, day)
    with refresh_lock(key, timeout=600, wait=0, allow_uncached=False) as acquired:
        if not acquired:
            return False
        saved = _read_cache(key, _STATE)
        if stocks_only and saved is None:
            return True
        state = (saved or _Scan(trade_date=day, updated_at=now)).with_sh_sz_stocks()
        if state.stock_missing_session and day in read_cached_equity_sessions(source, (day,)):
            # 收盘样本稍后进入受管缓存时，恢复当日个股和限价扫描。
            state.stock_missing_session = False
            state.stock_done = False
            state.limits_done = False
        needs_weekly = not (state.stock_weekly_pullback_done or state.stock_missing_session)
        completed = (
            state.stock_done
            and state.limits_done
            and not needs_weekly
            and (
                stocks_only
                or (
                    state.catalog_complete
                    and state.custom_done
                    and len(state.boards) == len(state.catalog)
                )
            )
        )
        if completed and (state.stock_uptrend_context_ready or state.stock_missing_session):
            with suppress(*_ERRORS):
                _publish_stock_volume(state, source, days, key)
            return True
        dates_key = f"{_key(source)}:days"
        recent = _read_cache(dates_key, _DATES) or []
        if day not in recent:
            _write_cache(key, _STATE.dump_json(state), _RETAIN_SECONDS)
            _write_cache(
                dates_key,
                _DATES.dump_json(sorted(set(recent) | {day}, reverse=True)[:45]),
                _RETAIN_SECONDS,
            )
        needs_equity = (
            not state.stock_done
            or needs_weekly
            or not state.stock_uptrend_context_ready
            or not state.limits_done
            or not state.custom_done
            or any(
                target.calculated and code not in state.boards
                for code, target in state.catalog.items()
            )
        )
        history = days[1:][-UPTREND_REFERENCE_LOW_SESSIONS:] if completed else days[1:]
        equity = read_cached_equity_sessions(source, history) if needs_equity else {}
        if not state.stock_done or not state.limits_done or needs_weekly:
            with suppress(*_ERRORS):
                _stock_rows(
                    state, source, days, read_market_listings(source), equity,
                    week_closed=week_closed,
                )
        if (
            state.stock_done
            and not state.stock_missing_session
            and not state.stock_uptrend_context_ready
        ):
            _fill_uptrend_context(state, days, equity)
        with suppress(*_ERRORS):
            _publish_stock_volume(state, source, days, key, equity)
        if not stocks_only and not completed:
            board_days = days[-PRICE_CLOSES:]
            benchmark = _index_reference_returns(source, state, board_days, equity)
            with suppress(*_ERRORS):
                _board_rows(state, source, board_days, equity, benchmark)
            if state.equity_done and not state.custom_done:
                _custom_rows(source, day, board_days, equity, benchmark)
                state.custom_done = True
        if not completed:
            state.updated_at = now_china()
        _write_cache(key, _STATE.dump_json(state), _RETAIN_SECONDS)
        return (
            state.stock_done
            and state.limits_done
            and (state.stock_weekly_pullback_done or state.stock_missing_session)
        )
