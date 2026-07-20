from copy import deepcopy
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.models import (
    InvestmentPolicy,
    Portfolio,
    RebalanceProposal,
    TargetPortfolio,
)
from app.services.market import get_instrument_by_market_symbol
from app.services.portfolio import get_portfolio
from app.services.transaction_costs import (
    DEFAULT_TRANSACTION_COSTS,
    TRANSACTION_COST_MODEL_VERSION,
)

ZERO = Decimal("0")
ONE = Decimal("1")

DEFAULT_ALLOWED_MARKETS = ["CN", "HK", "US"]
DEFAULT_MIN_CASH_WEIGHT = Decimal("0.05")
DEFAULT_MAX_CASH_WEIGHT = Decimal("1")
DEFAULT_MAX_POSITION_WEIGHT = Decimal("0.35")
DEFAULT_MAX_TURNOVER = Decimal("0.25")
DEFAULT_MIN_TRADE_WEIGHT = Decimal("0.01")


class InvestmentPolicyValidationError(ValueError):
    """投资政策输入不满足组合治理约束。"""


def create_investment_policy(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    name: str,
    effective_from: date,
    allowed_markets: list[str],
    min_cash_weight: Decimal,
    max_cash_weight: Decimal,
    max_position_weight: Decimal,
    max_turnover: Decimal,
    min_trade_weight: Decimal,
    transaction_costs: list[dict[str, object]] | None,
    rationale: str | None = None,
    benchmark_market: str | None = None,
    benchmark_symbol: str | None = None,
) -> InvestmentPolicy:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise InvestmentPolicyValidationError("未找到投资组合。")
    db.execute(select(Portfolio.id).where(Portfolio.id == portfolio_id).with_for_update())
    normalized_name = name.strip()
    if not normalized_name:
        raise InvestmentPolicyValidationError("投资政策名称不能为空。")
    if effective_from > now_china().date():
        raise InvestmentPolicyValidationError("投资政策生效日不能晚于当前日期。")
    normalized_markets = sorted(
        {market.strip().upper() for market in allowed_markets if market.strip()}
    )
    if not normalized_markets:
        raise InvestmentPolicyValidationError("投资政策至少需要一个允许市场。")
    _validate_policy_bounds(
        min_cash_weight=min_cash_weight,
        max_cash_weight=max_cash_weight,
        max_position_weight=max_position_weight,
        max_turnover=max_turnover,
        min_trade_weight=min_trade_weight,
    )
    normalized_costs = _normalize_transaction_costs(
        allowed_markets=normalized_markets,
        transaction_costs=(
            transaction_costs
            if transaction_costs is not None
            else _default_transaction_costs(normalized_markets)
        ),
    )
    normalized_benchmark_market = benchmark_market.strip().upper() if benchmark_market else None
    normalized_benchmark_symbol = benchmark_symbol.strip().upper() if benchmark_symbol else None
    if bool(normalized_benchmark_market) != bool(normalized_benchmark_symbol):
        raise InvestmentPolicyValidationError("绩效基准必须同时填写市场和证券代码。")
    benchmark_instrument = None
    if normalized_benchmark_market and normalized_benchmark_symbol:
        if normalized_benchmark_market not in normalized_markets:
            raise InvestmentPolicyValidationError("绩效基准市场必须属于投资政策允许市场。")
        benchmark_instrument = get_instrument_by_market_symbol(
            db,
            market_code=normalized_benchmark_market,
            symbol=normalized_benchmark_symbol,
        )
        if benchmark_instrument is None:
            raise InvestmentPolicyValidationError("未找到绩效基准的当前有效证券主数据。")

    latest_version = db.scalar(
        select(func.max(InvestmentPolicy.version)).where(
            InvestmentPolicy.portfolio_id == portfolio_id
        )
    )
    version = (latest_version or 0) + 1
    active_policies = list(
        db.scalars(
            select(InvestmentPolicy).where(
                InvestmentPolicy.portfolio_id == portfolio_id,
                InvestmentPolicy.status == "active",
            )
        )
    )
    for active_policy in active_policies:
        active_policy.status = "superseded"
    invalidated_at = now_china()
    db.execute(
        update(TargetPortfolio)
        .where(
            TargetPortfolio.portfolio_id == portfolio_id,
            TargetPortfolio.status == "active",
        )
        .values(status="policy_outdated", updated_at=invalidated_at)
    )
    db.execute(
        update(RebalanceProposal)
        .where(
            RebalanceProposal.portfolio_id == portfolio_id,
            RebalanceProposal.status.in_(("calculated", "review", "approved", "blocked")),
        )
        .values(status="superseded", updated_at=invalidated_at)
    )

    policy = InvestmentPolicy(
        user_id=user_id,
        portfolio=portfolio,
        name=normalized_name,
        version=version,
        status="active",
        effective_from=effective_from,
        allowed_markets=normalized_markets,
        min_cash_weight=min_cash_weight,
        max_cash_weight=max_cash_weight,
        max_position_weight=max_position_weight,
        max_turnover=max_turnover,
        min_trade_weight=min_trade_weight,
        benchmark_instrument_id=(
            benchmark_instrument.id if benchmark_instrument is not None else None
        ),
        benchmark_market=normalized_benchmark_market,
        benchmark_symbol=normalized_benchmark_symbol,
        transaction_costs=normalized_costs,
        rationale=rationale.strip() if rationale else None,
    )
    db.add(policy)
    db.flush()
    db.refresh(policy)
    return policy


