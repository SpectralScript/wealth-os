from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.time import now_china
from app.models import (
    Account,
    CashMovement,
    Instrument,
    InvestmentPolicy,
    Market,
    Portfolio,
    Position,
    RiskBudget,
    RiskRule,
)
from app.models.portfolio import EXTERNAL_FACT_ACCOUNT_TYPE
from app.risk.budget import (
    DEFAULT_MARKET_SHOCKS,
    DEFAULT_MAX_PORTFOLIO_STRESS_LOSS,
    DEFAULT_MAX_POSITION_STRESS_CONTRIBUTION,
)
from app.services.auth import write_audit
from app.services.fx_rates import resolve_fx_rate_selection
from app.services.transaction_costs import DEFAULT_TRANSACTION_COSTS

EXPOSURE_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")
MARKET_CURRENCY_FALLBACK = {
    "CN": "CNY",
    "CN_A": "CNY",
    "HK": "HKD",
    "US": "USD",
}


@dataclass(frozen=True)
class PortfolioSummary:
    portfolio_id: str
    base_currency: str
    cash_balance: Decimal
    available_cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    position_count: int
    market_exposure: dict[str, Decimal]
    industry_exposure: dict[str, Decimal]


def validate_cash_movement(
    account: Account, *, amount: Decimal, currency: str, available_delta: Decimal | None = None
) -> None:
    if currency != account.currency:
        raise ValueError("现金流水币种必须与账户币种一致。")

    next_cash_balance = account.cash_balance + amount
    next_available_cash = account.available_cash + (
        amount if available_delta is None else available_delta
    )
    if next_cash_balance < ZERO:
        raise ValueError("现金流水会导致账户现金为负。")
    if next_available_cash < ZERO:
        raise ValueError("现金流水会导致账户可用现金为负。")


def create_portfolio(
    db: Session,
    *,
    user_id: str,
    name: str,
    base_currency: str,
    description: str | None = None,
    status: str = "active",
) -> Portfolio:
    portfolio = Portfolio(
        user_id=user_id,
        name=name,
        description=description,
        base_currency=base_currency,
        status=status,
    )
    db.add(portfolio)
    db.flush()
    db.refresh(portfolio)
    return portfolio


def create_simulated_portfolio(
    db: Session,
    *,
    user_id: str,
    name: str,
    account_name: str,
    base_currency: str,
    initial_cash: Decimal,
    description: str | None = None,
) -> tuple[Portfolio, Account]:
    portfolio = create_portfolio(
        db,
        user_id=user_id,
        name=name,
        description=description,
        base_currency=base_currency,
    )
    account = Account(
        portfolio=portfolio,
        name=account_name,
        account_type="simulated",
        currency=base_currency,
        cash_balance=initial_cash,
        available_cash=initial_cash,
    )
    cash_rule = RiskRule(
        portfolio=portfolio,
        rule_code="cash_check",
        name="默认现金可用性检查",
        severity="critical",
        status="active",
        parameters={},
        effective_from=now_china().date(),
    )
    investment_policy = InvestmentPolicy(
        user_id=user_id,
        portfolio=portfolio,
        name="个人中低频默认政策",
        version=1,
        status="active",
        effective_from=now_china().date(),
        allowed_markets=["CN", "HK", "US"],
        min_cash_weight=Decimal("0.05"),
        max_cash_weight=Decimal("1"),
        max_position_weight=Decimal("0.35"),
        max_turnover=Decimal("0.25"),
        min_trade_weight=Decimal("0.01"),
        transaction_costs=[dict(profile) for profile in DEFAULT_TRANSACTION_COSTS],
        rationale=(
            "默认保留至少 5% 现金、单一证券不超过 35%、单次再平衡换手不超过 25%；"
            "费用参数为可编辑的保守估算，实盘前应按券商费率复核。"
        ),
    )
    risk_budget = RiskBudget(
        user_id=user_id,
        portfolio=portfolio,
        name="个人中低频默认风险预算",
        version=1,
        status="active",
        effective_from=now_china().date(),
        max_portfolio_stress_loss=DEFAULT_MAX_PORTFOLIO_STRESS_LOSS,
        max_position_stress_contribution=(DEFAULT_MAX_POSITION_STRESS_CONTRIBUTION),
        market_shocks=[dict(item) for item in DEFAULT_MARKET_SHOCKS],
        rationale="用确定性市场冲击约束组合压力损失，避免依赖不稳定的短样本协方差。",
    )
    db.add_all([account, cash_rule, investment_policy, risk_budget])
    db.flush()
    db.refresh(account)
    return portfolio, account


