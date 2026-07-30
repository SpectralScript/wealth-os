from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, selectinload

from app.application.trading_data import (
    SnapshotTradingDailyBar,
    TradingInstrumentReference,
    load_trading_daily_bars_from_snapshot,
    resolve_trading_dataset_reference,
)
from app.core.config import get_settings
from app.core.time import CHINA_TZ, now_china
from app.models import (
    Instrument,
    Market,
    Signal,
    Strategy,
    StrategyRun,
    StrategyVersion,
)
from app.strategies import MeanReversionStrategy, SimpleMomentumStrategy
from app.strategies.base import (
    SignalCandidate,
    StrategyEngine,
)

DEFAULT_PARAMETERS: dict[str, object] = {
    "lookback": 3,
    "threshold": "0.03",
    "expires_days": 5,
}


@dataclass(frozen=True)
class StrategyRunSummary:
    run_id: str
    status: str
    created_or_updated_signals: int


STRATEGY_REGISTRY: dict[str, StrategyEngine] = {
    SimpleMomentumStrategy.code: SimpleMomentumStrategy(),
    MeanReversionStrategy.code: MeanReversionStrategy(),
}


class StrategyVersionConflictError(ValueError):
    """同名策略版本已经冻结为不同内容。"""


def seed_default_strategies(db: Session) -> None:
    ensure_strategy(
        db,
        code="simple_momentum",
        name="简单动量",
        description="基于最近窗口收盘价涨跌幅生成买入或卖出信号。",
    )
    ensure_strategy(
        db,
        code="mean_reversion",
        name="均值反转",
        description="基于最新收盘价相对窗口均值的偏离生成信号。",
    )


def ensure_strategy(db: Session, *, code: str, name: str, description: str) -> Strategy:
    strategy = db.scalar(
        select(Strategy).where(
            Strategy.owner_user_id.is_(None),
            Strategy.code == code,
        )
    )
    if strategy is None:
        strategy = Strategy(
            code=code,
            name=name,
            description=description,
            is_active=True,
        )
        db.add(strategy)
        db.flush()
    else:
        strategy.name = name
        strategy.description = description

    strategy_version = db.scalar(
        select(StrategyVersion).where(
            StrategyVersion.strategy_id == strategy.id,
            StrategyVersion.version == "v1",
        )
    )
    if strategy_version is None:
        db.add(
            StrategyVersion(
                strategy=strategy,
                version="v1",
                parameters=dict(DEFAULT_PARAMETERS),
                language="builtin",
                runtime="signal_engine_v1",
                data_items=["cn_a_daily_bars"],
                description="默认参数快照。",
                is_active=True,
                lifecycle_status="active",
                health_status="healthy",
                health_policy_version="personal-strategy-health-v1",
                health_findings=[],
                health_checked_at=now_china(),
            )
        )
    else:
        strategy_version.language = strategy_version.language or "builtin"
        strategy_version.runtime = strategy_version.runtime or "signal_engine_v1"
        strategy_version.data_items = strategy_version.data_items or ["cn_a_daily_bars"]
        strategy_version.is_active = True
        strategy_version.lifecycle_status = "active"
        strategy_version.health_status = "healthy"
        strategy_version.health_policy_version = "personal-strategy-health-v1"
        strategy_version.health_findings = []
        strategy_version.health_checked_at = now_china()
    db.flush()
    return strategy