def ensure_default_investment_policy(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    effective_from: date,
) -> InvestmentPolicy:
    existing = get_active_investment_policy(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        as_of=effective_from,
    )
    if existing is not None:
        return existing
    any_active_policy = db.scalar(
        select(InvestmentPolicy).where(
            InvestmentPolicy.user_id == user_id,
            InvestmentPolicy.portfolio_id == portfolio_id,
            InvestmentPolicy.status == "active",
        )
    )
    if any_active_policy is not None:
        raise InvestmentPolicyValidationError(
            "目标日早于当前投资政策生效日，请选择有效日期或先建立对应政策版本。"
        )
    return create_investment_policy(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        name="个人中低频默认政策",
        effective_from=effective_from,
        allowed_markets=DEFAULT_ALLOWED_MARKETS,
        min_cash_weight=DEFAULT_MIN_CASH_WEIGHT,
        max_cash_weight=DEFAULT_MAX_CASH_WEIGHT,
        max_position_weight=DEFAULT_MAX_POSITION_WEIGHT,
        max_turnover=DEFAULT_MAX_TURNOVER,
        min_trade_weight=DEFAULT_MIN_TRADE_WEIGHT,
        transaction_costs=[dict(profile) for profile in DEFAULT_TRANSACTION_COSTS],
        rationale=(
            "默认保留至少 5% 现金、单一证券不超过 35%、单次再平衡换手不超过 25%；"
            "费用参数为可编辑的保守估算，实盘前应按券商费率复核。"
        ),
    )


def get_active_investment_policy(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    as_of: date,
) -> InvestmentPolicy | None:
    return db.scalar(
        select(InvestmentPolicy)
        .where(
            InvestmentPolicy.user_id == user_id,
            InvestmentPolicy.portfolio_id == portfolio_id,
            InvestmentPolicy.status == "active",
            InvestmentPolicy.effective_from <= as_of,
        )
        .order_by(
            InvestmentPolicy.effective_from.desc(),
            InvestmentPolicy.version.desc(),
        )
    )