def create_simulated_account(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    name: str,
    currency: str,
    initial_cash: Decimal,
) -> Account:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id, lock=True)
    if portfolio is None:
        raise ValueError("未找到该组合。")
    if any(account.account_type == EXTERNAL_FACT_ACCOUNT_TYPE for account in portfolio.accounts):
        raise ValueError("真实组合只接收已确认事实。")
    if portfolio.status != "active":
        raise ValueError("只有生效中的组合可以新增账户。")
    normalized_name = name.strip()
    normalized_currency = currency.strip().upper()
    if normalized_currency not in {"CNY", "HKD", "USD"}:
        raise ValueError("当前仅支持 CNY、HKD 和 USD 账户。")
    name_exists = db.scalar(
        select(Account.id).where(
            Account.portfolio_id == portfolio.id,
            Account.name == normalized_name,
        )
    )
    if name_exists is not None:
        raise ValueError("该组合下已存在同名账户。")
    if normalized_currency != portfolio.base_currency:
        resolve_fx_rate_selection(
            db,
            currency=normalized_currency,
            base_currency=portfolio.base_currency,
            as_of=now_china().date(),
            known_at=now_china(),
        )

    account = Account(
        portfolio=portfolio,
        name=normalized_name,
        account_type="simulated",
        currency=normalized_currency,
        cash_balance=ZERO,
        available_cash=ZERO,
    )
    db.add(account)
    db.flush()
    if initial_cash > ZERO:
        occurred_at = now_china()
        record_cash_movement(
            db,
            account=account,
            movement_date=occurred_at.date(),
            occurred_at=occurred_at,
            amount=initial_cash,
            currency=normalized_currency,
            movement_type="deposit",
            reference_type="account_setup",
            reference_id=account.id,
            note="新增模拟账户的初始资金。",
        )
    write_audit(
        db,
        action="portfolio.account_created",
        entity_type="account",
        entity_id=account.id,
        user_id=user_id,
        message="模拟账本账户已创建。",
        details={
            "portfolio_id": portfolio.id,
            "currency": normalized_currency,
            "initial_cash": str(initial_cash),
        },
    )
    db.flush()
    db.refresh(account)
    return account


def portfolio_name_exists(db: Session, *, user_id: str, name: str) -> bool:
    return (
        db.scalar(select(Portfolio.id).where(Portfolio.user_id == user_id, Portfolio.name == name))
        is not None
    )


def list_portfolios(db: Session, user_id: str) -> list[Portfolio]:
    return list(
        db.scalars(
            select(Portfolio)
            .options(
                selectinload(Portfolio.accounts),
                selectinload(Portfolio.positions),
            )
            .where(Portfolio.user_id == user_id)
            .order_by(Portfolio.created_at.asc())
        )
    )


def get_portfolio(
    db: Session, *, user_id: str, portfolio_id: str, lock: bool = False
) -> Portfolio | None:
    statement = (
        select(Portfolio)
        .options(selectinload(Portfolio.accounts), selectinload(Portfolio.positions))
        .where(Portfolio.user_id == user_id, Portfolio.id == portfolio_id)
    )
    if lock:
        statement = statement.with_for_update(key_share=True)
    return db.scalar(statement)


def list_positions(db: Session, portfolio: Portfolio) -> list[Position]:
    return list(
        db.scalars(
            select(Position)
            .where(Position.portfolio_id == portfolio.id)
            .order_by(Position.market.asc(), Position.symbol.asc())
        )
    )


