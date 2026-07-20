from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.models import (
    InvestmentPolicy,
    Portfolio,
    RebalanceProposal,
    RiskBudget,
    TargetPortfolio,
)
from app.risk.budget import (
    DEFAULT_FACTOR_EXPOSURE_MAX_AGE_DAYS,
    DEFAULT_FACTOR_LIMITS,
    DEFAULT_FACTOR_MODEL_CODE,
    DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
    DEFAULT_LIQUIDITY_LOOKBACK_DAYS,
    DEFAULT_MARKET_SHOCKS,
    DEFAULT_MAX_ANNUALIZED_VOLATILITY,
    DEFAULT_MAX_CONCENTRATION_HHI,
    DEFAULT_MAX_CURRENCY_WEIGHT,
    DEFAULT_MAX_DAILY_PARTICIPATION,
    DEFAULT_MAX_DAILY_VAR_RATIO,
    DEFAULT_MAX_INDUSTRY_WEIGHT,
    DEFAULT_MAX_PORTFOLIO_STRESS_LOSS,
    DEFAULT_MAX_POSITION_EXIT_DAYS,
    DEFAULT_MAX_POSITION_STRESS_CONTRIBUTION,
    FACTOR_MODEL_CODES,
)
from app.services.factor_model_releases import get_factor_model_release_by_code
from app.services.portfolio import get_portfolio

ZERO = Decimal("0")
ONE = Decimal("1")


class RiskBudgetValidationError(ValueError):
    """风险预算输入不满足组合治理约束。"""


