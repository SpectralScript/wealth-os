from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.application.risk_data import (
    RiskAdjustmentFactorLike,
    RiskDailyBarLike,
    RiskDatasetReferenceError,
    RiskInstrumentReference,
    load_risk_adjustment_factors_from_snapshot,
    load_risk_corporate_actions_from_snapshot,
    load_risk_daily_bars_from_snapshot,
    resolve_risk_adjustment_dataset_reference,
    resolve_risk_corporate_action_dataset_reference,
    resolve_risk_dataset_reference,
    risk_adjustment_factors_hash,
    risk_corporate_actions_hash,
    risk_daily_bars_hash,
)
from app.core.config import Settings, get_settings
from app.core.time import CHINA_TZ, now_china
from app.models import (
    Account,
    AdjustmentFactorRecord,
    CorporateAction,
    DailyBarRecord,
    DataQualityIssue,
    Instrument,
    Portfolio,
    Position,
    RiskBudget,
    RiskSnapshot,
    TargetPortfolio,
    TargetPosition,
    TargetPositionFactorExposure,
)
from app.risk.budget import FACTOR_MODEL_CODES
from app.risk.covariance import (
    MODEL_VERSION,
    CovarianceRiskError,
    calculate_covariance_risk,
    project_covariance_risk,
)
from app.risk.factor_model import (
    FactorRiskModelError,
    project_factor_risk,
    project_factor_specific_risk,
)
from app.risk.forward_scenarios import (
    ForwardScenarioRiskError,
    calculate_forward_scenario_risk,
    forward_scenario_risk_payload,
)
from app.risk.historical_simulation import (
    HistoricalSimulationError,
    calculate_historical_tail_risk,
    historical_tail_risk_payload,
)
from app.services.auth import write_audit
from app.services.corporate_action_lineage import freeze_corporate_action_state
from app.services.factor_model_releases import get_factor_model_release_by_code
from app.services.fx_rates import (
    MAX_FX_RATE_AGE_DAYS,
    FxRateError,
    FxRateHistorySelection,
    resolve_fx_rate_history,
)
from app.services.price_adjustments import (
    PRICE_ADJUSTMENT_POLICY_VERSION,
    adjust_price,
)

ZERO = Decimal("0")
MAX_RISK_ASSETS = 200


class RiskAnalyticsError(ValueError):
    """组合或行情数据不足以生成可解释的风险快照。"""


@dataclass
class AggregatedPosition:
    market: str
    symbol: str
    industry: str | None
    quantity: Decimal
    currency: str = ""