def save_python_strategy_version(
    db: Session,
    *,
    owner_user_id: str,
    code: str,
    name: str,
    description: str | None,
    version: str,
    source_code: str,
    parameters: dict[str, Any],
    data_items: list[str],
) -> Strategy:
    strategy = db.scalar(
        select(Strategy).where(
            Strategy.owner_user_id == owner_user_id,
            Strategy.code == code,
        )
    )
    if strategy is None:
        strategy = Strategy(
            owner_user_id=owner_user_id,
            code=code,
            name=name,
            description=description,
            is_active=True,
        )
        db.add(strategy)
        db.flush()
    else:
        strategy.name = name
        strategy.description = description
        strategy.is_active = True

    strategy_version = db.scalar(
        select(StrategyVersion).where(
            StrategyVersion.strategy_id == strategy.id,
            StrategyVersion.version == version,
        )
    )
    normalized_data_items = sorted(set(data_items))
    created_version = strategy_version is None
    if strategy_version is not None:
        same_content = (
            strategy_version.language == "python"
            and strategy_version.source_code == source_code
            and strategy_version.parameters == parameters
            and sorted(strategy_version.data_items) == normalized_data_items
        )
        if not same_content:
            raise StrategyVersionConflictError(
                "该策略版本已经冻结为不同源码、参数或数据依赖，请使用新的版本号。"
            )
    else:
        strategy_version = StrategyVersion(
            strategy=strategy,
            version=version,
            parameters=parameters,
            language="python",
            source_code=source_code,
            runtime="python_research_v1",
            data_items=normalized_data_items,
            description=f"{name} Python 源码版本。",
            is_active=True,
            lifecycle_status="active",
            health_status="blocked",
            health_policy_version="personal-strategy-health-v1",
            health_findings=[
                {
                    "code": "strategy_promotion_missing",
                    "severity": "blocking",
                    "message": "Python 策略版本尚未绑定正式晋级证据。",
                    "actual": "not_promoted",
                    "threshold": "promoted",
                }
            ],
            health_checked_at=now_china(),
        )
        db.add(strategy_version)

    if created_version:
        strategy.is_active = True
        changed_at = now_china()
        for existing_version in strategy.versions:
            if existing_version is strategy_version:
                continue
            existing_version.is_active = False
            if existing_version.lifecycle_status == "active":
                existing_version.lifecycle_status = "paused"
                existing_version.lifecycle_version += 1
                existing_version.lifecycle_reason = (
                    f"策略版本 {strategy_version.version} 已保存为当前研究版本。"
                )
                existing_version.lifecycle_updated_at = changed_at
                existing_version.lifecycle_updated_by_user_id = owner_user_id
                existing_version.health_status = "blocked"
                existing_version.health_policy_version = "personal-strategy-health-v1"
                existing_version.health_findings = [
                    {
                        "code": "strategy_superseded",
                        "severity": "blocking",
                        "message": existing_version.lifecycle_reason,
                        "actual": "paused",
                        "threshold": "active",
                    }
                ]
                existing_version.health_checked_at = changed_at
    db.flush()
    return strategy


def list_daily_bars_for_strategy(
    db: Session,
    *,
    market: str,
    symbol: str,
    limit: int,
) -> list[SnapshotTradingDailyBar]:
    instrument = db.scalar(
        select(Instrument)
        .join(Market, Market.id == Instrument.market_id)
        .options(selectinload(Instrument.market))
        .where(Market.code == market, Instrument.symbol == symbol)
    )
    if instrument is None:
        raise ValueError(f"策略标的缺少永久证券身份：{market}/{symbol}")
    as_of = now_china().date()
    reference = resolve_trading_dataset_reference(
        db,
        snapshot_id=None,
        as_of=as_of,
        symbols=[symbol],
    )
    if reference.snapshot_id is None or reference.query_start is None:
        raise ValueError("策略运行必须使用 production 日线 Release。")
    rows, _evidence = load_trading_daily_bars_from_snapshot(
        db,
        snapshot_id=reference.snapshot_id,
        instruments=[
            TradingInstrumentReference(
                instrument_id=instrument.id,
                market=market,
                symbol=symbol,
            )
        ],
        start_date=reference.query_start,
        end_date=as_of,
        settings=get_settings(),
    )
    return sorted(rows, key=lambda row: row.trade_date)[-limit:]


