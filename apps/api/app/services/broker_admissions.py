from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import ensure_china_timezone, now_china
from app.models import (
    BrokerAccountBinding,
    BrokerConnection,
    BrokerLiveAdmission,
    BrokerShadowObservation,
    Market,
    MarketCalendar,
    Order,
    OrderPlan,
    RebalanceProposal,
    StrategyVersion,
)
from app.orders.provider_policy import is_supported_live_broker
from app.schemas.broker import (
    BrokerAccountSnapshotCreate,
    BrokerLiveAdmissionCreate,
    BrokerShadowReadinessRead,
)
from app.services.auth import write_audit
from app.services.strategy_lifecycle import evaluate_strategy_version_health
from app.services.strategy_promotions import (
    StrategyPromotionError,
    validate_active_strategy_promotion,
)


class BrokerAdmissionError(ValueError):
    """券商影子运行或有限实盘准入不满足安全约束。"""


@dataclass(frozen=True)
class BrokerAdmissionDecision:
    status: str
    rule_codes: list[str]
    evidence: dict[str, object]


def record_shadow_observation(
    db: Session,
    *,
    binding: BrokerAccountBinding,
    reconciliation_status: str,
    reconciliation_run_id: str,
    reconciliation_summary: dict[str, object],
    snapshot: BrokerAccountSnapshotCreate,
    observed_at: datetime,
) -> BrokerShadowObservation | None:
    if binding.connection.broker_type == "simulated":
        return None
    if binding.connection.capabilities.get("shadow_mode") is not True:
        return None
    coverage = snapshot.coverage.model_dump()
    if reconciliation_status == "failed":
        status = "failed"
    elif not snapshot.coverage.complete:
        status = "partial"
    else:
        status = "passed"
    observation = BrokerShadowObservation(
        user_id=binding.user_id,
        portfolio_id=binding.portfolio_id,
        account_id=binding.account_id,
        binding_id=binding.id,
        reconciliation_run_id=reconciliation_run_id,
        observed_on=snapshot.as_of.date(),
        status=status,
        coverage=coverage,
        issue_count=_summary_int(reconciliation_summary, "issue_count"),
        blocking_issue_count=_summary_int(
            reconciliation_summary,
            "blocking_issue_count",
        ),
        summary={
            "reconciliation_status": reconciliation_status,
            "coverage_complete": snapshot.coverage.complete,
            "uncovered_domains": snapshot.coverage.uncovered_domains,
        },
        observed_at=observed_at,
    )
    db.add(observation)
    db.flush()
    write_audit(
        db,
        action="broker.shadow_observation_recorded",
        entity_type="broker_shadow_observation",
        entity_id=observation.id,
        user_id=binding.user_id,
        message="券商影子运行观察已记录。",
        details={
            "binding_id": binding.id,
            "reconciliation_run_id": reconciliation_run_id,
            "observed_on": observation.observed_on.isoformat(),
            "status": observation.status,
            "coverage": coverage,
            "blocking_issue_count": observation.blocking_issue_count,
        },
    )
    return observation