def create_risk_budget(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    name: str,
    effective_from: date,
    max_portfolio_stress_loss: Decimal,
    max_position_stress_contribution: Decimal,
    market_shocks: list[dict[str, object]],
    rationale: str | None,
    enforce_covariance_risk: bool = False,
    max_annualized_volatility: Decimal = DEFAULT_MAX_ANNUALIZED_VOLATILITY,
    max_daily_var_ratio: Decimal = DEFAULT_MAX_DAILY_VAR_RATIO,
    max_concentration_hhi: Decimal = DEFAULT_MAX_CONCENTRATION_HHI,
    enforce_exposure_limits: bool = False,
    max_industry_weight: Decimal = DEFAULT_MAX_INDUSTRY_WEIGHT,
    max_currency_weight: Decimal = DEFAULT_MAX_CURRENCY_WEIGHT,
    industry_classification_scheme: str = DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
    enforce_factor_limits: bool = False,
    factor_model_code: str = DEFAULT_FACTOR_MODEL_CODE,
    factor_exposure_max_age_days: int = DEFAULT_FACTOR_EXPOSURE_MAX_AGE_DAYS,
    factor_limits: list[dict[str, object]] | None = None,
    enforce_liquidity: bool = False,
    liquidity_lookback_days: int = DEFAULT_LIQUIDITY_LOOKBACK_DAYS,
    max_daily_participation: Decimal = DEFAULT_MAX_DAILY_PARTICIPATION,
    max_position_exit_days: Decimal = DEFAULT_MAX_POSITION_EXIT_DAYS,
) -> RiskBudget:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise RiskBudgetValidationError("未找到投资组合。")
    db.execute(select(Portfolio.id).where(Portfolio.id == portfolio_id).with_for_update())
    normalized_name = name.strip()
    if not normalized_name:
        raise RiskBudgetValidationError("风险预算名称不能为空。")
    if effective_from > now_china().date():
        raise RiskBudgetValidationError("风险预算生效日不能晚于当前日期。")
    for label, value in (
        ("组合压力损失上限", max_portfolio_stress_loss),
        ("单一证券压力贡献上限", max_position_stress_contribution),
        ("单日 VaR 比例上限", max_daily_var_ratio),
        ("集中度 HHI 上限", max_concentration_hhi),
        ("行业权重上限", max_industry_weight),
        ("币种权重上限", max_currency_weight),
        ("单日成交量参与率上限", max_daily_participation),
    ):
        if value <= ZERO or value > ONE:
            raise RiskBudgetValidationError(f"{label}必须在 0 到 1 之间且大于 0。")
    if max_annualized_volatility <= ZERO or max_annualized_volatility > Decimal("2"):
        raise RiskBudgetValidationError("年化波动率上限必须在 0 到 2 之间且大于 0。")
    if not 10 <= liquidity_lookback_days <= 120:
        raise RiskBudgetValidationError("流动性回看交易日必须在 10 到 120 之间。")
    if max_position_exit_days <= ZERO or max_position_exit_days > Decimal("60"):
        raise RiskBudgetValidationError("最大持仓退出天数必须在 0 到 60 之间且大于 0。")
    normalized_shocks = _normalize_market_shocks(market_shocks)
    normalized_industry_scheme = industry_classification_scheme.strip().upper()
    if not normalized_industry_scheme:
        raise RiskBudgetValidationError("行业分类体系不能为空。")
    normalized_factor_model_code = factor_model_code.strip().upper()
    if not normalized_factor_model_code:
        raise RiskBudgetValidationError("因子模型代码不能为空。")
    if not 0 <= factor_exposure_max_age_days <= 31:
        raise RiskBudgetValidationError("因子载荷最大陈旧天数必须在 0 到 31 之间。")
    raw_factor_limits: list[dict[str, object]] = (
        factor_limits
        if factor_limits is not None
        else [dict(item) for item in DEFAULT_FACTOR_LIMITS]
    )
    normalized_factor_limits = _normalize_factor_limits(raw_factor_limits)
    built_in_factor_codes = FACTOR_MODEL_CODES.get(normalized_factor_model_code)
    supported_factor_codes: set[str] | None = (
        set(built_in_factor_codes) if built_in_factor_codes is not None else None
    )
    if supported_factor_codes is None:
        factor_model_release = get_factor_model_release_by_code(
            db,
            owner_user_id=user_id,
            model_code=normalized_factor_model_code,
        )
        if factor_model_release is None:
            raise RiskBudgetValidationError(f"暂不支持因子模型：{normalized_factor_model_code}。")
        supported_factor_codes = {
            str(item["code"])
            for item in factor_model_release.factor_definitions
            if isinstance(item, dict) and item.get("code")
        }
    unsupported_factor_codes = sorted(
        {
            str(item["factor_code"])
            for item in normalized_factor_limits
            if str(item["factor_code"]) not in supported_factor_codes
        }
    )
    if unsupported_factor_codes:
        raise RiskBudgetValidationError(
            f"因子模型 {normalized_factor_model_code} 不支持："
            f"{','.join(unsupported_factor_codes)}。"
        )
    active_policy = db.scalar(
        select(InvestmentPolicy).where(
            InvestmentPolicy.user_id == user_id,
            InvestmentPolicy.portfolio_id == portfolio_id,
            InvestmentPolicy.status == "active",
            InvestmentPolicy.effective_from <= effective_from,
        )
    )
    if active_policy is not None:
        missing = sorted(set(active_policy.allowed_markets) - set(normalized_shocks))
        if missing:
            raise RiskBudgetValidationError(f"投资政策允许市场缺少压力情景：{','.join(missing)}")

    latest_version = db.scalar(
        select(func.max(RiskBudget.version)).where(RiskBudget.portfolio_id == portfolio_id)
    )
    version = (latest_version or 0) + 1
    for active_budget in db.scalars(
        select(RiskBudget).where(
            RiskBudget.portfolio_id == portfolio_id,
            RiskBudget.status == "active",
        )
    ):
        active_budget.status = "superseded"
    invalidated_at = now_china()
    db.execute(
        update(TargetPortfolio)
        .where(
            TargetPortfolio.portfolio_id == portfolio_id,
            TargetPortfolio.status == "active",
        )
        .values(status="risk_outdated", updated_at=invalidated_at)
    )
    db.execute(
        update(RebalanceProposal)
        .where(
            RebalanceProposal.portfolio_id == portfolio_id,
            RebalanceProposal.status.in_(("calculated", "review", "approved", "blocked")),
        )
        .values(status="superseded", updated_at=invalidated_at)
    )
    budget = RiskBudget(
        user_id=user_id,
        portfolio=portfolio,
        name=normalized_name,
        version=version,
        status="active",
        effective_from=effective_from,
        max_portfolio_stress_loss=max_portfolio_stress_loss,
        max_position_stress_contribution=max_position_stress_contribution,
        enforce_covariance_risk=enforce_covariance_risk,
        max_annualized_volatility=max_annualized_volatility,
        max_daily_var_ratio=max_daily_var_ratio,
        max_concentration_hhi=max_concentration_hhi,
        enforce_exposure_limits=enforce_exposure_limits,
        max_industry_weight=max_industry_weight,
        max_currency_weight=max_currency_weight,
        industry_classification_scheme=normalized_industry_scheme,
        enforce_factor_limits=enforce_factor_limits,
        factor_model_code=normalized_factor_model_code,
        factor_exposure_max_age_days=factor_exposure_max_age_days,
        factor_limits=normalized_factor_limits,
        enforce_liquidity=enforce_liquidity,
        liquidity_lookback_days=liquidity_lookback_days,
        max_daily_participation=max_daily_participation,
        max_position_exit_days=max_position_exit_days,
        market_shocks=[
            {"market": market, "shock": str(normalized_shocks[market])}
            for market in sorted(normalized_shocks)
        ],
        rationale=rationale.strip() if rationale else None,
    )
    db.add(budget)
    db.flush()
    db.refresh(budget)
    return budget