def summarize_portfolio(db: Session, portfolio: Portfolio) -> PortfolioSummary:
    accounts = list(db.scalars(select(Account).where(Account.portfolio_id == portfolio.id)))
    positions = list_positions(db, portfolio)
    instrument_ids = {
        position.instrument_id for position in positions if position.instrument_id is not None
    }
    position_currency_by_instrument = {
        instrument_id: currency
        for instrument_id, currency in db.execute(
            select(Instrument.id, Market.currency)
            .join(Market, Market.id == Instrument.market_id)
            .where(Instrument.id.in_(instrument_ids))
        )
    }
    market_codes = {position.market for position in positions}
    position_currency_by_market = {
        market_code: currency
        for market_code, currency in db.execute(
            select(Market.code, Market.currency).where(Market.code.in_(market_codes))
        )
    }
    position_values: list[tuple[Position, Decimal, str]] = []
    required_currencies = {account.currency for account in accounts}
    for position in positions:
        currency = (
            position_currency_by_instrument.get(position.instrument_id)
            if position.instrument_id is not None
            else None
        ) or position_currency_by_market.get(
            position.market,
            MARKET_CURRENCY_FALLBACK.get(position.market.upper()),
        )
        if currency is None:
            raise ValueError(f"{position.symbol} 缺少可核验的市场币种。")
        required_currencies.add(currency)
        position_values.append((position, position.market_value, currency))
    current_time = now_china()
    fx_by_currency = {
        currency: (
            selection.current_rate
            if (
                selection := resolve_fx_rate_selection(
                    db,
                    currency=currency,
                    base_currency=portfolio.base_currency,
                    as_of=current_time.date(),
                    known_at=current_time,
                )
            )
            is not None
            else Decimal("1")
        )
        for currency in required_currencies
    }
    cash_balance = sum_decimal(
        account.cash_balance * fx_by_currency[account.currency] for account in accounts
    )
    available_cash = sum_decimal(
        account.available_cash * fx_by_currency[account.currency] for account in accounts
    )
    market_values_base = [
        (
            position,
            value * fx_by_currency[currency],
        )
        for position, value, currency in position_values
    ]
    market_value = sum_decimal(value for _, value in market_values_base)
    total_equity = cash_balance + market_value
    return PortfolioSummary(
        portfolio_id=portfolio.id,
        base_currency=portfolio.base_currency,
        cash_balance=cash_balance,
        available_cash=available_cash,
        market_value=market_value,
        total_equity=total_equity,
        position_count=len(positions),
        market_exposure=build_exposure(
            ((position.market, value) for position, value in market_values_base),
            total_equity,
        ),
        industry_exposure=build_exposure(
            ((position.industry or "未分类", value) for position, value in market_values_base),
            total_equity,
        ),
    )


def record_cash_movement(
    db: Session,
    *,
    account: Account,
    movement_date: date,
    occurred_at: datetime | None = None,
    amount: Decimal,
    currency: str,
    movement_type: str,
    reference_type: str | None = None,
    reference_id: str | None = None,
    note: str | None = None,
    available_delta: Decimal | None = None,
) -> CashMovement:
    validate_cash_movement(
        account, amount=amount, currency=currency, available_delta=available_delta
    )
    movement = CashMovement(
        account=account,
        movement_date=movement_date,
        occurred_at=occurred_at,
        amount=amount,
        currency=currency,
        movement_type=movement_type,
        reference_type=reference_type,
        reference_id=reference_id,
        note=note,
    )
    account.cash_balance += amount
    account.available_cash += amount if available_delta is None else available_delta
    db.add(movement)
    db.flush()
    db.refresh(movement)
    return movement


def sum_decimal(values: Iterable[Decimal]) -> Decimal:
    return sum(values, ZERO)


def build_exposure(
    values: Iterable[tuple[str, Decimal]],
    total_equity: Decimal,
) -> dict[str, Decimal]:
    exposure_values: dict[str, Decimal] = {}
    for key, value in values:
        exposure_values[key] = exposure_values.get(key, ZERO) + value
    if total_equity <= ZERO:
        return {key: ZERO.quantize(EXPOSURE_QUANT) for key in sorted(exposure_values)}
    return {
        key: (value / total_equity).quantize(EXPOSURE_QUANT)
        for key, value in sorted(exposure_values.items())
    }