def get_shadow_readiness(
    db: Session,
    *,
    user_id: str,
    binding_id: str,
    market_code: str,
    minimum_shadow_days: int = 20,
) -> BrokerShadowReadinessRead:
    binding = _get_owned_binding(db, user_id=user_id, binding_id=binding_id)
    market = db.scalar(select(Market).where(Market.code == market_code))
    if market is None:
        raise BrokerAdmissionError("未找到影子运行对应的市场日历。")
    observations = list(
        db.scalars(
            select(BrokerShadowObservation)
            .where(BrokerShadowObservation.binding_id == binding.id)
            .order_by(
                BrokerShadowObservation.observed_on.asc(),
                BrokerShadowObservation.observed_at.asc(),
                BrokerShadowObservation.id.asc(),
            )
        )
    )
    latest_by_date = {observation.observed_on: observation for observation in observations}
    latest_observed_on = max(latest_by_date, default=None)
    expected_trade_dates: list[date] = []
    blockers: list[str] = []
    if latest_observed_on is None:
        blockers.append("shadow_observation_missing")
    else:
        expected_trade_dates = sorted(
            db.scalars(
                select(MarketCalendar.trade_date)
                .where(
                    MarketCalendar.market_id == market.id,
                    MarketCalendar.is_open.is_(True),
                    MarketCalendar.trade_date <= latest_observed_on,
                )
                .order_by(MarketCalendar.trade_date.desc())
                .limit(minimum_shadow_days)
            )
        )
        if len(expected_trade_dates) < minimum_shadow_days:
            blockers.append("market_calendar_insufficient")

    passed_trade_dates = sorted(
        trade_date
        for trade_date in expected_trade_dates
        if latest_by_date.get(trade_date) is not None
        and latest_by_date[trade_date].status == "passed"
    )
    missing_trade_dates = sorted(
        trade_date for trade_date in expected_trade_dates if trade_date not in latest_by_date
    )
    failed_trade_dates = sorted(
        trade_date
        for trade_date in expected_trade_dates
        if latest_by_date.get(trade_date) is not None
        and latest_by_date[trade_date].status == "failed"
    )
    partial_trade_dates = sorted(
        trade_date
        for trade_date in expected_trade_dates
        if latest_by_date.get(trade_date) is not None
        and latest_by_date[trade_date].status == "partial"
    )
    if missing_trade_dates:
        blockers.append("shadow_trade_dates_missing")
    if failed_trade_dates:
        blockers.append("shadow_reconciliation_failed")
    if partial_trade_dates:
        blockers.append("shadow_coverage_incomplete")
    if len(passed_trade_dates) < minimum_shadow_days:
        blockers.append("shadow_days_insufficient")
    blockers = list(dict.fromkeys(blockers))
    return BrokerShadowReadinessRead(
        binding_id=binding.id,
        market=market_code,
        minimum_shadow_days=minimum_shadow_days,
        passed_shadow_days=len(passed_trade_dates),
        expected_trade_dates=expected_trade_dates,
        passed_trade_dates=passed_trade_dates,
        missing_trade_dates=missing_trade_dates,
        failed_trade_dates=failed_trade_dates,
        partial_trade_dates=partial_trade_dates,
        latest_observed_on=latest_observed_on,
        ready=not blockers,
        blockers=blockers,
    )


