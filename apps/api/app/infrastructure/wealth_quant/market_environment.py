"""装配同一交易日的市场监测证据，独立缓存分类和研究路由。"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict
from datetime import date, timedelta
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter, ValidationError
from redis.exceptions import RedisError
from redis.lock import Lock

from app.core.time import now_china
from app.infrastructure.wealth_quant.market_activity import (
    _activity_dates,
    read_market_activity,
    refresh_market_activity,
)
from app.infrastructure.wealth_quant.market_breadth import (
    market_data_cutoff,
    read_equal_history,
    read_market_breadth,
    refresh_market_breadth,
)
from app.infrastructure.wealth_quant.market_cache import _cache, _read_cache, _write_cache
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _enabled_source,
    _market_series,
)
from app.infrastructure.wealth_quant.market_regime_v5 import project_regime
from app.infrastructure.wealth_quant.market_risk import (
    read_market_risk_for_source,
    refresh_market_risk,
)
from app.infrastructure.wealth_quant.market_sentiment import (
    read_market_sentiment,
    refresh_market_sentiment,
)
from app.infrastructure.wealth_quant.market_structure import (
    read_market_structure,
    refresh_market_structure,
)
from app.schemas.market_activity import IndustryActivityRead
from app.schemas.market_core_factors import MarketCoreFactorsRead
from app.schemas.market_environment import (
    MarketCode,
    MarketEnvironmentEvidenceRead,
    MarketEnvironmentIndustryRead,
    MarketEnvironmentRead,
    MarketEnvironmentStateRead,
    MarketResearchRouteRead,
    MarketTransitionRead,
)
from app.schemas.market_environment_examples import MarketEnvironmentExampleRead
from app.schemas.market_opportunity import MarketOpportunitiesRead, MarketOpportunityFactor
from app.schemas.market_risk import MarketRiskPointRead
from app.schemas.market_structure import MarketStructureRead

if TYPE_CHECKING:
    from wealth_quant.features.market_environment import IndustryState
    from wealth_quant.features.market_environment_transition import MarketTransitionMemory
    from wealth_quant.features.market_opportunity import EventScenario, SimulationRisk
    from wealth_quant.features.market_sentiment import Phase

    from app.infrastructure.wealth_quant.market_monitor import _Source

_SCHEMA = TypeAdapter(MarketEnvironmentRead)
_BENCHMARK = "000985.CSI"
_CHECKPOINT_TTL = 366 * 86_400


def read_market_environment_simulation(
    market: MarketCode, sentiment: Phase, risk: SimulationRisk, event: EventScenario
) -> MarketOpportunitiesRead:
    from wealth_quant.features.market_opportunity import simulate_market_opportunities

    return MarketOpportunitiesRead.model_validate(
        simulate_market_opportunities(market, sentiment, risk, event)
    )


def read_market_environment_examples() -> list[MarketEnvironmentExampleRead]:
    from wealth_quant.features.market_environment_examples import market_environment_examples

    return [
        MarketEnvironmentExampleRead.model_validate(item) for item in market_environment_examples()
    ]


def _namespace(source: _Source) -> str:
    return f"{_SERIES_CACHE}:environment:v4:{source.key}"


def _cache_key(source: _Source, end: date) -> str:
    return f"{_namespace(source)}:v5:{end}"


def _checkpoint_key(source: _Source, day: date, *, v5: bool = False) -> str:
    return f"{_namespace(source)}:{'transition-v5' if v5 else 'transition'}:{day}"


def _previous_transition(
    source: _Source, prior_days: tuple[date, ...], *, v5: bool = False
) -> MarketTransitionMemory | None:
    from wealth_quant.features.market_environment_transition import MarketTransitionMemory

    if not prior_days:
        return None
    days = prior_days[-30:][::-1]
    values = cast(
        list[bytes | None], _cache().mget([_checkpoint_key(source, day, v5=v5) for day in days])
    )
    schema = TypeAdapter(MarketTransitionMemory)
    for day, content in zip(days, values, strict=True):
        if content is None:
            continue
        with suppress(ValidationError):
            result = schema.validate_json(content)
            if result.trade_date == day:
                return result
    return None


def _risk_point(
    source: _Source, end: date, target: date | None
) -> tuple[MarketRiskPointRead | None, bool]:
    risk, refresh = read_market_risk_for_source(source, end)
    point = (
        next((row for row in reversed(risk.rows) if row.trade_date == target), None)
        if target is not None and risk.target_date == target
        else None
    )
    return point, refresh


def _score_opportunities(
    state: MarketEnvironmentStateRead, metrics: dict[MarketOpportunityFactor, float | None]
) -> MarketEnvironmentStateRead:
    from wealth_quant.features.market_environment_engine import score_market_research_route

    scored_route, report = score_market_research_route(
        metrics,
        market=state.market,
        risk=state.risk,
        mode=state.route.mode,
        candidates=state.route.candidates,
        eligible=state.route.allowed,
    )
    route = MarketResearchRouteRead(
        mode=scored_route.mode,
        candidates=scored_route.candidates,
        allowed=scored_route.allowed,
        directives=scored_route.directives,
    )
    return state.model_copy(
        update={
            "route": route,
            "opportunities": MarketOpportunitiesRead.model_validate(report),
        }
    )


def _apply_live_risk(
    snapshot: MarketEnvironmentRead, source: _Source, end: date
) -> MarketEnvironmentRead:
    state = snapshot.state
    if state is None:
        return snapshot
    original = state
    point, _ = _risk_point(source, end, snapshot.trade_date)
    if point and point.status == "veto":
        route = state.route.model_copy(
            update={"mode": "blocked", "allowed": (), "directives": ("OBSERVE_ONLY",)}
        )
        transition = (
            state.transition.model_copy(update={"risk_override": True})
            if state.transition
            else None
        )
        state = state.model_copy(
            update={
                "risk": "veto",
                "route": route,
                "risk_triggers": point.triggers,
                "transition": transition,
            }
        )
    elif state.risk != "veto" and (point is None or point.status in ("insufficient", "review")):
        high = point is not None and point.status == "review"
        if high or state.risk != "unknown" or state.route.mode == "research":
            route = state.route.model_copy(
                update={
                    "mode": "review" if high else "pending",
                    "allowed": (),
                    "directives": ("OBSERVE_ONLY",),
                }
            )
            state = state.model_copy(
                update={
                    "risk": "high" if high else "unknown",
                    "route": route,
                    "risk_triggers": point.triggers if point else (),
                }
            )
    if state != original and state.opportunities:
        state = _score_opportunities(state, state.opportunities.metrics)
    regime = snapshot.regime_v5
    if regime and state.risk == "veto" and regime.market != "M6":
        regime = regime.model_copy(
            update={
                "market": "M6",
                "proposed": "M6",
                "transition": "risk_override",
                "candidate_days": 0,
                "labels": ("M6", *regime.labels),
            }
        )
    return snapshot.model_copy(update={"state": state, "regime_v5": regime})


def read_market_environment() -> tuple[MarketEnvironmentRead, bool]:
    """只读取当前批次，跨日快照不会继续开放策略路由。"""
    source = _enabled_source()
    if source is None:
        return MarketEnvironmentRead(status="unconfigured"), False
    end = market_data_cutoff()
    key = _cache_key(source, end)
    snapshot = _read_cache(key, _SCHEMA)
    try:
        fresh = bool(_cache().exists(f"{key}:fresh"))
        running = bool(_cache().exists(f"{_namespace(source)}:fill"))
    except RedisError:
        return MarketEnvironmentRead(status="unavailable"), False
    if snapshot and fresh:
        return _apply_live_risk(snapshot, source, end), False
    if snapshot and snapshot.state:
        state = snapshot.state
        if state.route.mode == "research":
            route = state.route.model_copy(
                update={"mode": "pending", "allowed": (), "directives": ("OBSERVE_ONLY",)}
            )
            state = state.model_copy(update={"route": route})
            if state.opportunities:
                state = _score_opportunities(state, state.opportunities.metrics)
        stale = snapshot.model_copy(update={"status": "loading", "state": state})
        return _apply_live_risk(stale, source, end), not running
    return MarketEnvironmentRead(status="loading"), not running


def refresh_market_environment(*, scheduled: bool = False) -> None:
    """分类先从缓存证据完成，再触发各监测模块自己的补齐机制。"""
    from wealth_quant.providers.tushare import TushareProviderError

    source = _enabled_source()
    if source is None:
        return
    end = market_data_cutoff()
    if scheduled and end != now_china().date():
        return
    key = _cache_key(source, end)
    lock = Lock(_cache(), f"{_namespace(source)}:fill", timeout=90, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(f"{key}:fresh"):
            return
        dates = _activity_dates(source, end)
        if scheduled and dates[-1:] != (end,):
            return
        snapshot, tasks, memory, v5_memory = _load_environment(source, end, dates)
        # 快照与检查点一并提交，避免并发读取看到两个批次的状态。
        with _cache().pipeline(transaction=True) as transaction:
            transaction.set(
                _checkpoint_key(source, memory.trade_date),
                TypeAdapter(type(memory)).dump_json(memory),
                ex=_CHECKPOINT_TTL,
            )
            transaction.set(
                _checkpoint_key(source, v5_memory.trade_date, v5=True),
                TypeAdapter(type(v5_memory)).dump_json(v5_memory),
                ex=_CHECKPOINT_TTL,
            )
            transaction.set(key, snapshot.model_dump_json(), ex=86_400)
            transaction.set(f"{key}:fresh", "1", ex=86_400 if snapshot.status == "ok" else 20)
            transaction.execute()
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        _write_cache(key, MarketEnvironmentRead(status="unavailable").model_dump_json(), 30)
        _write_cache(f"{key}:fresh", "1", 30)
        return
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()

    if tasks:
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda task: task(), tasks))


def _industry_evidence(
    structure: MarketStructureRead,
    amounts: IndustryActivityRead | None,
    days: tuple[date, ...],
    *,
    themes: bool = False,
) -> tuple[IndustryState, ...]:
    from wealth_quant.features.market_environment import IndustryState

    day = days[-1]
    if structure.trade_date != day:
        return ()
    shares = (
        {row.industry_code: row.share_change_5 for row in amounts.rows}
        if amounts
        and amounts.trade_date == day
        and len(days) >= 6
        and amounts.previous_date == days[-6]
        else {}
    )
    ranks_current = tuple(structure.rank_dates) == days[-10:]
    result = []
    group = structure.themes if themes else structure.industries
    for row in group.rows:
        if row.trade_date != day:
            continue
        strength = row.strengths.get(20)
        short = row.strengths.get(5)
        result.append(
            IndustryState(
                row.symbol,
                row.name,
                strength.absolute_return if strength else None,
                None,
                row.persistence.ratio if ranks_current else None,
                row.internals.above_ma20 if row.internals else None,
                slope20=row.slope20,
                amount_share_change5=shares.get(row.symbol),
                return5=short.absolute_return if short else None,
                breadth_change5=row.internals.above_ma20_change_5 if row.internals else None,
                advancing=row.internals.advance_ratio if row.internals else None,
                eligible=row.internals.advance_eligible if row.internals else 0,
                ranks=row.persistence.ranks if ranks_current else (),
            )
        )
    return tuple(result)


def _load_environment(
    source: _Source, end: date, dates: tuple[date, ...]
) -> tuple[
    MarketEnvironmentRead, list[Callable[[], None]], MarketTransitionMemory, MarketTransitionMemory
]:
    from wealth_quant.features.market_environment import (
        MODEL_VERSION,
        EnvironmentEvidence,
        benchmark_environment,
        equal_weight_environment,
    )
    from wealth_quant.features.market_environment_engine import evaluate_market_environment
    from wealth_quant.features.market_environment_transition import (
        TRANSITION_VERSION,
        MarketTransitionMemory,
    )
    from wealth_quant.features.market_regime_v5 import evaluate_regime_v5

    if not dates:
        raise ValueError("市场环境分类缺少交易日历。")
    target = dates[-1]
    benchmark = _market_series(_BENCHMARK, "index", end - timedelta(days=420), end, source)
    weighted = benchmark_environment(dates, {bar.trade_date: bar.close for bar in benchmark.rows})
    history = read_equal_history(source.key)
    equal_returns = (
        {sample.trade_date: sample.return_ratio for sample in history.samples} if history else {}
    )
    index = equal_weight_environment(dates, equal_returns)
    breadth, load_breadth = read_market_breadth()
    activity, load_activity = read_market_activity()
    structure, load_structure = read_market_structure()
    sentiment, load_sentiment = read_market_sentiment()
    risk, load_risk = read_market_risk_for_source(source, end)
    risk_by_day = {row.trade_date: row for row in risk.rows} if risk.target_date == target else {}
    danger = risk_by_day.get(target)

    broad_by_day = {row.trade_date: row for row in breadth.rows}
    volume_by_day = {row.trade_date: row for row in activity.rows}
    moods = {row.trade_date: row for row in sentiment.rows}
    broad = broad_by_day.get(target)
    volume = volume_by_day.get(target)
    mood = moods.get(target)
    new_lows = {
        row.trade_date: extremes.low_ratio
        for row in breadth.rows
        if (extremes := row.extremes.get(20)) is not None
    }
    premiums = {
        day: cohort
        for day, item in moods.items()
        if (counts := item.groups.get("all")) is not None
        and (cohort := counts.sealed_return) is not None
        and cohort.eligible >= 10
    }
    premium = premiums.get(target)
    counts_today = mood.groups.get("all") if mood else None
    b20 = broad.above_ma.get(20) if broad else None
    b60 = broad.above_ma.get(60) if broad else None
    extremes = broad.extremes.get(20) if broad else None
    evidence = EnvironmentEvidence(
        benchmark=index,
        breadth20=b20.ratio if b20 else None,
        breadth60=b60.ratio if b60 else None,
        advance_ratio5=broad.advance_ratio_5 if broad else None,
        breadth_change5=broad.breadth_change_20_5 if broad else None,
        high_low_balance20=extremes.balance if extremes else None,
        vr20=volume.vr20 if volume else None,
        industries=_industry_evidence(structure, activity.industry, dates),
        weighted=weighted,
        new_low_rates=tuple(new_lows.get(day) for day in dates[-20:]),
        activity_recent=tuple(
            (volume_by_day[day].vr20 if day in volume_by_day else None, equal_returns.get(day))
            for day in dates[-3:]
        ),
        premiums_recent=tuple(
            premiums[day].mean if day in premiums else None for day in dates[-3:]
        ),
        premium_positive=premium.positive_ratio if premium else None,
        touch_ratio=counts_today.touch_ratio if counts_today else None,
        sentiment=mood.phase.state if mood and mood.phase else None,
        risk=danger.status if danger else None,
        volatility20=danger.index.volatility20 if danger else None,
        volatility_baseline=danger.index.volatility_baseline if danger else None,
        drawdown60=danger.index.drawdowns.get(60) if danger else None,
        correlation20=danger.stocks.correlation20 if danger else None,
    )
    evaluated = evaluate_market_environment(
        evidence,
        trade_date=target,
        previous_trade_date=dates[-2] if len(dates) > 1 else None,
        previous=_previous_transition(source, dates[:-1]),
    )
    transition = evaluated.transition
    result = transition.environment
    prior_day = dates[-2] if len(dates) > 1 else None
    prior_risk = risk_by_day.get(prior_day) if prior_day else None
    prior_v5 = _previous_transition(source, dates[:-1], v5=True)
    if prior_risk is not None and prior_risk.status == "veto":
        prior_v5 = MarketTransitionMemory(prior_risk.trade_date, "M0", None, 0)
    regime, v5_memory = evaluate_regime_v5(
        evidence,
        result,
        trade_date=target,
        previous_trade_date=prior_day,
        previous=prior_v5,
    )
    snapshot = MarketEnvironmentRead(
        status="incomplete" if result.missing or not evaluated.factors.quality_passed else "ok",
        trade_date=target,
        model_version=MODEL_VERSION,
        engine_version=evaluated.version,
        regime_v5=project_regime(
            regime,
            evidence,
            broad,
            danger,
            {bar.trade_date: bar for bar in benchmark.rows},
            dates,
            themes=_industry_evidence(structure, None, dates, themes=True),
        ),
        state=MarketEnvironmentStateRead(
            market=result.market,
            long_term=result.long_term,
            swing=result.swing,
            sentiment=result.sentiment,
            risk=result.risk,
            reason=result.reason,
            missing=result.missing,
            matches=result.matches,
            route=MarketResearchRouteRead(
                mode=evaluated.route.mode,
                candidates=evaluated.route.candidates,
                allowed=evaluated.route.allowed,
                directives=evaluated.route.directives,
            ),
            risk_triggers=danger.triggers if danger else (),
            core_factors=MarketCoreFactorsRead.model_validate(evaluated.factors),
            opportunities=MarketOpportunitiesRead.model_validate(evaluated.opportunities),
            transition=MarketTransitionRead(
                version=TRANSITION_VERSION,
                daily=transition.daily,
                previous=transition.previous,
                candidate=transition.memory.candidate,
                candidate_days=transition.memory.candidate_days,
                confirmation_days=transition.confirmation_days,
                broad_exit_breadth20=transition.broad_exit_breadth20,
                broad_entry_breadth20=transition.broad_entry_breadth20,
                reason=transition.reason,
                risk_override=transition.risk_override,
            ),
            range_state=result.range_state,
            rebound_stage=result.rebound_stage,
            cross_check=result.cross_check,
            checks={code: checks for code, checks in result.checks.items()},
            evidence=MarketEnvironmentEvidenceRead(
                **asdict(index),
                breadth20=evidence.breadth20,
                breadth60=evidence.breadth60,
                advance_ratio5=evidence.advance_ratio5,
                breadth_change5=evidence.breadth_change5,
                high_low_balance20=evidence.high_low_balance20,
                vr20=evidence.vr20,
                rising_industry_ratio=result.rising_industry_ratio,
                covered_industries=result.covered_industries,
                weighted_slope20=weighted.slope20,
                weighted_slope60=weighted.slope60,
                low_change5=result.low_change5,
                sector_turnover=result.sector_turnover,
                premium=premium.mean if premium else None,
                premium_positive=evidence.premium_positive,
                repair_sectors=result.repair_sectors,
                leaders=tuple(
                    MarketEnvironmentIndustryRead.model_validate(row) for row in result.leaders
                ),
            ),
        ),
    )
    tasks = [
        task
        for task, required in (
            (refresh_market_breadth, load_breadth),
            (refresh_market_activity, load_activity),
            (refresh_market_structure, load_structure),
            (refresh_market_sentiment, load_sentiment),
            (refresh_market_risk, load_risk),
        )
        if required
    ]
    return snapshot, tasks, transition.memory, v5_memory