def run_strategy_version(
    db: Session,
    *,
    strategy_code: str,
    version: str,
    market: str,
    symbols: list[str],
) -> StrategyRunSummary:
    strategy_version = get_strategy_version(db, strategy_code=strategy_code, version=version)
    engine = STRATEGY_REGISTRY.get(strategy_code)
    if engine is None:
        raise ValueError(f"未知策略：{strategy_code}")

    lookback = parse_int_parameter(strategy_version.parameters, "lookback", default=3)
    expires_days = parse_int_parameter(strategy_version.parameters, "expires_days", default=5)
    started_at = now_china()
    run = StrategyRun(
        strategy_version=strategy_version,
        run_type="manual",
        status="running",
        universe={"market": market, "symbols": symbols},
        started_at=started_at,
    )
    db.add(run)
    db.flush()

    created_or_updated = 0
    signal_dates: list[date] = []
    try:
        for symbol in symbols:
            bars = list_daily_bars_for_strategy(
                db,
                market=market,
                symbol=symbol,
                limit=lookback,
            )
            candidates = engine.generate(bars=bars, parameters=strategy_version.parameters)
            for candidate in candidates:
                upsert_signal(
                    db,
                    run=run,
                    version=strategy_version,
                    candidate=candidate,
                    expires_days=expires_days,
                )
                created_or_updated += 1
                signal_dates.append(candidate.signal_date)

        run.status = "completed"
        run.finished_at = now_china()
        run.message = f"created_or_updated_signals={created_or_updated}"
        if signal_dates:
            run.start_date = min(signal_dates)
            run.end_date = max(signal_dates)
        db.flush()
        return StrategyRunSummary(
            run_id=run.id,
            status=run.status,
            created_or_updated_signals=created_or_updated,
        )
    except Exception as exc:
        run.status = "failed"
        run.finished_at = now_china()
        run.message = str(exc)
        db.flush()
        raise


def get_strategy_version(db: Session, *, strategy_code: str, version: str) -> StrategyVersion:
    strategy_version = db.scalar(
        select(StrategyVersion)
        .join(StrategyVersion.strategy)
        .where(
            Strategy.code == strategy_code,
            Strategy.owner_user_id.is_(None),
            StrategyVersion.version == version,
            Strategy.is_active.is_(True),
            StrategyVersion.is_active.is_(True),
        )
    )
    if strategy_version is None:
        raise ValueError(f"策略版本不存在：{strategy_code}@{version}")
    return strategy_version


def upsert_signal(
    db: Session,
    *,
    run: StrategyRun,
    version: StrategyVersion,
    candidate: SignalCandidate,
    expires_days: int,
) -> Signal:
    expires_at = datetime.combine(
        candidate.signal_date + timedelta(days=expires_days),
        time(hour=15),
        tzinfo=CHINA_TZ,
    )
    signal = db.scalar(
        select(Signal).where(
            Signal.strategy_version_id == version.id,
            Signal.market == candidate.market,
            Signal.symbol == candidate.symbol,
            Signal.signal_date == candidate.signal_date,
            Signal.signal_type == candidate.signal_type,
        )
    )
    if signal is None:
        signal = Signal(
            strategy_version=version,
            strategy_run=run,
            market=candidate.market,
            symbol=candidate.symbol,
            signal_date=candidate.signal_date,
            signal_type=candidate.signal_type,
            direction=candidate.direction,
            confidence=candidate.confidence,
            status="active",
            reason=candidate.reason,
            expires_at=expires_at,
            details=candidate.details,
        )
        db.add(signal)
        return signal

    signal.strategy_run = run
    signal.direction = candidate.direction
    signal.confidence = candidate.confidence
    signal.status = "active"
    signal.reason = candidate.reason
    signal.expires_at = expires_at
    signal.details = candidate.details
    return signal


def expire_old_signals(db: Session, *, as_of: datetime) -> int:
    signals = list(
        db.scalars(
            select(Signal).where(
                Signal.status == "active",
                Signal.expires_at.is_not(None),
                Signal.expires_at < as_of,
            )
        )
    )
    for signal in signals:
        signal.status = "expired"
    db.flush()
    return len(signals)