def approve_live_admission(
    db: Session,
    *,
    user_id: str,
    payload: BrokerLiveAdmissionCreate,
) -> BrokerLiveAdmission:
    binding = _get_owned_binding(
        db,
        user_id=user_id,
        binding_id=payload.binding_id,
    )
    if binding.status != "active" or binding.connection.status != "connected":
        raise BrokerAdmissionError("券商账户绑定或连接当前未启用。")
    if binding.connection.environment != "production":
        raise BrokerAdmissionError("有限实盘准入只能绑定 production 券商连接。")
    if not is_supported_live_broker(
        broker_type=binding.connection.broker_type,
        environment=binding.connection.environment,
    ):
        raise BrokerAdmissionError("真实交易供应商不在 QMT/PTrade 白名单内。")
    if binding.connection.capabilities.get("shadow_mode") is not True:
        raise BrokerAdmissionError("券商连接尚未声明影子运行能力。")
    if binding.connection.capabilities.get("submit_order") is not True:
        raise BrokerAdmissionError("券商连接尚未声明订单提交能力。")
    active = db.scalar(
        select(BrokerLiveAdmission).where(
            BrokerLiveAdmission.binding_id == binding.id,
            BrokerLiveAdmission.status == "active",
        )
    )
    if active is not None:
        raise BrokerAdmissionError("该券商账户已有生效中的实盘准入，请先吊销旧版本。")

    now = now_china()
    expires_at = ensure_china_timezone(payload.expires_at)
    if expires_at <= now + timedelta(hours=1):
        raise BrokerAdmissionError("实盘准入有效期至少应晚于当前时间 1 小时。")
    if expires_at > now + timedelta(days=180):
        raise BrokerAdmissionError("单次实盘准入有效期不能超过 180 天。")
    try:
        ZoneInfo(payload.window_timezone)
    except ZoneInfoNotFoundError as exc:
        raise BrokerAdmissionError("实盘准入交易时区无效。") from exc

    symbols = sorted({symbol.strip().upper() for symbol in payload.allowed_symbols})
    if any(not symbol or len(symbol) > 40 for symbol in symbols):
        raise BrokerAdmissionError("实盘准入标的白名单包含无效代码。")
    strategy_version_ids = sorted(set(payload.allowed_strategy_version_ids))
    active_strategy_versions = list(
        db.scalars(
            select(StrategyVersion).where(
                StrategyVersion.id.in_(strategy_version_ids),
                StrategyVersion.is_active.is_(True),
            )
        )
    )
    if len(active_strategy_versions) != len(strategy_version_ids):
        raise BrokerAdmissionError("策略版本白名单包含不存在或已停用的版本。")
    for strategy_version in active_strategy_versions:
        try:
            validate_active_strategy_promotion(
                db,
                owner_user_id=user_id,
                strategy_version=strategy_version,
            )
        except StrategyPromotionError as exc:
            raise BrokerAdmissionError(
                f"策略版本 {strategy_version.id} 尚未满足正式晋级要求：{exc}"
            ) from None
        evaluate_strategy_version_health(
            db,
            owner_user_id=user_id,
            strategy_version=strategy_version,
            trigger="live_admission",
        )
        if strategy_version.health_status != "healthy":
            raise BrokerAdmissionError(
                f"策略版本 {strategy_version.id} 健康状态为 "
                f"{strategy_version.health_status}，不能创建新的实盘准入。"
            )

    readiness = get_shadow_readiness(
        db,
        user_id=user_id,
        binding_id=binding.id,
        market_code=payload.market,
        minimum_shadow_days=payload.minimum_shadow_days,
    )
    if not readiness.ready:
        raise BrokerAdmissionError(f"影子运行尚未达到准入条件：{', '.join(readiness.blockers)}。")
    _require_current_complete_snapshot(binding, checked_at=now)
    latest_version = db.scalar(
        select(func.max(BrokerLiveAdmission.version)).where(
            BrokerLiveAdmission.binding_id == binding.id
        )
    )
    admission = BrokerLiveAdmission(
        user_id=user_id,
        portfolio_id=binding.portfolio_id,
        account_id=binding.account_id,
        binding_id=binding.id,
        version=int(latest_version or 0) + 1,
        status="active",
        automation_level=payload.automation_level,
        market=payload.market,
        allowed_symbols=symbols,
        allowed_strategy_version_ids=strategy_version_ids,
        max_order_notional=payload.max_order_notional,
        max_daily_notional=payload.max_daily_notional,
        window_timezone=payload.window_timezone,
        window_start=payload.window_start,
        window_end=payload.window_end,
        requires_manual_confirmation=True,
        minimum_shadow_days=payload.minimum_shadow_days,
        shadow_days_at_approval=readiness.passed_shadow_days,
        approval_reason=payload.approval_reason.strip(),
        approved_by_user_id=user_id,
        approved_at=now,
        expires_at=expires_at,
    )
    db.add(admission)
    db.flush()
    write_audit(
        db,
        action="broker.live_admission_approved",
        entity_type="broker_live_admission",
        entity_id=admission.id,
        user_id=user_id,
        message="限定账户、策略、标的、金额和时段的人工确认实盘准入已批准。",
        details={
            "binding_id": binding.id,
            "portfolio_id": binding.portfolio_id,
            "account_id": binding.account_id,
            "version": admission.version,
            "automation_level": admission.automation_level,
            "market": admission.market,
            "allowed_symbols": admission.allowed_symbols,
            "allowed_strategy_version_ids": admission.allowed_strategy_version_ids,
            "max_order_notional": str(admission.max_order_notional),
            "max_daily_notional": str(admission.max_daily_notional),
            "window_timezone": admission.window_timezone,
            "window_start": admission.window_start.isoformat(),
            "window_end": admission.window_end.isoformat(),
            "minimum_shadow_days": admission.minimum_shadow_days,
            "shadow_days_at_approval": admission.shadow_days_at_approval,
            "expires_at": admission.expires_at.isoformat(),
            "approval_reason": admission.approval_reason,
        },
    )
    return admission


def revoke_live_admission(
    db: Session,
    *,
    user_id: str,
    admission_id: str,
    reason: str,
) -> BrokerLiveAdmission:
    admission = db.scalar(
        select(BrokerLiveAdmission).where(
            BrokerLiveAdmission.id == admission_id,
            BrokerLiveAdmission.user_id == user_id,
        )
    )
    if admission is None:
        raise BrokerAdmissionError("未找到实盘准入记录。")
    if admission.status != "active":
        raise BrokerAdmissionError("该实盘准入已经失效。")
    normalized_reason = reason.strip()
    if len(normalized_reason) < 10:
        raise BrokerAdmissionError("吊销原因至少需要 10 个字符。")
    admission.status = "revoked"
    admission.revoked_at = now_china()
    admission.revoked_by_user_id = user_id
    admission.revocation_reason = normalized_reason
    write_audit(
        db,
        action="broker.live_admission_revoked",
        entity_type="broker_live_admission",
        entity_id=admission.id,
        user_id=user_id,
        message="有限实盘准入已吊销，后续真实提交将失败关闭。",
        details={
            "binding_id": admission.binding_id,
            "version": admission.version,
            "reason": normalized_reason,
        },
    )
    db.flush()
    return admission