def create_portfolio_risk_snapshot(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    as_of: date,
    lookback_days: int = 252,
    minimum_observations: int = 120,
    target_portfolio_id: str | None = None,
    account_ids: list[str] | None = None,
    dataset_snapshot_id: str | None = None,
    settings: Settings | None = None,
) -> RiskSnapshot:
    portfolio = db.scalar(
        select(Portfolio).where(
            Portfolio.id == portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    if portfolio is None:
        raise RiskAnalyticsError("未找到投资组合。")
    if as_of != now_china().date():
        raise RiskAnalyticsError("当前尚未保存历史持仓快照，只能生成当日组合风险快照。")
    if not 60 <= minimum_observations <= lookback_days <= 756:
        raise RiskAnalyticsError("风险窗口必须满足 60 <= 最小观测数 <= 回看交易日 <= 756。")
    selected_account_ids = sorted(set(account_ids or []))
    if len(selected_account_ids) > 20:
        raise RiskAnalyticsError("单个风险快照最多选择 20 个账户。")
    account_statement = (
        select(Account).where(Account.portfolio_id == portfolio.id).order_by(Account.id.asc())
    )
    if selected_account_ids:
        account_statement = account_statement.where(Account.id.in_(selected_account_ids))
    accounts = list(db.scalars(account_statement))
    if not accounts:
        raise RiskAnalyticsError("组合尚未建立账户。")
    if selected_account_ids and len(accounts) != len(selected_account_ids):
        raise RiskAnalyticsError("部分风险快照账户不存在或不属于当前组合。")
    target: TargetPortfolio | None = None
    target_instrument_ids: set[str] = set()
    if target_portfolio_id is not None:
        target = db.scalar(
            select(TargetPortfolio).where(
                TargetPortfolio.id == target_portfolio_id,
                TargetPortfolio.portfolio_id == portfolio.id,
                TargetPortfolio.user_id == user_id,
            )
        )
        if target is None:
            raise RiskAnalyticsError("未找到该组合对应的目标组合版本。")
        if target.as_of != as_of:
            raise RiskAnalyticsError("风险快照日期必须与目标组合日期一致。")
        target_instrument_ids = set(
            db.scalars(
                select(TargetPosition.instrument_id).where(
                    TargetPosition.target_portfolio_id == target.id
                )
            )
        )
    positions = list(
        db.scalars(
            select(Position)
            .where(
                Position.portfolio_id == portfolio.id,
                Position.account_id.in_([account.id for account in accounts]),
                Position.quantity > ZERO,
            )
            .order_by(Position.instrument_id.asc(), Position.id.asc())
        )
    )
    if not positions and not target_instrument_ids:
        raise RiskAnalyticsError("组合没有可计算风险的持仓。")
    if any(position.instrument_id is None for position in positions):
        raise RiskAnalyticsError("持仓缺少永久证券标识，不能计算协方差风险。")

    aggregated = _aggregate_positions(positions)
    missing_target_instrument_ids = target_instrument_ids - set(aggregated)
    target_instruments = list(
        db.scalars(select(Instrument).where(Instrument.id.in_(missing_target_instrument_ids)))
    )
    if len(target_instruments) != len(missing_target_instrument_ids):
        raise RiskAnalyticsError("目标组合引用了不存在的证券主数据。")
    for instrument in target_instruments:
        aggregated[instrument.id] = AggregatedPosition(
            market=instrument.market.code,
            symbol=instrument.symbol,
            industry=None,
            quantity=ZERO,
            currency=instrument.market.currency,
        )
    instrument_ids = sorted(aggregated)
    if len(instrument_ids) > MAX_RISK_ASSETS:
        raise RiskAnalyticsError(
            f"单次风险快照最多支持 {MAX_RISK_ASSETS} 只证券，请先拆分组合或减少非核心持仓。"
        )
    instruments = list(
        db.scalars(
            select(Instrument)
            .options(selectinload(Instrument.market))
            .where(Instrument.id.in_(instrument_ids))
        )
    )
    if len(instruments) != len(instrument_ids):
        raise RiskAnalyticsError("持仓引用了不存在的证券主数据。")
    for instrument in instruments:
        aggregated[instrument.id].currency = instrument.market.currency
    symbols = sorted({position.symbol for position in aggregated.values()})
    earliest_date = as_of - timedelta(days=lookback_days * 3)
    known_at_cutoff = datetime.combine(as_of, time.max, tzinfo=CHINA_TZ)
    legacy_bars = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.instrument_id.in_(instrument_ids),
                DailyBarRecord.trade_date >= earliest_date,
                DailyBarRecord.trade_date <= as_of,
                DailyBarRecord.created_at <= known_at_cutoff,
            )
            .order_by(
                DailyBarRecord.instrument_id.asc(),
                DailyBarRecord.trade_date.asc(),
            )
        )
    )
    try:
        dataset_reference = resolve_risk_dataset_reference(
            db,
            snapshot_id=dataset_snapshot_id,
            start_date=earliest_date,
            end_date=as_of,
            symbols=symbols,
        )
        dataset_evidence = dict(dataset_reference.query_summary)
        bars: Sequence[RiskDailyBarLike] = legacy_bars
        if dataset_reference.snapshot_id is not None:
            snapshot_bars, snapshot_query_evidence = load_risk_daily_bars_from_snapshot(
                db,
                snapshot_id=dataset_reference.snapshot_id,
                instruments=[
                    RiskInstrumentReference(
                        instrument_id=instrument.id,
                        market=instrument.market.code,
                        symbol=instrument.symbol,
                    )
                    for instrument in instruments
                ],
                start_date=earliest_date,
                end_date=as_of,
                settings=settings or get_settings(),
            )
            snapshot_hash = risk_daily_bars_hash(snapshot_bars)
            legacy_hash = risk_daily_bars_hash(legacy_bars)
            if snapshot_hash != legacy_hash:
                raise RiskDatasetReferenceError(
                    "production Snapshot 与兼容日线热投影不一致，风险计算已失败关闭。"
                )
            bars = snapshot_bars
            dataset_evidence.update(snapshot_query_evidence)
            dataset_evidence.update(
                {
                    "read_mode": "dataset_snapshot",
                    "dual_read_status": "matched",
                    "snapshot_rows_sha256": snapshot_hash,
                    "legacy_rows_sha256": legacy_hash,
                }
            )
        else:
            dataset_evidence.update(
                {
                    "read_mode": "legacy_hot_projection",
                    "dual_read_status": "not_applicable",
                    "legacy_rows_sha256": risk_daily_bars_hash(legacy_bars),
                }
            )
    except RiskDatasetReferenceError as exc:
        raise RiskAnalyticsError(str(exc)) from exc
    legacy_factors = list(
        db.scalars(
            select(AdjustmentFactorRecord)
            .where(
                AdjustmentFactorRecord.instrument_id.in_(instrument_ids),
                AdjustmentFactorRecord.trade_date >= earliest_date,
                AdjustmentFactorRecord.trade_date <= as_of,
                AdjustmentFactorRecord.known_at <= known_at_cutoff,
            )
            .order_by(
                AdjustmentFactorRecord.instrument_id.asc(),
                AdjustmentFactorRecord.trade_date.asc(),
                AdjustmentFactorRecord.known_at.asc(),
                AdjustmentFactorRecord.id.asc(),
            )
        )
    )
    factors: Sequence[RiskAdjustmentFactorLike] = legacy_factors
    try:
        adjustment_reference = resolve_risk_adjustment_dataset_reference(
            db,
            start_date=earliest_date,
            end_date=as_of,
            symbols=symbols,
        )
        adjustment_evidence = dict(adjustment_reference.query_summary)
        if adjustment_reference.snapshot_id is not None:
            snapshot_factors, snapshot_factor_evidence = (
                load_risk_adjustment_factors_from_snapshot(
                    db,
                    snapshot_id=adjustment_reference.snapshot_id,
                    instruments=[
                        RiskInstrumentReference(
                            instrument_id=instrument.id,
                            market=instrument.market.code,
                            symbol=instrument.symbol,
                        )
                        for instrument in instruments
                    ],
                    start_date=earliest_date,
                    end_date=as_of,
                    known_at_lte=known_at_cutoff,
                    settings=settings or get_settings(),
                )
            )
            snapshot_hash = risk_adjustment_factors_hash(snapshot_factors)
            legacy_hash = risk_adjustment_factors_hash(legacy_factors)
            if snapshot_hash != legacy_hash:
                raise RiskDatasetReferenceError(
                    "复权因子 production Snapshot 与兼容热投影不一致，"
                    "风险计算已失败关闭。"
                )
            factors = snapshot_factors
            adjustment_evidence.update(snapshot_factor_evidence)
            adjustment_evidence.update(
                {
                    "read_mode": "dataset_snapshot",
                    "dual_read_status": "matched",
                    "snapshot_rows_sha256": snapshot_hash,
                    "legacy_rows_sha256": legacy_hash,
                }
            )
        else:
            adjustment_evidence.update(
                {
                    "read_mode": "legacy_hot_projection",
                    "dual_read_status": "not_applicable",
                    "legacy_rows_sha256": risk_adjustment_factors_hash(
                        legacy_factors
                    ),
                }
            )
    except RiskDatasetReferenceError as exc:
        raise RiskAnalyticsError(str(exc)) from exc
    legacy_corporate_actions = list(
        db.scalars(
            select(CorporateAction)
            .where(
                CorporateAction.instrument_id.in_(instrument_ids),
                CorporateAction.ex_date >= earliest_date,
                CorporateAction.ex_date <= as_of,
                CorporateAction.known_at <= known_at_cutoff,
            )
            .order_by(
                CorporateAction.instrument_id,
                CorporateAction.ex_date,
                CorporateAction.provider_code,
                CorporateAction.source_event_id,
                CorporateAction.known_at,
                CorporateAction.source_hash,
            )
        )
    )
    try:
        action_reference = resolve_risk_corporate_action_dataset_reference(
            db,
            start_date=earliest_date,
            end_date=as_of,
            symbols=symbols,
        )
        corporate_action_product_evidence = dict(action_reference.query_summary)
        if action_reference.snapshot_id is not None:
            snapshot_actions, snapshot_action_evidence = (
                load_risk_corporate_actions_from_snapshot(
                    db,
                    snapshot_id=action_reference.snapshot_id,
                    instruments=[
                        RiskInstrumentReference(
                            instrument_id=instrument.id,
                            market=instrument.market.code,
                            symbol=instrument.symbol,
                        )
                        for instrument in instruments
                    ],
                    start_date=earliest_date,
                    end_date=as_of,
                    known_at_lte=known_at_cutoff,
                    settings=settings or get_settings(),
                )
            )
            snapshot_hash = risk_corporate_actions_hash(snapshot_actions)
            legacy_hash = risk_corporate_actions_hash(legacy_corporate_actions)
            if snapshot_hash != legacy_hash:
                raise RiskDatasetReferenceError(
                    "公司行动 production Snapshot 与兼容热投影不一致，"
                    "风险计算已失败关闭。"
                )
            corporate_action_product_evidence.update(snapshot_action_evidence)
            corporate_action_product_evidence.update(
                {
                    "read_mode": "dataset_snapshot",
                    "dual_read_status": "matched",
                    "snapshot_rows_sha256": snapshot_hash,
                    "legacy_rows_sha256": legacy_hash,
                }
            )
        else:
            corporate_action_product_evidence.update(
                {
                    "read_mode": "legacy_hot_projection",
                    "dual_read_status": "not_applicable",
                    "legacy_rows_sha256": risk_corporate_actions_hash(
                        legacy_corporate_actions
                    ),
                }
            )
    except RiskDatasetReferenceError as exc:
        raise RiskAnalyticsError(str(exc)) from exc
    bars_by_instrument: dict[str, list[RiskDailyBarLike]] = defaultdict(list)
    for bar in bars:
        if bar.instrument_id is not None:
            bars_by_instrument[bar.instrument_id].append(bar)
    instrument_labels = {
        instrument_id: f"{position.market}/{position.symbol}"
        for instrument_id, position in aggregated.items()
    }
    for instrument_id in instrument_ids:
        if not bars_by_instrument.get(instrument_id):
            label = instrument_labels.get(instrument_id, instrument_id)
            raise RiskAnalyticsError(f"{label} 没有可用日线，请先完成该证券的行情同步。")
    common_dates = sorted(
        set.intersection(
            *(
                {bar.trade_date for bar in bars_by_instrument[instrument_id]}
                for instrument_id in instrument_ids
            )
        )
    )[-(lookback_days + 1) :]
    if len(common_dates) - 1 < minimum_observations:
        raise RiskAnalyticsError(
            f"共同复权收益观测只有 {max(len(common_dates) - 1, 0)} 个，"
            f"少于要求的 {minimum_observations} 个。"
        )
    local_price_series, findings, lineage = _build_adjusted_price_series(
        instrument_ids=instrument_ids,
        selected_dates=set(common_dates),
        bars=bars,
        factors=factors,
    )
    fx_target_dates_by_currency: dict[str, set[date]] = defaultdict(set)
    for position in aggregated.values():
        if position.currency != portfolio.base_currency:
            fx_target_dates_by_currency[position.currency].update(common_dates)
            fx_target_dates_by_currency[position.currency].add(as_of)
    for account in accounts:
        if account.currency != portfolio.base_currency:
            fx_target_dates_by_currency[account.currency].add(as_of)
    fx_history_by_currency: dict[str, FxRateHistorySelection] = {}
    try:
        for currency in sorted(fx_target_dates_by_currency):
            selection = resolve_fx_rate_history(
                db,
                currency=currency,
                base_currency=portfolio.base_currency,
                target_dates=sorted(fx_target_dates_by_currency[currency]),
                known_at=known_at_cutoff,
            )
            assert selection is not None
            fx_history_by_currency[currency] = selection
    except FxRateError as exc:
        raise RiskAnalyticsError(str(exc)) from exc

    price_series: dict[str, dict[date, float]] = {}
    for instrument_id in instrument_ids:
        position = aggregated[instrument_id]
        fx_selection = fx_history_by_currency.get(position.currency)
        price_series[instrument_id] = {
            trade_date: (
                local_price
                if fx_selection is None
                else local_price * float(fx_selection.rates_by_date[trade_date])
            )
            for trade_date, local_price in local_price_series[instrument_id].items()
        }
    candidate_quality_issues = list(
        db.scalars(
            select(DataQualityIssue)
            .where(
                DataQualityIssue.status == "OPEN",
                DataQualityIssue.symbol.in_(symbols),
                DataQualityIssue.dataset.in_(["cn_a_daily_bars", "cn_a_adj_factors"]),
            )
            .order_by(DataQualityIssue.created_at.asc(), DataQualityIssue.id.asc())
        )
    )
    open_quality_issues = [
        issue
        for issue in candidate_quality_issues
        if issue.market is None
        or any(
            position.symbol == issue.symbol and issue.market in _market_aliases(position.market)
            for position in aggregated.values()
        )
    ]
    findings.extend(
        {
            "code": "open_data_quality_issue",
            "severity": issue.severity,
            "issue_id": issue.id,
            "instrument_id": next(
                (
                    instrument_id
                    for instrument_id, position in aggregated.items()
                    if position.symbol == issue.symbol
                    and (issue.market is None or issue.market in _market_aliases(position.market))
                ),
                None,
            ),
            "message": issue.description,
        }
        for issue in open_quality_issues
    )
    lineage["data_quality_issue_ids"] = [issue.id for issue in open_quality_issues]
    if (as_of - common_dates[-1]).days > 7:
        findings.append(
            {
                "code": "stale_common_price_window",
                "severity": "warning",
                "latest_trade_date": common_dates[-1].isoformat(),
                "message": "共同价格窗口超过 7 个自然日未更新，本次只能用于人工审阅。",
            }
        )
    prices = pd.DataFrame(
        {
            instrument_id: [price_series[instrument_id][trade_date] for trade_date in common_dates]
            for instrument_id in instrument_ids
        },
        index=common_dates,
    )
    cash = ZERO
    cash_rows: list[dict[str, object]] = []
    for account in accounts:
        fx_selection = fx_history_by_currency.get(account.currency)
        fx_rate = Decimal("1") if fx_selection is None else fx_selection.rates_by_date[as_of]
        cash_balance_base = account.cash_balance * fx_rate
        cash += cash_balance_base
        cash_rows.append(
            {
                "account_id": account.id,
                "currency": account.currency,
                "cash_balance": str(account.cash_balance),
                "fx_rate": str(fx_rate),
                "fx_rate_record_id": (
                    None if fx_selection is None else fx_selection.records_by_date[as_of].id
                ),
                "cash_balance_base": str(cash_balance_base),
            }
        )
    holding_rows: list[dict[str, object]] = []
    market_values: dict[str, Decimal] = {}
    risky_value = ZERO
    for instrument_id in instrument_ids:
        position = aggregated[instrument_id]
        latest_local_price = Decimal(str(local_price_series[instrument_id][common_dates[-1]]))
        fx_selection = fx_history_by_currency.get(position.currency)
        current_fx_rate = (
            Decimal("1") if fx_selection is None else fx_selection.rates_by_date[as_of]
        )
        latest_price = latest_local_price * current_fx_rate
        market_value_local = position.quantity * latest_local_price
        market_value = market_value_local * current_fx_rate
        market_values[instrument_id] = market_value
        risky_value += market_value
        holding_rows.append(
            {
                "instrument_id": instrument_id,
                "market": position.market,
                "symbol": position.symbol,
                "industry": position.industry,
                "currency": position.currency,
                "quantity": str(position.quantity),
                "price_local": str(latest_local_price),
                "price": str(latest_price),
                "fx_rate": str(current_fx_rate),
                "fx_rate_record_id": (
                    None if fx_selection is None else fx_selection.records_by_date[as_of].id
                ),
                "market_value_local": str(market_value_local),
                "market_value": str(market_value),
            }
        )
    total_equity = cash + risky_value
    if total_equity <= ZERO:
        raise RiskAnalyticsError("组合总权益必须大于 0。")
    weights = {
        instrument_id: float(market_value / total_equity)
        for instrument_id, market_value in market_values.items()
    }
    try:
        result = calculate_covariance_risk(
            prices=prices,
            weights=weights,
            total_equity=float(total_equity),
            minimum_observations=minimum_observations,
        )
    except CovarianceRiskError as exc:
        raise RiskAnalyticsError(str(exc)) from exc
    try:
        current_historical_tail = calculate_historical_tail_risk(
            prices=prices,
            weights=weights,
            total_equity=float(total_equity),
            minimum_observations=minimum_observations,
        )
        target_historical_tail = None
        target_weights: dict[str, float] | None = None
        if target is not None:
            target_weights = {instrument_id: 0.0 for instrument_id in instrument_ids}
            target_positions = list(
                db.scalars(
                    select(TargetPosition).where(TargetPosition.target_portfolio_id == target.id)
                )
            )
            for target_position in target_positions:
                if target_position.instrument_id not in target_weights:
                    raise RiskAnalyticsError("目标组合证券未被历史模拟价格矩阵完整覆盖。")
                target_weights[target_position.instrument_id] = float(target_position.target_weight)
            target_historical_tail = calculate_historical_tail_risk(
                prices=prices,
                weights=target_weights,
                total_equity=float(total_equity),
                minimum_observations=minimum_observations,
            )
    except HistoricalSimulationError as exc:
        raise RiskAnalyticsError(str(exc)) from exc
    historical_tail_risk = {
        "model_version": current_historical_tail.model_version,
        "current": historical_tail_risk_payload(current_historical_tail),
        "target": (
            historical_tail_risk_payload(target_historical_tail)
            if target_historical_tail is not None
            else None
        ),
    }
    try:
        current_forward_scenarios = calculate_forward_scenario_risk(
            prices=prices,
            weights=weights,
            annualized_covariance=result.covariance,
            total_equity=float(total_equity),
            minimum_observations=minimum_observations,
        )
        target_forward_scenarios = (
            calculate_forward_scenario_risk(
                prices=prices,
                weights=target_weights,
                annualized_covariance=result.covariance,
                total_equity=float(total_equity),
                minimum_observations=minimum_observations,
            )
            if target_weights is not None
            else None
        )
    except ForwardScenarioRiskError as exc:
        raise RiskAnalyticsError(str(exc)) from exc
    forward_scenario_risk = {
        "model_version": current_forward_scenarios.model_version,
        "current": forward_scenario_risk_payload(current_forward_scenarios),
        "target": (
            forward_scenario_risk_payload(target_forward_scenarios)
            if target_forward_scenarios is not None
            else None
        ),
    }
    factor_analysis = _build_target_factor_analysis(
        db,
        user_id=user_id,
        target=target,
        covered_instrument_ids=instrument_ids,
        asset_covariance=result.covariance,
        total_equity=float(total_equity),
    )
    for row in holding_rows:
        row["weight"] = str(weights[str(row["instrument_id"])])

    fx_rate_record_ids = sorted(
        {
            record.id
            for selection in fx_history_by_currency.values()
            for record in selection.records_by_date.values()
        }
    )
    fx_history_lineage = [
        {
            "currency": currency,
            "base_currency": selection.base_currency,
            "provider_code": selection.provider_code,
            "conversion_method": selection.conversion_method,
            "max_age_days": selection.max_age_days,
            "target_date_count": len(selection.rates_by_date),
            "source_rate_dates": [
                rate_date.isoformat()
                for rate_date in sorted(set(selection.source_rate_dates_by_date.values()))
            ],
            "record_ids": sorted({record.id for record in selection.records_by_date.values()}),
        }
        for currency, selection in sorted(fx_history_by_currency.items())
    ]
    corporate_action_state = freeze_corporate_action_state(
        db,
        portfolio_id=portfolio.id,
        account_ids=[account.id for account in accounts],
        as_of=as_of,
        instrument_ids=instrument_ids,
    )
    data_lineage = {
        **lineage,
        "account_ids": [account.id for account in accounts],
        "window_dates": [trade_date.isoformat() for trade_date in common_dates],
        "cash": str(cash),
        "cash_by_account": cash_rows,
        "base_currency": portfolio.base_currency,
        "price_matrix_currency": portfolio.base_currency,
        "fx_max_age_days": max(
            (selection.max_age_days for selection in fx_history_by_currency.values()),
            default=MAX_FX_RATE_AGE_DAYS,
        ),
        "fx_histories": fx_history_lineage,
        "fx_rate_record_ids": fx_rate_record_ids,
        "target_portfolio_id": target.id if target is not None else None,
        "covered_instrument_ids": instrument_ids,
        "daily_bar_dataset": dataset_evidence,
        "adjustment_factor_dataset": adjustment_evidence,
        "corporate_action_dataset": corporate_action_product_evidence,
        "corporate_action_state": corporate_action_state,
        "factor_risk": factor_analysis["lineage"],
        "historical_tail_risk": {
            "model_version": current_historical_tail.model_version,
            "return_semantics": "fixed_weights_daily_rebalanced",
            "confidence_level": 0.95,
            "has_target_projection": target_historical_tail is not None,
        },
        "forward_scenario_risk": {
            "model_version": current_forward_scenarios.model_version,
            "horizon_days": current_forward_scenarios.horizon_days,
            "paths_per_engine": current_forward_scenarios.paths_per_engine,
            "total_path_count": current_forward_scenarios.total_path_count,
            "block_length": current_forward_scenarios.block_length,
            "student_t_degrees_of_freedom": (
                current_forward_scenarios.student_t_degrees_of_freedom
            ),
            "drift_assumption": current_forward_scenarios.drift_assumption,
            "return_semantics": current_forward_scenarios.return_semantics,
            "seed": current_forward_scenarios.seed,
            "has_target_projection": target_forward_scenarios is not None,
        },
    }
    input_hash = _canonical_hash(
        {
            "portfolio_id": portfolio.id,
            "as_of": as_of.isoformat(),
            "lookback_days": lookback_days,
            "minimum_observations": minimum_observations,
            "holdings": holding_rows,
            "findings": findings,
            "data_lineage": data_lineage,
            "model_version": result.model_version,
            "factor_analysis": factor_analysis,
            "historical_tail_risk": historical_tail_risk,
            "forward_scenario_risk": forward_scenario_risk,
        }
    )
    existing = db.scalar(
        select(RiskSnapshot).where(
            RiskSnapshot.portfolio_id == portfolio.id,
            RiskSnapshot.as_of == as_of,
            RiskSnapshot.model_version == result.model_version,
            RiskSnapshot.input_hash == input_hash,
        )
    )
    if existing is not None:
        return existing

    snapshot = RiskSnapshot(
        user_id=user_id,
        portfolio_id=portfolio.id,
        target_portfolio_id=target.id if target is not None else None,
        as_of=as_of,
        window_start=common_dates[0],
        window_end=common_dates[-1],
        lookback_days=lookback_days,
        minimum_observations=minimum_observations,
        observation_count=result.observation_count,
        model_version=result.model_version,
        status="review" if findings else "ready",
        input_hash=input_hash,
        dataset_snapshot_id=dataset_reference.snapshot_id,
        dataset_release_id=dataset_reference.release_id,
        dataset_read_mode=dataset_reference.read_mode,
        dataset_query_summary=dataset_evidence,
        total_equity=total_equity,
        annualized_volatility=Decimal(str(result.annualized_volatility)),
        daily_var_95=Decimal(str(result.daily_var_95)),
        daily_expected_shortfall_95=Decimal(str(result.daily_expected_shortfall_95)),
        concentration_hhi=Decimal(str(result.concentration_hhi)),
        factor_model_release_id=factor_analysis["factor_model_release_id"],
        factor_model_code=factor_analysis["factor_model_code"],
        factor_risk_status=str(factor_analysis["status"]),
        factor_regression_weight_scheme=factor_analysis["regression_weight_scheme"],
        factor_categorical_control_statuses=factor_analysis["categorical_control_statuses"],
        factor_categorical_control_schemes=factor_analysis["categorical_control_schemes"],
        factor_industry_control_status=str(factor_analysis["industry_control_status"]),
        factor_industry_classification_scheme=factor_analysis["industry_classification_scheme"],
        factor_return_observation_count=int(factor_analysis["return_observation_count"]),
        factor_annualized_volatility=(
            Decimal(str(factor_analysis["annualized_volatility"]))
            if factor_analysis["annualized_volatility"] is not None
            else None
        ),
        factor_reference_annualized_volatility=(
            Decimal(str(factor_analysis["reference_annualized_volatility"]))
            if factor_analysis["reference_annualized_volatility"] is not None
            else None
        ),
        factor_explained_variance_ratio=(
            Decimal(str(factor_analysis["explained_variance_ratio"]))
            if factor_analysis["explained_variance_ratio"] is not None
            else None
        ),
        specific_risk_model_version=factor_analysis["specific_risk_model_version"],
        specific_risk_status=str(factor_analysis["specific_risk_status"]),
        specific_annualized_volatility=(
            Decimal(str(factor_analysis["specific_annualized_volatility"]))
            if factor_analysis["specific_annualized_volatility"] is not None
            else None
        ),
        modeled_annualized_volatility=(
            Decimal(str(factor_analysis["modeled_annualized_volatility"]))
            if factor_analysis["modeled_annualized_volatility"] is not None
            else None
        ),
        modeled_explained_variance_ratio=(
            Decimal(str(factor_analysis["modeled_explained_variance_ratio"]))
            if factor_analysis["modeled_explained_variance_ratio"] is not None
            else None
        ),
        portfolio_factor_exposures=dict(factor_analysis["exposures"]),
        factor_contributions=list(factor_analysis["contributions"]),
        specific_contributions=list(factor_analysis["specific_contributions"]),
        factor_covariance=dict(factor_analysis["covariance"]),
        factor_correlation=dict(factor_analysis["correlation"]),
        holdings=holding_rows,
        contributions=[
            {
                "instrument_id": contribution.asset_id,
                "weight": str(contribution.weight),
                "annualized_volatility": str(contribution.annualized_volatility),
                "variance_contribution": str(contribution.variance_contribution),
            }
            for contribution in result.contributions
        ],
        covariance=result.covariance,
        correlation=result.correlation,
        historical_tail_risk=historical_tail_risk,
        forward_scenario_risk=forward_scenario_risk,
        findings=findings,
        data_lineage=data_lineage,
    )
    try:
        with db.begin_nested():
            db.add(snapshot)
            db.flush()
    except IntegrityError as exc:
        concurrent_snapshot = db.scalar(
            select(RiskSnapshot).where(
                RiskSnapshot.portfolio_id == portfolio.id,
                RiskSnapshot.as_of == as_of,
                RiskSnapshot.model_version == result.model_version,
                RiskSnapshot.input_hash == input_hash,
            )
        )
        if concurrent_snapshot is not None:
            return concurrent_snapshot
        raise RiskAnalyticsError("风险快照写入冲突，请刷新后重试。") from exc
    write_audit(
        db,
        action="risk.snapshot_created",
        entity_type="risk_snapshot",
        entity_id=snapshot.id,
        user_id=user_id,
        message="组合协方差、历史尾部与前瞻情景风险快照已生成。",
        details={
            "portfolio_id": portfolio.id,
            "target_portfolio_id": target.id if target is not None else None,
            "as_of": as_of.isoformat(),
            "model_version": MODEL_VERSION,
            "status": snapshot.status,
            "observation_count": snapshot.observation_count,
            "input_hash": snapshot.input_hash,
            "dataset_snapshot_id": snapshot.dataset_snapshot_id,
            "dataset_release_id": snapshot.dataset_release_id,
            "dataset_read_mode": snapshot.dataset_read_mode,
        },
    )
    db.flush()
    db.refresh(snapshot)
    return snapshot


