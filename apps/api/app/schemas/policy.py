from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TransactionFeeComponent(BaseModel):
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="tax", pattern="^(commission|tax)$")
    sides: list[str] = Field(min_length=1, max_length=2)
    basis: str = Field(pattern="^(notional|quantity)$")
    rate: Decimal = Field(ge=0, le=1000000)
    minimum: Decimal = Field(default=Decimal("0"), ge=0, le=1000000)
    maximum: Decimal = Field(default=Decimal("0"), ge=0, le=1000000)
    rounding_increment: Decimal = Field(default=Decimal("0.01"), gt=0, le=1000)
    rounding_mode: str = Field(default="half_up", pattern="^(half_up|ceiling)$")


class TransactionCostProfile(BaseModel):
    market: str = Field(min_length=1, max_length=16)
    model_version: str | None = Field(default=None, pattern="^transaction-cost-v[12]$")
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    commission_bps: Decimal = Field(ge=0, le=1000)
    min_commission: Decimal = Field(ge=0, le=1000000)
    commission_per_unit: Decimal = Field(default=Decimal("0"), ge=0, le=1000000)
    max_commission: Decimal = Field(default=Decimal("0"), ge=0, le=1000000)
    commission_rounding_increment: Decimal = Field(
        default=Decimal("0.0001"),
        gt=0,
        le=1000,
    )
    commission_rounding_mode: str = Field(
        default="half_up",
        pattern="^(half_up|ceiling)$",
    )
    buy_tax_bps: Decimal = Field(ge=0, le=1000)
    sell_tax_bps: Decimal = Field(ge=0, le=1000)
    slippage_bps: Decimal = Field(ge=0, le=1000)
    effective_from: date | None = None
    source_as_of: date | None = None
    source_urls: list[str] = Field(default_factory=list, max_length=10)
    fee_components: list[TransactionFeeComponent] | None = Field(
        default=None,
        max_length=30,
    )


class InvestmentPolicyCreate(BaseModel):
    portfolio_id: str
    name: str = Field(default="个人中低频投资政策", min_length=1, max_length=160)
    effective_from: date
    allowed_markets: list[str] = Field(min_length=1, max_length=20)
    min_cash_weight: Decimal = Field(ge=0, le=1)
    max_cash_weight: Decimal = Field(ge=0, le=1)
    max_position_weight: Decimal = Field(gt=0, le=1)
    max_turnover: Decimal = Field(ge=0, le=1)
    min_trade_weight: Decimal = Field(ge=0, le=1)
    benchmark_market: str | None = Field(default=None, min_length=1, max_length=16)
    benchmark_symbol: str | None = Field(default=None, min_length=1, max_length=40)
    transaction_costs: list[TransactionCostProfile] | None = Field(
        default=None,
        min_length=1,
        max_length=20,
    )
    rationale: str | None = Field(default=None, max_length=2000)


class InvestmentPolicyRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    name: str
    version: int
    status: str
    effective_from: date
    allowed_markets: list[str]
    min_cash_weight: Decimal
    max_cash_weight: Decimal
    max_position_weight: Decimal
    max_turnover: Decimal
    min_trade_weight: Decimal
    benchmark_instrument_id: str | None
    benchmark_market: str | None
    benchmark_symbol: str | None
    transaction_costs: list[TransactionCostProfile]
    rationale: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MarketShock(BaseModel):
    market: str = Field(min_length=1, max_length=16)
    shock: Decimal = Field(ge=-1, lt=0)


class FactorLimit(BaseModel):
    factor_code: str = Field(min_length=1, max_length=80, pattern="^[a-z0-9_]+$")
    minimum: Decimal | None = Field(default=None, ge=-10, le=10)
    maximum: Decimal | None = Field(default=None, ge=-10, le=10)

    @model_validator(mode="after")
    def validate_bounds(self) -> "FactorLimit":
        if self.minimum is None and self.maximum is None:
            raise ValueError("因子限制至少需要一个下限或上限。")
        if self.minimum is not None and self.maximum is not None and self.minimum >= self.maximum:
            raise ValueError("因子限制下限必须小于上限。")
        return self


class RiskBudgetCreate(BaseModel):
    portfolio_id: str
    name: str = Field(default="个人中低频风险预算", min_length=1, max_length=160)
    effective_from: date
    max_portfolio_stress_loss: Decimal = Field(gt=0, le=1)
    max_position_stress_contribution: Decimal = Field(gt=0, le=1)
    enforce_covariance_risk: bool = True
    max_annualized_volatility: Decimal = Field(default=Decimal("0.30"), gt=0, le=2)
    max_daily_var_ratio: Decimal = Field(default=Decimal("0.03"), gt=0, le=1)
    max_concentration_hhi: Decimal = Field(default=Decimal("0.30"), gt=0, le=1)
    enforce_exposure_limits: bool = False
    max_industry_weight: Decimal = Field(default=Decimal("0.40"), gt=0, le=1)
    max_currency_weight: Decimal = Field(default=Decimal("1"), gt=0, le=1)
    industry_classification_scheme: str = Field(
        default="TUSHARE_INDUSTRY",
        min_length=1,
        max_length=80,
        pattern="^[A-Z0-9_]+$",
    )
    enforce_factor_limits: bool = False
    factor_model_code: str = Field(
        default="WEALTHQUANT_STYLE_RISK_V2",
        min_length=1,
        max_length=80,
        pattern="^[A-Z0-9_]+$",
    )
    factor_exposure_max_age_days: int = Field(default=7, ge=0, le=31)
    factor_limits: list[FactorLimit] = Field(
        default_factory=lambda: [
            FactorLimit(
                factor_code="realized_volatility_60d",
                maximum=Decimal("0.50"),
            ),
            FactorLimit(
                factor_code="momentum_12_1",
                minimum=Decimal("-0.20"),
            ),
            FactorLimit(
                factor_code="market_beta_252d",
                maximum=Decimal("1.30"),
            ),
        ],
        min_length=1,
        max_length=20,
    )
    enforce_liquidity: bool = True
    liquidity_lookback_days: int = Field(default=20, ge=10, le=120)
    max_daily_participation: Decimal = Field(default=Decimal("0.10"), gt=0, le=1)
    max_position_exit_days: Decimal = Field(default=Decimal("5"), gt=0, le=60)
    market_shocks: list[MarketShock] = Field(min_length=1, max_length=20)
    rationale: str | None = Field(default=None, max_length=2000)


class RiskBudgetRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    name: str
    version: int
    status: str
    effective_from: date
    max_portfolio_stress_loss: Decimal
    max_position_stress_contribution: Decimal
    enforce_covariance_risk: bool
    max_annualized_volatility: Decimal
    max_daily_var_ratio: Decimal
    max_concentration_hhi: Decimal
    enforce_exposure_limits: bool
    max_industry_weight: Decimal
    max_currency_weight: Decimal
    industry_classification_scheme: str
    enforce_factor_limits: bool
    factor_model_code: str
    factor_exposure_max_age_days: int
    factor_limits: list[FactorLimit]
    enforce_liquidity: bool
    liquidity_lookback_days: int
    max_daily_participation: Decimal
    max_position_exit_days: Decimal
    market_shocks: list[MarketShock]
    rationale: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