def list_live_admissions(
    db: Session,
    *,
    user_id: str,
) -> list[BrokerLiveAdmission]:
    return list(
        db.scalars(
            select(BrokerLiveAdmission)
            .where(BrokerLiveAdmission.user_id == user_id)
            .order_by(
                BrokerLiveAdmission.created_at.desc(),
                BrokerLiveAdmission.version.desc(),
            )
        )
    )


def list_shadow_observations(
    db: Session,
    *,
    user_id: str,
    binding_id: str,
    limit: int = 100,
) -> list[BrokerShadowObservation]:
    _get_owned_binding(db, user_id=user_id, binding_id=binding_id)
    return list(
        db.scalars(
            select(BrokerShadowObservation)
            .where(BrokerShadowObservation.binding_id == binding_id)
            .order_by(
                BrokerShadowObservation.observed_at.desc(),
                BrokerShadowObservation.id.desc(),
            )
            .limit(limit)
        )
    )


def check_live_admission(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    account_id: str,
    broker_type: str,
    environment: str,
    order_plan: OrderPlan,
    manual_confirmation: bool,
    checked_at: datetime | None = None,
) -> BrokerAdmissionDecision:
    if broker_type == "simulated" or environment != "production":
        return BrokerAdmissionDecision(status="PASS", rule_codes=[], evidence={})
    if not is_supported_live_broker(
        broker_type=broker_type,
        environment=environment,
    ):
        return BrokerAdmissionDecision(
            status="BLOCK",
            rule_codes=["unsupported_live_broker"],
            evidence={"broker_type": broker_type, "environment": environment},
        )
    now = checked_at or now_china()
    binding = db.scalar(
        select(BrokerAccountBinding)
        .join(
            BrokerConnection,
            BrokerConnection.id == BrokerAccountBinding.connection_id,
        )
        .where(
            BrokerAccountBinding.user_id == user_id,
            BrokerAccountBinding.portfolio_id == portfolio_id,
            BrokerAccountBinding.account_id == account_id,
            BrokerAccountBinding.status == "active",
            BrokerConnection.broker_type == broker_type,
            BrokerConnection.environment == environment,
            BrokerConnection.status == "connected",
        )
    )
    evidence: dict[str, object] = {
        "account_id": account_id,
        "manual_confirmation": manual_confirmation,
    }
    blockers: list[str] = []
    if binding is None:
        return BrokerAdmissionDecision(
            status="BLOCK",
            rule_codes=["live_account_binding_missing"],
            evidence=evidence,
        )
    evidence["binding_id"] = binding.id
    admission = db.scalar(
        select(BrokerLiveAdmission)
        .where(
            BrokerLiveAdmission.binding_id == binding.id,
            BrokerLiveAdmission.status == "active",
        )
        .order_by(BrokerLiveAdmission.version.desc())
    )
    if admission is None:
        return BrokerAdmissionDecision(
            status="BLOCK",
            rule_codes=["live_admission_missing"],
            evidence=evidence,
        )
    evidence.update(
        {
            "admission_id": admission.id,
            "admission_version": admission.version,
            "automation_level": admission.automation_level,
            "expires_at": admission.expires_at.isoformat(),
        }
    )
    if ensure_china_timezone(admission.expires_at) <= now:
        blockers.append("live_admission_expired")
    if admission.requires_manual_confirmation and not manual_confirmation:
        blockers.append("manual_confirmation_required")
    if order_plan.market != admission.market:
        blockers.append("admission_market_not_allowed")
    if order_plan.symbol.upper() not in set(admission.allowed_symbols):
        blockers.append("admission_symbol_not_allowed")
    strategy_version_ids = _strategy_version_ids_for_plan(db, order_plan=order_plan)
    evidence["strategy_version_ids"] = strategy_version_ids
    if not strategy_version_ids:
        blockers.append("admission_strategy_lineage_missing")
    elif not set(strategy_version_ids).issubset(set(admission.allowed_strategy_version_ids)):
        blockers.append("admission_strategy_not_allowed")
    promotion_ids: dict[str, str] = {}
    health_statuses: dict[str, str] = {}
    for strategy_version_id in strategy_version_ids:
        strategy_version = db.get(StrategyVersion, strategy_version_id)
        if strategy_version is None or not strategy_version.is_active:
            blockers.append("admission_strategy_version_inactive")
            continue
        try:
            promotion = validate_active_strategy_promotion(
                db,
                owner_user_id=user_id,
                strategy_version=strategy_version,
            )
        except StrategyPromotionError:
            blockers.append("admission_strategy_promotion_invalid")
            continue
        if promotion is not None:
            promotion_ids[strategy_version_id] = promotion.id
        evaluate_strategy_version_health(
            db,
            owner_user_id=user_id,
            strategy_version=strategy_version,
            trigger="order_submission",
        )
        health_statuses[strategy_version_id] = strategy_version.health_status
        if strategy_version.health_status == "blocked":
            blockers.append("admission_strategy_health_blocked")
    evidence["strategy_promotion_ids"] = promotion_ids
    evidence["strategy_health_statuses"] = health_statuses
    order_notional = order_plan.estimated_gross_amount
    evidence["order_notional"] = str(order_notional)
    evidence["max_order_notional"] = str(admission.max_order_notional)
    if order_notional > admission.max_order_notional:
        blockers.append("admission_order_notional_exceeded")

    timezone = ZoneInfo(admission.window_timezone)
    local_now = now.astimezone(timezone)
    evidence["window_timezone"] = admission.window_timezone
    evidence["window_start"] = admission.window_start.isoformat()
    evidence["window_end"] = admission.window_end.isoformat()
    evidence["checked_local_time"] = local_now.isoformat()
    if not _time_in_window(
        local_now.timetz().replace(tzinfo=None),
        start=admission.window_start,
        end=admission.window_end,
    ):
        blockers.append("admission_time_window_closed")

    start_of_day = datetime.combine(local_now.date(), datetime.min.time(), tzinfo=timezone)
    end_of_day = start_of_day + timedelta(days=1)
    submitted_notional = db.scalar(
        select(func.coalesce(func.sum(OrderPlan.estimated_gross_amount), 0))
        .join(Order, Order.order_plan_id == OrderPlan.id)
        .where(
            Order.account_id == account_id,
            Order.broker_type == broker_type,
            Order.environment == environment,
            Order.submitted_at >= start_of_day,
            Order.submitted_at < end_of_day,
        )
    )
    daily_notional = Decimal(str(submitted_notional or 0)) + order_notional
    evidence["daily_notional_after_order"] = str(daily_notional)
    evidence["max_daily_notional"] = str(admission.max_daily_notional)
    if daily_notional > admission.max_daily_notional:
        blockers.append("admission_daily_notional_exceeded")
    try:
        _require_current_complete_snapshot(binding, checked_at=now)
    except BrokerAdmissionError as exc:
        blockers.append("admission_snapshot_not_ready")
        evidence["snapshot_error"] = str(exc)
    return BrokerAdmissionDecision(
        status="BLOCK" if blockers else "PASS",
        rule_codes=blockers,
        evidence=evidence,
    )


