"""通过公开组合视图、信号 mapper 和事件引擎执行固定合成情景。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.execution_identity import content_hash
from app.domain.fixed_backtest import (
    ARTIFACT_KIND,
    NATIVE_LIMIT,
    REAL_MARKET_POLICY,
    BacktestDrawdownEpisode,
    BacktestOverviewPoint,
    BacktestRiskSummary,
    FixedBacktestCreate,
    FixedBacktestOverview,
    RealMarketSnapshot,
)
from app.domain.strategy_comparison import StrategyRelativeReturns
from app.domain.strategy_routing import ResearchReturnDistribution

if TYPE_CHECKING:
    from wealth_quant.backtest import BacktestRunRequest


def prepare(
    payload: Mapping[str, object],
    setup: FixedBacktestCreate,
    *,
    source_run_id: str,
    artifact_hash: str,
    strategy_name: str,
    strategy_version: str,
    market: RealMarketSnapshot | None = None,
) -> BacktestRunRequest:
    from wealth_quant.backtest import (
        BacktestDataReference,
        BacktestExecutionAssumptions,
        BacktestRuleScopeBinding,
        BacktestRunRequest,
        BacktestSpec,
        DeterministicSignalOrderMapper,
        MarketBar,
        RuleDrivenEventBacktestPolicy,
    )
    from wealth_quant.backtest.evaluation.execution_scenarios import (
        BacktestExecutionScenario,
        ScenarioDrivenEventBacktestPolicy,
    )
    from wealth_quant.data import (
        Exchange,
        ListingBoard,
        Market,
        SecurityType,
        TradingRuleScope,
        official_trading_rule_book,
    )
    from wealth_quant.data.reference.security_master import HistoryMode
    from wealth_quant.data.reference.trading_rules import (
        FeeAuthority,
        FeeCategory,
        FeeSide,
        TradingFeeVersion,
        TradingRuleBook,
        TradingRuleSourceEvidence,
    )
    from wealth_quant.strategy import PortfolioView, RunResult

    native = RunResult.from_dict(payload)
    signal = next((item for item in native.signals if str(item.signal_id) == setup.signal_id), None)
    if (
        native.failure is not None
        or signal is None
        or str(native.record_hash) != setup.expected_record_hash
    ):
        raise QuantGatewayInputError("请选择该次成功策略运行中的原生信号。")
    if signal.portfolio_hash is not None:
        raise QuantGatewayInputError("现金起步规格仅接收未绑定持仓或资金快照的策略信号。")
    if signal.decision.kind not in {"hold", "buy", "sell", "target_quantities"}:
        raise QuantGatewayInputError("固定回测支持保持、买卖和整数目标数量信号。")
    if set(signal.decision.values) - {setup.asset_id}:
        raise QuantGatewayInputError("所选信号的证券须与固定行情一致。")

    bar_rows = market.bars if market is not None else setup.bars
    dates = tuple(bar.trade_date for bar in bar_rows)
    start, end = dates[0], dates[-1]
    scope = TradingRuleScope(
        market=Market.MAINLAND_CHINA,
        exchange=Exchange.SSE,
        security_type=SecurityType.STOCK,
        listing_board=ListingBoard.MAIN,
        risk_warning=False,
    )
    known_at = signal.generated_at
    if market is not None and market.calendar_known_at > known_at:
        raise QuantGatewayInputError("固定交易日历或会话规则的可知时间晚于策略信号。")
    scenario = BacktestExecutionScenario(additional_delay_sessions=setup.additional_delay_sessions)
    zone = ZoneInfo("Asia/Shanghai")
    opening = time.fromisoformat(market.open_time) if market is not None else time(9, 30)
    intended_at = datetime.combine(start, opening, zone)
    actual_at = datetime.combine(scenario.execution_date(start, dates), opening, zone)
    try:
        if not signal.is_effective_at(actual_at):
            raise ValueError("信号在延迟后的开盘时点已失效。")
        cash = Decimal(setup.initial_cash)
        portfolio = PortfolioView(as_of=known_at, positions={}, cash={"CNY": cash}, exposures={})
        orders = DeterministicSignalOrderMapper().map_signals(
            signals=(signal,), execute_at=intended_at, current_positions={}
        )
        market_hash = "sha256:" + content_hash(
            market.model_dump(mode="json")
            if market is not None
            else {
                "profile": "synthetic_sse_main_v1",
                "asset_id": setup.asset_id,
                "bars": [bar.model_dump(mode="json") for bar in setup.bars],
            }
        )
        data = BacktestDataReference.from_dict(
            {
                "schema_version": "wealth-quant.backtest-data-reference/v1",
                "name": market.dataset_name if market is not None else "synthetic_market",
                "version_id": market.source.prices if market is not None else market_hash,
                "dataset_id": market.source.dataset_id if market is not None else market_hash,
            }
        )
        bars = tuple(
            MarketBar.from_data_row(
                data_input=data,
                primary_key={"symbol": setup.asset_id, "trade_date": bar.trade_date},
                asset_id=setup.asset_id,
                trade_date=bar.trade_date,
                open=Decimal(bar.open),
                close=Decimal(bar.close),
                upper_limit=Decimal(bar.upper_limit),
                lower_limit=Decimal(bar.lower_limit),
                volume=bar.volume,
            )
            for bar in bar_rows
        )
        fee = TradingFeeVersion(
            fee_code="archive_commission_assumption_v1"
            if market is not None
            else "synthetic_commission_v1",
            category=FeeCategory.BROKER_COMMISSION,
            authority=FeeAuthority.BROKER_AGREEMENT,
            scope=scope,
            side=FeeSide.BOTH,
            rate_bps=Decimal("3"),
            minimum_amount=Decimal("5"),
            currency="CNY",
            effective_from=start,
            effective_to=None,
            source=TradingRuleSourceEvidence(
                publisher="WealthOS 历史回测假设" if market is not None else "WealthOS 合成情景",
                title="模拟佣金假设",
                url=(
                    "https://example.invalid/wealth-os/archive-commission-assumption-v1"
                    if market is not None
                    else "https://example.invalid/wealth-os/synthetic-commission-v1"
                ),
                source_version=REAL_MARKET_POLICY
                if market is not None
                else "synthetic_sse_main_v1",
                published_at=known_at,
                known_at=known_at,
                ingested_at=known_at,
                history_mode=HistoryMode.COMPLETE,
            ),
        )
        official = official_trading_rule_book(extra_fees=(fee,))
        resolved = tuple(
            official.resolve(scope, effective_on=day, known_at=known_at) for day in dates
        )
        # 只冻结公开解析器为固定会话选中的版本，保持原生制品在宿主读取预算内。
        rules = {item.rule.rule_hash: item.rule for item in resolved}
        fees = {fee.fee_hash: fee for item in resolved for fee in item.fees}
        policy = RuleDrivenEventBacktestPolicy(
            rule_book=TradingRuleBook(rules=tuple(rules.values()), fees=tuple(fees.values())),
            scope_bindings=(
                BacktestRuleScopeBinding(
                    asset_id=setup.asset_id,
                    effective_from=start,
                    effective_to=None,
                    scope=scope,
                    known_at=known_at,
                    source_reference=data.dataset_id,
                ),
            ),
            known_at=known_at,
            assumptions=BacktestExecutionAssumptions(
                maximum_volume_participation=Decimal("0.10"),
                slippage_bps=Decimal("0"),
                impact_coefficient_bps=Decimal("0"),
                maximum_impact_bps=Decimal("0"),
            ),
        )
        spec = BacktestSpec(
            backtest_id=str(signal.signal_id),
            data_version_id=data.version_id,
            data_reference=data,
            strategy_name=strategy_name,
            strategy_version=strategy_version,
            start_date=start,
            end_date=end,
            initial_cash=portfolio.cash["CNY"],
            parameters={
                "source_run_id": source_run_id,
                "technical_run_id": str(native.run_id),
                "strategy_record_hash": str(native.record_hash),
                "source_artifact_hash": artifact_hash,
                "signal_id": str(signal.signal_id),
                "strategy_dataset_inputs": {
                    key: str(item) for key, item in signal.data_inputs.items()
                },
                "initial_portfolio_hash": str(portfolio.view_hash),
                "market_snapshot_hash": market_hash,
                "source_rule_book_hash": str(official.rule_book_hash),
                **(
                    {
                        "archived_market": {
                            **market.source.model_dump(mode="json"),
                            "session_rule_hash": market.session_rule_hash,
                            "open_time": market.open_time,
                            "price_basis": "unadjusted",
                        },
                    }
                    if market is not None
                    else {}
                ),
            },
        )
        request = BacktestRunRequest(
            spec=spec,
            bars=bars,
            orders=orders,
            execution_policy=ScenarioDrivenEventBacktestPolicy(
                rule_policy=policy, scenario=scenario
            ),
        )
        if market is None:
            return request
        from app.infrastructure.wealth_quant.backtest_market import bind_market

        return bind_market(request, market)
    except (TypeError, ValueError, LookupError) as error:
        raise QuantGatewayInputError(f"固定行情、信号或规则无法组成回测：{error}") from error


def verify_result(payload: Mapping[str, object]) -> None:
    from wealth_quant.backtest import BacktestResult

    try:
        BacktestResult.from_dict(payload)
    except (ValueError, TypeError, KeyError) as error:
        raise QuantGatewayArtifactError("回测结果未通过 WealthQuant 原生读回验证。") from error


def run(request: BacktestRunRequest, *, scratch: Path) -> dict[str, Any]:
    from wealth_quant.artifacts import ArtifactKind, LocalArtifactStore
    from wealth_quant.backtest import EventBacktester
    from wealth_quant.errors import WealthQuantError

    try:
        result = EventBacktester().run(request=request)
        with TemporaryDirectory(dir=scratch, prefix="backtest-") as directory:
            store = LocalArtifactStore(Path(directory), maximum_object_bytes=NATIVE_LIMIT)
            ref = store.put_json(
                ArtifactKind(ARTIFACT_KIND),
                result,
                created_at=request.execution_policy.known_at,
            )
            value = store.read_json(ref)
        if not isinstance(value, dict):
            raise ValueError("回测制品正文无效。")
        verify_result(value)
        return value
    except (WealthQuantError, OSError, ValueError, TypeError, KeyError, LookupError) as error:
        raise QuantGatewayArtifactError("回测执行或结果编码失败。") from error


def return_distribution(performance: Mapping[str, object]) -> ResearchReturnDistribution:
    from wealth_quant.backtest.account.accounting import BacktestPerformance
    from wealth_quant.backtest.evaluation.metrics import summarize_backtest_distribution

    result = summarize_backtest_distribution(BacktestPerformance.from_dict(performance))
    return ResearchReturnDistribution.model_validate(asdict(result))


def compare_returns(
    baseline: Mapping[str, object], variant: Mapping[str, object]
) -> StrategyRelativeReturns:
    try:
        from wealth_quant.backtest.account.accounting import BacktestPerformance
        from wealth_quant.backtest.evaluation.metrics import (
            summarize_backtest_relative_returns,
            summarize_backtest_returns,
        )
    except ImportError as error:
        from app.application.quant_gateway import QuantGatewayDependencyError

        raise QuantGatewayDependencyError(
            "固定回测对照需要对应的 WealthQuant 公共接口。"
        ) from error
    try:
        reference = BacktestPerformance.from_dict(baseline)
        performance = BacktestPerformance.from_dict(variant)
        baseline_result = summarize_backtest_returns(reference)
        result = summarize_backtest_relative_returns(performance, reference)
        assert result.mean_excess_return is not None
        return StrategyRelativeReturns(
            observations=result.observations,
            mean_net_return=result.mean_net_return,
            mean_baseline_return=baseline_result.mean_net_return,
            mean_excess_return=result.mean_excess_return,
        )
    except (TypeError, ValueError, KeyError, ArithmeticError) as error:
        raise QuantGatewayArtifactError("回测的逐日收益或对照会话未通过核对。") from error


def describe_overview(payload: Mapping[str, object]) -> FixedBacktestOverview:
    from wealth_quant.backtest import BacktestResult
    from wealth_quant.backtest.evaluation.metrics import (
        build_performance_metrics_report,
        summarize_backtest_returns,
    )

    try:
        result = BacktestResult.from_dict(payload)
        performance = result.performance
        points = []
        for equity, daily in zip(result.equity_curve, performance.daily, strict=True):
            if equity.trade_date != daily.trade_date or equity.total_equity != daily.closing_equity:
                raise ValueError("权益与逐日绩效的会话或收盘权益不同。")
            points.append(
                BacktestOverviewPoint(
                    trade_date=equity.trade_date,
                    total_equity=equity.total_equity,
                    return_rate=daily.return_rate,
                )
            )
        risk = None
        if len(performance.daily) >= 2:
            report = build_performance_metrics_report(performance)
            episode = (
                BacktestDrawdownEpisode(
                    peak_date=report.maximum_drawdown_peak_date,
                    trough_date=report.maximum_drawdown_trough_date,
                    recovery_date=report.recovery_date,
                )
                if report.maximum_drawdown
                else None
            )
            risk = BacktestRiskSummary(
                annualized_volatility=report.annualized_volatility,
                periods_per_year=report.policy.periods_per_year,
                observation_count=report.observation_count,
                report_hash=str(report.report_hash),
                policy_hash=str(report.policy.policy_hash),
                drawdown_episode=episode,
            )
        return FixedBacktestOverview.model_validate(
            {
                "request_hash": str(result.request_hash),
                "result_hash": str(result.result_hash),
                "performance_hash": str(performance.performance_hash),
                "currency": result.spec.base_currency,
                "total_return": performance.total_return,
                "maximum_drawdown": performance.maximum_drawdown,
                "return_summary": asdict(summarize_backtest_returns(performance)),
                "risk": risk,
                "points": points,
            }
        )
    except (ValueError, TypeError, ArithmeticError, KeyError) as error:
        raise QuantGatewayArtifactError("原生回测结果未通过总览契约校验。") from error