def ensure_default_risk_budget(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    effective_from: date,
) -> RiskBudget:
    existing = get_active_risk_budget(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        as_of=effective_from,
    )
    if existing is not None:
        return existing
    any_active = db.scalar(
        select(RiskBudget).where(
            RiskBudget.user_id == user_id,
            RiskBudget.portfolio_id == portfolio_id,
            RiskBudget.status == "active",
        )
    )
    if any_active is not None:
        raise RiskBudgetValidationError(
            "目标日早于当前风险预算生效日，请选择有效日期或先建立对应版本。"
        )
    return create_risk_budget(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        name="个人中低频默认风险预算",
        effective_from=effective_from,
        max_portfolio_stress_loss=DEFAULT_MAX_PORTFOLIO_STRESS_LOSS,
        max_position_stress_contribution=DEFAULT_MAX_POSITION_STRESS_CONTRIBUTION,
        enforce_covariance_risk=False,
        max_annualized_volatility=DEFAULT_MAX_ANNUALIZED_VOLATILITY,
        max_daily_var_ratio=DEFAULT_MAX_DAILY_VAR_RATIO,
        max_concentration_hhi=DEFAULT_MAX_CONCENTRATION_HHI,
        enforce_exposure_limits=False,
        max_industry_weight=DEFAULT_MAX_INDUSTRY_WEIGHT,
        max_currency_weight=DEFAULT_MAX_CURRENCY_WEIGHT,
        industry_classification_scheme=DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME,
        enforce_factor_limits=False,
        factor_model_code=DEFAULT_FACTOR_MODEL_CODE,
        factor_exposure_max_age_days=DEFAULT_FACTOR_EXPOSURE_MAX_AGE_DAYS,
        factor_limits=[dict(item) for item in DEFAULT_FACTOR_LIMITS],
        enforce_liquidity=False,
        liquidity_lookback_days=DEFAULT_LIQUIDITY_LOOKBACK_DAYS,
        max_daily_participation=DEFAULT_MAX_DAILY_PARTICIPATION,
        max_position_exit_days=DEFAULT_MAX_POSITION_EXIT_DAYS,
        market_shocks=[dict(item) for item in DEFAULT_MARKET_SHOCKS],
        rationale="用确定性市场冲击约束组合压力损失，避免依赖不稳定的短样本协方差。",
    )


def get_active_risk_budget(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    as_of: date,
) -> RiskBudget | None:
    return db.scalar(
        select(RiskBudget)
        .where(
            RiskBudget.user_id == user_id,
            RiskBudget.portfolio_id == portfolio_id,
            RiskBudget.status == "active",
            RiskBudget.effective_from <= as_of,
        )
        .order_by(RiskBudget.effective_from.desc(), RiskBudget.version.desc())
    )


def list_risk_budgets(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
) -> list[RiskBudget]:
    statement = (
        select(RiskBudget)
        .where(RiskBudget.user_id == user_id)
        .order_by(RiskBudget.portfolio_id, RiskBudget.version.desc())
        .limit(limit)
    )
    if portfolio_id is not None:
        statement = statement.where(RiskBudget.portfolio_id == portfolio_id)
    return list(db.scalars(statement))


def _normalize_market_shocks(
    market_shocks: list[dict[str, object]],
) -> dict[str, Decimal]:
    normalized: dict[str, Decimal] = {}
    for item in market_shocks:
        market = str(item.get("market", "")).strip().upper()
        if not market:
            raise RiskBudgetValidationError("压力情景必须指定市场。")
        if market in normalized:
            raise RiskBudgetValidationError(f"压力情景包含重复市场：{market}")
        try:
            shock = Decimal(str(item.get("shock", "")))
        except Exception as exc:
            raise RiskBudgetValidationError(f"{market} 的压力冲击不是有效数字。") from exc
        if shock >= ZERO or shock < -ONE:
            raise RiskBudgetValidationError(f"{market} 的压力冲击必须在 -1 到 0 之间且小于 0。")
        normalized[market] = shock
    if not normalized:
        raise RiskBudgetValidationError("至少需要一个市场压力情景。")
    return normalized


def _normalize_factor_limits(
    factor_limits: list[dict[str, object]],
) -> list[dict[str, object]]:
    normalized: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in factor_limits:
        factor_code = str(item.get("factor_code", "")).strip().lower()
        if not factor_code:
            raise RiskBudgetValidationError("因子限制必须指定 factor_code。")
        if factor_code in seen:
            raise RiskBudgetValidationError(f"因子限制包含重复代码：{factor_code}")
        seen.add(factor_code)
        minimum_raw = item.get("minimum")
        maximum_raw = item.get("maximum")
        minimum = Decimal(str(minimum_raw)) if minimum_raw is not None else None
        maximum = Decimal(str(maximum_raw)) if maximum_raw is not None else None
        if minimum is None and maximum is None:
            raise RiskBudgetValidationError(f"{factor_code} 至少需要一个下限或上限。")
        if minimum is not None and not -Decimal("10") <= minimum <= Decimal("10"):
            raise RiskBudgetValidationError(f"{factor_code} 下限必须在 -10 到 10 之间。")
        if maximum is not None and not -Decimal("10") <= maximum <= Decimal("10"):
            raise RiskBudgetValidationError(f"{factor_code} 上限必须在 -10 到 10 之间。")
        if minimum is not None and maximum is not None and minimum >= maximum:
            raise RiskBudgetValidationError(f"{factor_code} 下限必须小于上限。")
        normalized.append(
            {
                "factor_code": factor_code,
                "minimum": str(minimum) if minimum is not None else None,
                "maximum": str(maximum) if maximum is not None else None,
            }
        )
    if not normalized:
        raise RiskBudgetValidationError("至少需要一个因子限制。")
    return normalized
