"""将固定实验文件装配到 WealthQuant 的日频账户和市场环境验证入口。"""

import json
from dataclasses import asdict
from hashlib import sha256

from pydantic import TypeAdapter, ValidationError

from app.schemas.market_validation import (
    MarketValidationInput,
    MarketValidationRead,
    MarketValidationRequest,
)


def _validate_lifecycles(evidence: MarketValidationInput) -> None:
    bindings = {item.symbol: item for item in evidence.securities}
    if len(bindings) != len(evidence.securities):
        raise ValueError("时点证券名单出现重复代码。")
    exits = {row.asset_id: row for row in evidence.exit_actions}
    if len(exits) != len(evidence.exit_actions):
        raise ValueError("同一证券只允许一条已核验的终止持仓记录。")
    sessions = set(evidence.sessions)
    for symbol, exit_action in exits.items():
        binding = bindings.get(symbol)
        if (
            binding is None
            or binding.delist_on is None
            or exit_action.effective_on not in sessions
            or exit_action.effective_on < binding.delist_on
            or exit_action.available_on > exit_action.effective_on
        ):
            raise ValueError(f"{symbol} 的终止处置事件未与退市日期和交易日历对齐。")
    for row in evidence.decisions:
        for symbol in set().union(*(set(weights) for weights in row.targets.values())):
            security = bindings.get(symbol)
            if (
                security is None
                or security.list_on > row.trade_date
                or (security.delist_on is not None and security.delist_on <= row.trade_date)
            ):
                raise ValueError(f"{row.trade_date} 的策略目标 {symbol} 缺少当时的上市证据。")
    for quote in evidence.execution:
        binding = bindings.get(quote.symbol)
        if binding is None or quote.date not in sessions or quote.date < binding.list_on:
            raise ValueError(f"{quote.date} 的执行证据 {quote.symbol} 与时点日历不符。")
        delisted = binding.delist_on is not None and binding.delist_on <= quote.date
        if delisted != (quote.limit_rule == "delisted"):
            raise ValueError(f"{quote.date} 的证券 {quote.symbol} 退市状态不一致。")
        if delisted and quote.symbol not in exits:
            raise ValueError(f"{quote.symbol} 缺少固定退市处置。")


def market_validation_input_schema() -> dict[str, object]:
    from wealth_quant.backtest.evaluation.market_environment_validation import ValidationDecision

    schema = MarketValidationInput.model_json_schema()
    decision = TypeAdapter(ValidationDecision).json_schema()
    definitions = schema.setdefault("$defs", {})
    definitions.update(decision.pop("$defs", {}))
    definitions["MarketValidationDecision"]["properties"]["environment"] = decision["properties"][
        "environment"
    ]
    return schema


def run_market_validation(request: MarketValidationRequest) -> MarketValidationRead:
    import pandas as pd  # type: ignore[import-untyped]
    from wealth_quant.backtest.account.compatible_account import CompatibleAccountPolicy
    from wealth_quant.backtest.evaluation.market_environment_validation import (
        ValidationDecision,
        ValidationSettings,
        validate_market_environment,
    )
    from wealth_quant.backtest.execution.entitlements import EntitlementEvent
    from wealth_quant.data.reference.exit_terms import ExitAction, ExitInstruction

    evidence = request.evidence
    _validate_lifecycles(evidence)
    adapter = TypeAdapter(ValidationDecision)
    decisions = []
    for row in evidence.decisions:
        try:
            decisions.append(adapter.validate_python(row.model_dump(), extra="forbid"))
        except ValidationError as error:
            path = ".".join(map(str, error.errors(include_input=False)[0]["loc"]))
            raise ValueError(f"{row.trade_date} 的收盘证据字段 {path} 无效。") from None
    frame = pd.DataFrame(row.model_dump(exclude={"limit_rule"}) for row in evidence.execution)
    frame["date"] = pd.to_datetime(frame.date)
    frame["lifecycle_status"] = [
        "delisted" if row.limit_rule == "delisted" else "active" for row in evidence.execution
    ]
    for column in ("open", "close", "up_limit", "down_limit"):
        frame[column] = pd.to_numeric(frame[column], errors="raise")
    events = tuple(
        EntitlementEvent(**event.model_dump(), source_version=evidence.sources.corporate_actions)
        for event in evidence.corporate_actions
    )
    exits = tuple(
        ExitInstruction(
            **row.model_dump(exclude={"action"}),
            action=ExitAction(row.action),
            source_version=evidence.sources.lifecycle,
        )
        for row in evidence.exit_actions
    )
    limit = max(
        1,
        max(
            len(set().union(*(set(target) for target in row.targets.values()))) for row in decisions
        ),
    )
    account = CompatibleAccountPolicy(
        initial_cash=request.initial_cash,
        top_n=limit,
        lag_sessions=1,
        commission_rate=request.commission_rate,
        minimum_commission=request.minimum_commission,
        sell_tax_rate=request.sell_tax_rate,
        slippage_bps=request.slippage_bps,
        participation=request.participation,
        retry_exits=True,
        continuous_valuation=False,
    )
    result = validate_market_environment(
        sessions=evidence.sessions,
        decisions=decisions,
        execution=frame,
        events=events,
        exits=exits,
        account=account,
        settings=ValidationSettings(
            request.baseline,
            request.train_sessions,
            request.test_sessions,
            request.gap_sessions,
            request.good_day_return,
        ),
    )
    canonical = json.dumps(request.model_dump(mode="json"), sort_keys=True)
    return MarketValidationRead.model_validate(
        {
            **asdict(result),
            "input_sha256": sha256(canonical.encode()).hexdigest(),
            "sources": evidence.sources,
            "configuration": request.model_dump(exclude={"evidence"}),
        }
    )