def _build_target_factor_analysis(
    db: Session,
    *,
    user_id: str,
    target: TargetPortfolio | None,
    covered_instrument_ids: list[str],
    asset_covariance: dict[str, dict[str, float]],
    total_equity: float,
) -> dict[str, Any]:
    unavailable: dict[str, Any] = {
        "status": "not_applicable",
        "factor_model_release_id": None,
        "factor_model_code": None,
        "regression_weight_scheme": None,
        "categorical_control_statuses": {},
        "categorical_control_schemes": {},
        "industry_control_status": "not_applicable",
        "industry_classification_scheme": None,
        "return_observation_count": 0,
        "annualized_volatility": None,
        "reference_annualized_volatility": None,
        "explained_variance_ratio": None,
        "specific_risk_model_version": None,
        "specific_risk_status": "not_applicable",
        "specific_annualized_volatility": None,
        "modeled_annualized_volatility": None,
        "modeled_explained_variance_ratio": None,
        "exposures": {},
        "contributions": [],
        "specific_contributions": [],
        "covariance": {},
        "correlation": {},
        "lineage": {
            "scope": "target_portfolio",
            "target_portfolio_id": target.id if target is not None else None,
            "reason": "risk_snapshot_has_no_target",
        },
    }
    if target is None or target.risk_budget_id is None:
        return unavailable
    risk_budget = db.get(RiskBudget, target.risk_budget_id)
    if risk_budget is None:
        raise RiskAnalyticsError("目标组合引用的风险预算不存在。")
    model_code = risk_budget.factor_model_code
    unavailable["factor_model_code"] = model_code
    unavailable["lineage"]["factor_model_code"] = model_code
    if not risk_budget.enforce_factor_limits:
        unavailable["lineage"]["reason"] = "factor_limits_disabled"
        return unavailable
    if model_code in FACTOR_MODEL_CODES:
        unavailable["lineage"]["reason"] = "built_in_model_has_no_factor_return_history"
        return unavailable
    release = get_factor_model_release_by_code(
        db,
        owner_user_id=user_id,
        model_code=model_code,
    )
    if release is None:
        raise RiskAnalyticsError("目标组合引用的研究因子模型不存在或不属于当前用户。")
    factor_codes = sorted(
        str(item["code"])
        for item in release.factor_definitions
        if isinstance(item, dict) and item.get("code")
    )
    target_positions = list(
        db.scalars(
            select(TargetPosition)
            .where(TargetPosition.target_portfolio_id == target.id)
            .order_by(TargetPosition.id.asc())
        )
    )
    target_position_ids = [position.id for position in target_positions]
    exposure_rows = list(
        db.scalars(
            select(TargetPositionFactorExposure)
            .where(TargetPositionFactorExposure.target_position_id.in_(target_position_ids))
            .order_by(
                TargetPositionFactorExposure.target_position_id.asc(),
                TargetPositionFactorExposure.factor_code.asc(),
            )
        )
    )
    rows_by_position: dict[str, dict[str, TargetPositionFactorExposure]] = {}
    for row in exposure_rows:
        if row.model_code != model_code:
            raise RiskAnalyticsError("目标组合冻结的因子模型代码与风险预算不一致。")
        rows_by_position.setdefault(row.target_position_id, {})[row.factor_code] = row
    portfolio_exposures = {factor_code: 0.0 for factor_code in factor_codes}
    target_weights = {instrument_id: 0.0 for instrument_id in covered_instrument_ids}
    exposure_record_ids: list[str] = []
    for position in target_positions:
        position_exposures = rows_by_position.get(position.id, {})
        if set(position_exposures) != set(factor_codes):
            raise RiskAnalyticsError(
                f"目标证券 {position.market}/{position.symbol} 的冻结因子载荷不完整。"
            )
        weight = float(position.target_weight)
        target_weights[position.instrument_id] = weight
        for factor_code in factor_codes:
            row = position_exposures[factor_code]
            portfolio_exposures[factor_code] += weight * float(row.exposure)
            exposure_record_ids.append(row.factor_exposure_record_id)
    covariance_payload: dict[str, object] = dict(asset_covariance)
    try:
        target_asset_risk = project_covariance_risk(
            covariance=covariance_payload,
            weights=target_weights,
            total_equity=total_equity,
        )
    except CovarianceRiskError as exc:
        raise RiskAnalyticsError(f"目标组合协方差投影失败：{exc}") from exc
    lineage = {
        "scope": "target_portfolio",
        "target_portfolio_id": target.id,
        "risk_budget_id": risk_budget.id,
        "factor_model_code": model_code,
        "factor_model_release_id": release.id,
        "factor_model_release_hash": release.source_hash,
        "factor_return_model_version": release.factor_return_model_version,
        "factor_covariance_model_version": (release.factor_covariance_model_version),
        "regression_weight_scheme": release.regression_weight_scheme,
        "categorical_control_statuses": (release.categorical_control_statuses),
        "categorical_control_schemes": release.categorical_control_schemes,
        "industry_control_status": release.industry_control_status,
        "industry_classification_scheme": (release.industry_classification_scheme),
        "specific_risk_model_version": release.specific_risk_model_version,
        "specific_risk_status": release.specific_risk_status,
        "factor_exposure_record_ids": sorted(exposure_record_ids),
        "target_asset_annualized_volatility": (target_asset_risk.annualized_volatility),
    }
    if release.factor_risk_status != "ready":
        return {
            **unavailable,
            "status": "insufficient",
            "factor_model_release_id": release.id,
            "factor_model_code": model_code,
            "regression_weight_scheme": release.regression_weight_scheme,
            "categorical_control_statuses": (release.categorical_control_statuses),
            "categorical_control_schemes": (release.categorical_control_schemes),
            "industry_control_status": release.industry_control_status,
            "industry_classification_scheme": (release.industry_classification_scheme),
            "specific_risk_model_version": release.specific_risk_model_version,
            "specific_risk_status": release.specific_risk_status,
            "exposures": portfolio_exposures,
            "reference_annualized_volatility": (target_asset_risk.annualized_volatility),
            "lineage": {
                **lineage,
                "reason": "factor_return_history_insufficient",
                "findings": release.factor_risk_findings,
            },
        }
    try:
        projected = project_factor_risk(
            covariance=release.factor_covariance,
            exposures=portfolio_exposures,
            total_annualized_variance=(target_asset_risk.annualized_volatility**2),
        )
    except FactorRiskModelError as exc:
        raise RiskAnalyticsError(f"目标组合因子风险投影失败：{exc}") from exc
    specific_risk_status = release.specific_risk_status
    specific_annualized_volatility: float | None = None
    modeled_annualized_volatility: float | None = None
    modeled_explained_variance_ratio: float | None = None
    specific_contributions: list[dict[str, object]] = []
    target_instrument_weights = {
        position.instrument_id: float(position.target_weight) for position in target_positions
    }
    position_by_instrument_id = {position.instrument_id: position for position in target_positions}
    if specific_risk_status == "ready":
        missing_specific_risk = sorted(
            set(target_instrument_weights) - set(release.annualized_specific_volatility)
        )
        if missing_specific_risk:
            specific_risk_status = "insufficient"
            lineage["specific_risk_reason"] = "target_specific_risk_incomplete"
            lineage["missing_specific_risk_instrument_ids"] = missing_specific_risk
        else:
            try:
                specific_projection = project_factor_specific_risk(
                    factor_annualized_variance=projected.annualized_variance,
                    specific_annualized_volatility={
                        instrument_id: float(release.annualized_specific_volatility[instrument_id])
                        for instrument_id in target_instrument_weights
                    },
                    instrument_weights=target_instrument_weights,
                    total_annualized_variance=(target_asset_risk.annualized_volatility**2),
                )
            except FactorRiskModelError as exc:
                raise RiskAnalyticsError(f"目标组合特异风险投影失败：{exc}") from exc
            specific_annualized_volatility = specific_projection.specific_annualized_volatility
            modeled_annualized_volatility = specific_projection.modeled_annualized_volatility
            modeled_explained_variance_ratio = specific_projection.modeled_explained_variance_ratio
            specific_contributions = [
                {
                    "instrument_id": contribution.instrument_id,
                    "market": position_by_instrument_id[contribution.instrument_id].market,
                    "symbol": position_by_instrument_id[contribution.instrument_id].symbol,
                    "weight": contribution.weight,
                    "annualized_specific_volatility": (contribution.annualized_specific_volatility),
                    "annualized_specific_variance": (contribution.annualized_specific_variance),
                    "specific_variance_contribution": (contribution.specific_variance_contribution),
                    "modeled_variance_contribution": (contribution.modeled_variance_contribution),
                }
                for contribution in specific_projection.specific_contributions
            ]
    elif specific_risk_status == "insufficient":
        lineage["specific_risk_reason"] = "release_specific_risk_insufficient"
    return {
        "status": "ready",
        "factor_model_release_id": release.id,
        "factor_model_code": model_code,
        "regression_weight_scheme": release.regression_weight_scheme,
        "categorical_control_statuses": (release.categorical_control_statuses),
        "categorical_control_schemes": release.categorical_control_schemes,
        "industry_control_status": release.industry_control_status,
        "industry_classification_scheme": (release.industry_classification_scheme),
        "return_observation_count": release.factor_return_observation_count,
        "annualized_volatility": projected.annualized_volatility,
        "reference_annualized_volatility": (target_asset_risk.annualized_volatility),
        "explained_variance_ratio": projected.explained_variance_ratio,
        "specific_risk_model_version": release.specific_risk_model_version,
        "specific_risk_status": specific_risk_status,
        "specific_annualized_volatility": specific_annualized_volatility,
        "modeled_annualized_volatility": modeled_annualized_volatility,
        "modeled_explained_variance_ratio": (modeled_explained_variance_ratio),
        "exposures": portfolio_exposures,
        "contributions": [
            {
                "factor_code": contribution.factor_code,
                "exposure": contribution.exposure,
                "marginal_variance": contribution.marginal_variance,
                "variance_contribution": contribution.variance_contribution,
            }
            for contribution in projected.contributions
        ],
        "specific_contributions": specific_contributions,
        "covariance": release.factor_covariance,
        "correlation": release.factor_correlation,
        "lineage": lineage,
    }