def list_signals(
    db: Session,
    *,
    filters: dict[str, Any] | None = None,
) -> list[Signal]:
    filters = filters or {}
    stmt = select(Signal).options(
        selectinload(Signal.strategy_version).selectinload(StrategyVersion.strategy)
    )
    stmt = apply_signal_filters(stmt, filters)
    limit = parse_int_filter(filters, "limit", default=50)
    offset = parse_int_filter(filters, "offset", default=0)
    return list(
        db.scalars(
            stmt.order_by(Signal.signal_date.desc(), Signal.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def apply_signal_filters(
    stmt: Select[tuple[Signal]],
    filters: dict[str, Any],
) -> Select[tuple[Signal]]:
    if signal_id := filters.get("id"):
        stmt = stmt.where(Signal.id == str(signal_id))
    if market := filters.get("market"):
        stmt = stmt.where(Signal.market == str(market))
    if symbol := filters.get("symbol"):
        stmt = stmt.where(Signal.symbol == str(symbol))
    if status := filters.get("status"):
        stmt = stmt.where(Signal.status == str(status))
    if direction := filters.get("direction"):
        stmt = stmt.where(Signal.direction == str(direction))
    strategy_code = filters.get("strategy_code")
    owner_user_id = filters.get("owner_user_id")
    if strategy_code or owner_user_id:
        stmt = stmt.join(Signal.strategy_version).join(StrategyVersion.strategy)
    if strategy_code:
        stmt = stmt.where(Strategy.code == str(strategy_code))
    if owner_user_id:
        stmt = stmt.where(
            or_(
                Strategy.owner_user_id == str(owner_user_id),
                Strategy.owner_user_id.is_(None),
            )
        )
    return stmt


def list_strategies(db: Session, *, owner_user_id: str) -> list[Strategy]:
    return list(
        db.scalars(
            select(Strategy)
            .where(
                or_(
                    Strategy.owner_user_id == owner_user_id,
                    Strategy.owner_user_id.is_(None),
                )
            )
            .options(selectinload(Strategy.versions).selectinload(StrategyVersion.promotions))
            .order_by(Strategy.code)
        )
    )


def list_strategy_versions(
    db: Session,
    *,
    strategy_id: str,
    owner_user_id: str,
) -> list[StrategyVersion]:
    return list(
        db.scalars(
            select(StrategyVersion)
            .join(StrategyVersion.strategy)
            .options(selectinload(StrategyVersion.promotions))
            .where(StrategyVersion.strategy_id == strategy_id)
            .where(
                or_(
                    Strategy.owner_user_id == owner_user_id,
                    Strategy.owner_user_id.is_(None),
                )
            )
            .order_by(StrategyVersion.created_at.desc())
        )
    )


def list_strategy_runs(
    db: Session,
    *,
    filters: dict[str, Any] | None = None,
) -> list[StrategyRun]:
    filters = filters or {}
    stmt = select(StrategyRun).options(
        selectinload(StrategyRun.strategy_version).selectinload(StrategyVersion.strategy)
    )
    if status := filters.get("status"):
        stmt = stmt.where(StrategyRun.status == str(status))
    strategy_code = filters.get("strategy_code")
    owner_user_id = filters.get("owner_user_id")
    if strategy_code or owner_user_id:
        stmt = stmt.join(StrategyRun.strategy_version).join(StrategyVersion.strategy)
    if strategy_code:
        stmt = stmt.where(Strategy.code == str(strategy_code))
    if owner_user_id:
        stmt = stmt.where(
            or_(
                Strategy.owner_user_id == str(owner_user_id),
                Strategy.owner_user_id.is_(None),
            )
        )
    limit = parse_int_filter(filters, "limit", default=50)
    offset = parse_int_filter(filters, "offset", default=0)
    return list(
        db.scalars(stmt.order_by(StrategyRun.created_at.desc()).offset(offset).limit(limit))
    )


def parse_int_parameter(parameters: dict[str, object], key: str, *, default: int) -> int:
    value = parameters.get(key, default)
    if isinstance(value, bool):
        return default
    if isinstance(value, int | float | str):
        try:
            return max(int(value), 1)
        except ValueError:
            return default
    return default


def parse_int_filter(filters: dict[str, Any], key: str, *, default: int) -> int:
    value = filters.get(key, default)
    if isinstance(value, bool):
        return default
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return default
