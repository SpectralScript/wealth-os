from decimal import Decimal

ZERO = Decimal("0")

DEFAULT_MARKET_SHOCKS: list[dict[str, str]] = [
    {"market": "CN", "shock": "-0.20"},
    {"market": "HK", "shock": "-0.25"},
    {"market": "US", "shock": "-0.25"},
]
DEFAULT_MAX_PORTFOLIO_STRESS_LOSS = Decimal("0.25")
DEFAULT_MAX_POSITION_STRESS_CONTRIBUTION = Decimal("0.10")
DEFAULT_MAX_ANNUALIZED_VOLATILITY = Decimal("0.30")
DEFAULT_MAX_DAILY_VAR_RATIO = Decimal("0.03")
DEFAULT_MAX_CONCENTRATION_HHI = Decimal("0.30")
DEFAULT_MAX_INDUSTRY_WEIGHT = Decimal("0.40")
DEFAULT_MAX_CURRENCY_WEIGHT = Decimal("1")
DEFAULT_INDUSTRY_CLASSIFICATION_SCHEME = "TUSHARE_INDUSTRY"
DEFAULT_FACTOR_MODEL_CODE = "WEALTHQUANT_STYLE_RISK_V2"
DEFAULT_FACTOR_EXPOSURE_MAX_AGE_DAYS = 7
FACTOR_MODEL_CODES: dict[str, frozenset[str]] = {
    "WEALTHQUANT_PRICE_STYLE_V1": frozenset(
        {
            "realized_volatility_60d",
            "momentum_12_1",
        }
    ),
    "WEALTHQUANT_STYLE_RISK_V2": frozenset(
        {
            "realized_volatility_60d",
            "momentum_12_1",
            "market_beta_252d",
        }
    ),
}
DEFAULT_FACTOR_LIMITS: list[dict[str, str | None]] = [
    {
        "factor_code": "realized_volatility_60d",
        "minimum": None,
        "maximum": "0.50",
    },
    {
        "factor_code": "momentum_12_1",
        "minimum": "-0.20",
        "maximum": None,
    },
    {
        "factor_code": "market_beta_252d",
        "minimum": None,
        "maximum": "1.30",
    },
]
DEFAULT_LIQUIDITY_LOOKBACK_DAYS = 20
DEFAULT_MAX_DAILY_PARTICIPATION = Decimal("0.10")
DEFAULT_MAX_POSITION_EXIT_DAYS = Decimal("5")


def shock_by_market(
    market_shocks: list[dict[str, object]],
) -> dict[str, Decimal]:
    return {
        str(item.get("market", "")).upper(): Decimal(str(item.get("shock", "0")))
        for item in market_shocks
        if item.get("market")
    }


def calculate_stress_loss(
    weighted_markets: list[tuple[str, Decimal]],
    market_shocks: list[dict[str, object]],
) -> tuple[Decimal, Decimal]:
    shocks = shock_by_market(market_shocks)
    contributions = [
        weight * abs(shocks.get(market.upper(), ZERO)) for market, weight in weighted_markets
    ]
    return sum(contributions, ZERO), max(contributions, default=ZERO)