def list_portfolio_risk_snapshots(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[RiskSnapshot]:
    statement = select(RiskSnapshot).where(RiskSnapshot.user_id == user_id)
    if portfolio_id is not None:
        statement = statement.where(RiskSnapshot.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            statement.order_by(
                RiskSnapshot.as_of.desc(),
                RiskSnapshot.created_at.desc(),
            ).limit(limit)
        )
    )


def _aggregate_positions(
    positions: list[Position],
) -> dict[str, AggregatedPosition]:
    aggregated: dict[str, AggregatedPosition] = {}
    for position in positions:
        instrument_id = position.instrument_id
        if instrument_id is None:
            continue
        existing = aggregated.get(instrument_id)
        if existing is None:
            aggregated[instrument_id] = AggregatedPosition(
                market=position.market,
                symbol=position.symbol,
                industry=position.industry,
                quantity=position.quantity,
            )
        else:
            existing.quantity += position.quantity
    return aggregated


def _build_adjusted_price_series(
    *,
    instrument_ids: list[str],
    selected_dates: set[date],
    bars: Sequence[RiskDailyBarLike],
    factors: Sequence[RiskAdjustmentFactorLike],
) -> tuple[
    dict[str, dict[date, float]],
    list[dict[str, object]],
    dict[str, object],
]:
    bars_by_instrument: dict[str, list[RiskDailyBarLike]] = defaultdict(list)
    for bar in bars:
        if bar.instrument_id is not None:
            bars_by_instrument[bar.instrument_id].append(bar)
    latest_factors: dict[
        tuple[str, str, date],
        RiskAdjustmentFactorLike,
    ] = {}
    for factor in factors:
        if factor.instrument_id is not None:
            latest_factors[(factor.provider_id, factor.instrument_id, factor.trade_date)] = factor

    series_by_instrument: dict[str, dict[date, float]] = {}
    findings: list[dict[str, object]] = []
    bar_ids: list[str] = []
    factor_ids: list[str] = []
    factor_hashes: list[str] = []
    for instrument_id in instrument_ids:
        instrument_bars = [
            bar
            for bar in bars_by_instrument.get(instrument_id, [])
            if bar.trade_date in selected_dates
        ]
        factor_rows = [
            latest_factors.get((bar.provider_id, instrument_id, bar.trade_date))
            for bar in instrument_bars
        ]
        factor_ids.extend(factor.id for factor in factor_rows if factor is not None)
        factor_hashes.extend(factor.source_hash for factor in factor_rows if factor is not None)
        has_valid_factors = all(
            factor is not None and factor.adj_factor > ZERO for factor in factor_rows
        )
        if has_valid_factors:
            latest_factor = factor_rows[-1]
            assert latest_factor is not None
            normalization = latest_factor.adj_factor
            series = {
                bar.trade_date: float(
                    adjust_price(
                        bar.close,
                        factor=factor.adj_factor,
                        mode="qfq",
                        anchor_factor=normalization,
                    )
                )
                for bar, factor in zip(
                    instrument_bars,
                    factor_rows,
                    strict=True,
                )
                if factor is not None
            }
        else:
            series = {bar.trade_date: float(bar.close) for bar in instrument_bars}
            findings.append(
                {
                    "code": (
                        "invalid_adjustment_factor_fallback"
                        if all(factor is not None for factor in factor_rows)
                        else "unadjusted_price_fallback"
                    ),
                    "severity": "warning",
                    "instrument_id": instrument_id,
                    "message": "复权因子覆盖不完整，本次仅作审阅参考，不能用于自动风险门禁。",
                }
            )
        series_by_instrument[instrument_id] = series
        bar_ids.extend(bar.id for bar in instrument_bars)
    return (
        series_by_instrument,
        findings,
        {
            "daily_bar_ids": sorted(bar_ids),
            "adjustment_factor_ids": sorted(factor_ids),
            "adjustment_factor_hashes": sorted(factor_hashes),
            "price_adjustment_mode": "qfq",
            "price_adjustment_policy": PRICE_ADJUSTMENT_POLICY_VERSION,
        },
    )


def _market_aliases(market: str) -> set[str]:
    normalized = market.upper()
    if normalized in {"CN", "CN_A"}:
        return {"CN", "CN_A"}
    return {normalized}


def _canonical_hash(payload: dict[str, object]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