def list_investment_policies(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[InvestmentPolicy]:
    statement = (
        select(InvestmentPolicy)
        .where(InvestmentPolicy.user_id == user_id)
        .order_by(
            InvestmentPolicy.portfolio_id,
            InvestmentPolicy.version.desc(),
        )
        .limit(limit)
    )
    if portfolio_id is not None:
        statement = statement.where(InvestmentPolicy.portfolio_id == portfolio_id)
    return list(db.scalars(statement))


def _validate_policy_bounds(
    *,
    min_cash_weight: Decimal,
    max_cash_weight: Decimal,
    max_position_weight: Decimal,
    max_turnover: Decimal,
    min_trade_weight: Decimal,
) -> None:
    for label, value in (
        ("最低现金权重", min_cash_weight),
        ("最高现金权重", max_cash_weight),
        ("单一证券最高权重", max_position_weight),
        ("单次最高换手", max_turnover),
        ("最小调仓权重", min_trade_weight),
    ):
        if value < ZERO or value > ONE:
            raise InvestmentPolicyValidationError(f"{label}必须在 0 到 1 之间。")
    if min_cash_weight > max_cash_weight:
        raise InvestmentPolicyValidationError("最低现金权重不能高于最高现金权重。")
    if max_position_weight <= ZERO:
        raise InvestmentPolicyValidationError("单一证券最高权重必须大于 0。")


def _normalize_transaction_costs(
    *,
    allowed_markets: list[str],
    transaction_costs: list[dict[str, object]],
) -> list[dict[str, object]]:
    normalized: dict[str, dict[str, object]] = {}
    fields = (
        "commission_bps",
        "min_commission",
        "buy_tax_bps",
        "sell_tax_bps",
        "slippage_bps",
    )
    for profile in transaction_costs:
        market = str(profile.get("market", "")).strip().upper()
        if not market:
            raise InvestmentPolicyValidationError("交易成本参数必须指定市场。")
        if market in normalized:
            raise InvestmentPolicyValidationError(f"交易成本参数包含重复市场：{market}")
        if market not in allowed_markets:
            raise InvestmentPolicyValidationError(f"交易成本市场 {market} 不在允许市场中。")
        values: dict[str, object] = {"market": market}
        for field in fields:
            try:
                value = Decimal(str(profile.get(field, "")))
            except Exception as exc:
                raise InvestmentPolicyValidationError(
                    f"{market} 的 {field} 不是有效数字。"
                ) from exc
            upper_bound = Decimal("1000000") if field == "min_commission" else Decimal("1000")
            if value < ZERO or value > upper_bound:
                raise InvestmentPolicyValidationError(f"{market} 的 {field} 超出允许范围。")
            values[field] = str(value)
        model_version = profile.get("model_version")
        if model_version == TRANSACTION_COST_MODEL_VERSION:
            values.update(_normalize_v2_transaction_cost_profile(market, profile))
        normalized[market] = values
    missing = sorted(set(allowed_markets) - set(normalized))
    if missing:
        raise InvestmentPolicyValidationError(f"允许市场缺少交易成本参数：{','.join(missing)}")
    return [normalized[market] for market in sorted(normalized)]


def _normalize_v2_transaction_cost_profile(
    market: str,
    profile: dict[str, object],
) -> dict[str, object]:
    currency = str(profile.get("currency", "")).strip().upper()
    if len(currency) < 3:
        raise InvestmentPolicyValidationError(f"{market} 的费用币种不能为空。")
    components = profile.get("fee_components")
    if not isinstance(components, list):
        raise InvestmentPolicyValidationError(f"{market} 的 v2 成本模型缺少费用组件。")
    normalized_components: list[dict[str, object]] = []
    seen_codes: set[str] = set()
    for component in components:
        if not isinstance(component, dict):
            raise InvestmentPolicyValidationError(f"{market} 的费用组件格式无效。")
        code = str(component.get("code", "")).strip()
        name = str(component.get("name", "")).strip()
        if not code or not name:
            raise InvestmentPolicyValidationError(f"{market} 的费用组件缺少代码或名称。")
        if code in seen_codes:
            raise InvestmentPolicyValidationError(f"{market} 的费用组件代码重复：{code}")
        seen_codes.add(code)
        sides = sorted(
            {
                str(side).strip().lower()
                for side in component.get("sides", [])
                if str(side).strip().lower() in {"buy", "sell"}
            }
        )
        if not sides:
            raise InvestmentPolicyValidationError(f"{market} 的 {code} 缺少适用方向。")
        basis = str(component.get("basis", "")).strip()
        if basis not in {"notional", "quantity"}:
            raise InvestmentPolicyValidationError(f"{market} 的 {code} 计费基础无效。")
        rounding_mode = str(component.get("rounding_mode", "half_up"))
        if rounding_mode not in {"half_up", "ceiling"}:
            raise InvestmentPolicyValidationError(f"{market} 的 {code} 取整方式无效。")
        numeric_values: dict[str, str] = {}
        for field in ("rate", "minimum", "maximum", "rounding_increment"):
            try:
                value = Decimal(str(component.get(field, "0")))
            except Exception as exc:
                raise InvestmentPolicyValidationError(
                    f"{market} 的 {code}.{field} 不是有效数字。"
                ) from exc
            if value < ZERO or (field == "rounding_increment" and value <= ZERO):
                raise InvestmentPolicyValidationError(f"{market} 的 {code}.{field} 超出允许范围。")
            numeric_values[field] = str(value)
        maximum = Decimal(numeric_values["maximum"])
        minimum = Decimal(numeric_values["minimum"])
        if maximum > ZERO and maximum < minimum:
            raise InvestmentPolicyValidationError(f"{market} 的 {code} 费用上限不能低于下限。")
        normalized_components.append(
            {
                "code": code,
                "name": name,
                "category": str(component.get("category", "tax")),
                "sides": sides,
                "basis": basis,
                **numeric_values,
                "rounding_mode": rounding_mode,
            }
        )
    commission_fields: dict[str, str] = {}
    for field, default in (
        ("commission_per_unit", "0"),
        ("max_commission", "0"),
        ("commission_rounding_increment", "0.0001"),
    ):
        value = Decimal(str(profile.get(field, default)))
        if value < ZERO or (field == "commission_rounding_increment" and value <= ZERO):
            raise InvestmentPolicyValidationError(f"{market} 的 {field} 超出允许范围。")
        commission_fields[field] = str(value)
    maximum_commission = Decimal(commission_fields["max_commission"])
    minimum_commission = Decimal(str(profile.get("min_commission", "0")))
    if maximum_commission > ZERO and maximum_commission < minimum_commission:
        raise InvestmentPolicyValidationError(f"{market} 的单笔佣金上限不能低于最低佣金。")
    commission_rounding_mode = str(profile.get("commission_rounding_mode", "half_up"))
    if commission_rounding_mode not in {"half_up", "ceiling"}:
        raise InvestmentPolicyValidationError(f"{market} 的佣金取整方式无效。")
    result: dict[str, object] = {
        "model_version": TRANSACTION_COST_MODEL_VERSION,
        "currency": currency,
        **commission_fields,
        "commission_rounding_mode": commission_rounding_mode,
        "fee_components": normalized_components,
    }
    for field in ("effective_from", "source_as_of"):
        metadata_value = profile.get(field)
        if metadata_value:
            result[field] = str(metadata_value)
    source_urls = profile.get("source_urls", [])
    if isinstance(source_urls, list):
        result["source_urls"] = [str(item) for item in source_urls if str(item)]
    return result


def _default_transaction_costs(
    allowed_markets: list[str],
) -> list[dict[str, object]]:
    defaults: dict[str, dict[str, object]] = {}
    for profile in DEFAULT_TRANSACTION_COSTS:
        defaults[str(profile["market"])] = deepcopy(profile)
    result: list[dict[str, object]] = []
    for market in allowed_markets:
        result.append(
            deepcopy(
                defaults.get(
                    market,
                    {
                        "market": market,
                        "commission_bps": "0",
                        "min_commission": "0",
                        "buy_tax_bps": "0",
                        "sell_tax_bps": "0",
                        "slippage_bps": "0",
                    },
                )
            )
        )
    return result
