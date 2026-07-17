from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Account, CashMovement, Portfolio, Position

EXPOSURE_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")


@dataclass(frozen=True)
class PortfolioSummary:
    portfolio_id: str
    cash_balance: Decimal
    available_cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    position_count: int
    market_exposure: dict[str, Decimal]
    industry_exposure: dict[str, Decimal]


def validate_cash_movement(account: Account, *, amount: Decimal, currency: str) -> None:
    if currency != account.currency:
        raise ValueError("现金流水币种必须与账户币种一致。")

    next_cash_balance = account.cash_balance + amount
    next_available_cash = account.available_cash + amount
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
    db.add(account)
    db.flush()
    db.refresh(account)
    return portfolio, account


def portfolio_name_exists(db: Session, *, user_id: str, name: str) -> bool:
    return db.scalar(
        select(Portfolio.id).where(Portfolio.user_id == user_id, Portfolio.name == name)
    ) is not None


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


def get_portfolio(db: Session, *, user_id: str, portfolio_id: str) -> Portfolio | None:
    return db.scalar(
        select(Portfolio)
        .options(
            selectinload(Portfolio.accounts),
            selectinload(Portfolio.positions),
        )
        .where(Portfolio.user_id == user_id, Portfolio.id == portfolio_id)
    )


def list_positions(db: Session, portfolio: Portfolio) -> list[Position]:
    return list(
        db.scalars(
            select(Position)
            .where(Position.portfolio_id == portfolio.id)
            .order_by(Position.market.asc(), Position.symbol.asc())
        )
    )


def summarize_portfolio(db: Session, portfolio: Portfolio) -> PortfolioSummary:
    accounts = list(
        db.scalars(select(Account).where(Account.portfolio_id == portfolio.id))
    )
    positions = list_positions(db, portfolio)
    cash_balance = sum_decimal(account.cash_balance for account in accounts)
    available_cash = sum_decimal(account.available_cash for account in accounts)
    market_value = sum_decimal(position.market_value for position in positions)
    total_equity = cash_balance + market_value
    return PortfolioSummary(
        portfolio_id=portfolio.id,
        cash_balance=cash_balance,
        available_cash=available_cash,
        market_value=market_value,
        total_equity=total_equity,
        position_count=len(positions),
        market_exposure=build_exposure(
            ((position.market, position.market_value) for position in positions),
            total_equity,
        ),
        industry_exposure=build_exposure(
            ((position.industry or "未分类", position.market_value) for position in positions),
            total_equity,
        ),
    )


def record_cash_movement(
    db: Session,
    *,
    account: Account,
    movement_date: date,
    amount: Decimal,
    currency: str,
    movement_type: str,
    reference_type: str | None = None,
    reference_id: str | None = None,
    note: str | None = None,
) -> CashMovement:
    validate_cash_movement(account, amount=amount, currency=currency)
    movement = CashMovement(
        account=account,
        movement_date=movement_date,
        amount=amount,
        currency=currency,
        movement_type=movement_type,
        reference_type=reference_type,
        reference_id=reference_id,
        note=note,
    )
    account.cash_balance += amount
    account.available_cash += amount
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