def _get_owned_binding(
    db: Session,
    *,
    user_id: str,
    binding_id: str,
) -> BrokerAccountBinding:
    binding = db.scalar(
        select(BrokerAccountBinding).where(
            BrokerAccountBinding.id == binding_id,
            BrokerAccountBinding.user_id == user_id,
        )
    )
    if binding is None:
        raise BrokerAdmissionError("未找到券商账户绑定。")
    return binding


def _require_current_complete_snapshot(
    binding: BrokerAccountBinding,
    *,
    checked_at: datetime,
) -> BrokerAccountSnapshotCreate:
    if binding.last_error is not None:
        raise BrokerAdmissionError("最近一次券商对账仍有阻断差异。")
    if not binding.latest_snapshot or binding.snapshot_as_of is None:
        raise BrokerAdmissionError("券商账户尚无完整快照。")
    if ensure_china_timezone(binding.snapshot_as_of) < checked_at - timedelta(
        minutes=binding.snapshot_max_age_minutes
    ):
        raise BrokerAdmissionError("券商账户快照已经过期。")
    try:
        snapshot = BrokerAccountSnapshotCreate.model_validate(binding.latest_snapshot)
    except ValueError as exc:
        raise BrokerAdmissionError("券商账户快照无法验证。") from exc
    if not snapshot.coverage.complete:
        raise BrokerAdmissionError(
            f"券商账户快照覆盖不完整：{', '.join(snapshot.coverage.uncovered_domains)}。"
        )
    return snapshot


def _strategy_version_ids_for_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
) -> list[str]:
    if order_plan.source_type != "rebalance_proposal" or order_plan.source_id is None:
        return []
    proposal = db.get(RebalanceProposal, order_plan.source_id)
    if proposal is None:
        return []
    return sorted(
        {
            contribution.strategy_version_id
            for contribution in proposal.target_portfolio.strategy_contributions
        }
    )


def _time_in_window(
    value: time,
    *,
    start: time,
    end: time,
) -> bool:
    if start == end:
        return False
    if start < end:
        return start <= value < end
    return value >= start or value < end


def _summary_int(summary: dict[str, object], key: str) -> int:
    value = summary.get(key, 0)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    return 0
