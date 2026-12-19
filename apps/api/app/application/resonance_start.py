"""把实盘初始资料一次写入既有期初账本和券商核对流程。"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field
from sqlalchemy.orm import Session

from app.application.external_facts import ExternalFacts
from app.core.time import now_china
from app.domain.dividend_manual import uses_margin
from app.domain.external_facts import BrokerCheck, FactDecision, ManualFactBatch
from app.domain.portfolio_opening import (
    Amount,
    ExternalAccountCreate,
    ExternalPortfolioCreate,
    OpeningFactCreate,
    OpeningFields,
    OpeningHolding,
    OpeningLot,
)
from app.services.market import get_instrument_by_market_symbol


class StartingStock(OpeningFields):
    symbol: Annotated[str, Field(pattern=r"^[0-9]{6}$")]
    bought: date
    qty: Annotated[int, Field(gt=0, le=10**8)]
    available: Annotated[int, Field(ge=0, le=10**8)] | None = None
    cost: Annotated[Amount, Field(gt=0)]
    price: Annotated[Amount, Field(gt=0)]


class LiveOpening(OpeningFields):
    confirmed: Literal[True]
    start_on: date | None = None
    cash: Amount
    available: Amount | None = None
    credit: Amount | None = None
    debt: Amount = Decimal(0)
    stocks: Annotated[list[StartingStock], Field(max_length=100)] = Field(default_factory=list)


def open_live_account(
    db: Session,
    owner: str,
    roles: frozenset[str],
    strategy: str,
    seed: LiveOpening,
    *,
    financing_pct: int = 0,
) -> str:
    today = now_china().date()
    start = seed.start_on or today
    if start > today or start == date.min:
        raise ValueError("请选择不晚于今天且有前一日的跟踪起始日。")
    day = start - timedelta(days=1)
    financing = uses_margin(strategy) or financing_pct > 0
    if financing and seed.credit is None and not seed.stocks and not seed.debt:
        seed = seed.model_copy(update={"credit": Decimal(0)})
    if financing != (seed.credit is not None) or (not financing and seed.debt):
        raise ValueError("融资策略请核对券商剩余额度，现金策略请使用无负债的资金。")
    if seed.cash + sum(p.qty * p.price for p in seed.stocks) <= seed.debt:
        raise ValueError("请核对初始资金、持仓和负债，净资产须大于零。")
    available = seed.cash if seed.available is None else seed.available
    positions = []
    for p in seed.stocks:
        suffix = ".SH" if p.symbol.startswith(("5", "6")) else ".SZ"
        symbol = p.symbol + suffix
        if not get_instrument_by_market_symbol(db, "CN", symbol):
            symbol = p.symbol
        positions.append(
            OpeningHolding(
                market="CN",
                symbol=symbol,
                quantity=Decimal(p.qty),
                available_quantity=Decimal(p.qty if p.available is None else p.available),
                reference_price=p.price,
                lots=[
                    OpeningLot(
                        opened_on=p.bought, quantity=Decimal(p.qty), cost_basis=p.cost * p.qty
                    )
                ],
            )
        )
    name = f"{strategy} 实盘 · {uuid4().hex[:6]}"
    # 内层服务各自提交，统一由外层启动事务决定是否真正写入，避免启动失败留下空账户。
    with Session(bind=db.connection(), join_transaction_mode="rollback_only") as unit:
        facts = ExternalFacts(unit, owner, roles)
        portfolio, account = facts.opening.create_portfolio(
            ExternalPortfolioCreate(
                name=name,
                base_currency="CNY",
                account=ExternalAccountCreate(name=name, currency="CNY"),
            )
        )
        facts.opening.confirm(
            portfolio.id,
            account.id,
            OpeningFactCreate(
                expected_version=0,
                effective_on=day,
                cash_balance=seed.cash,
                available_cash=available,
                source_reference="实盘启动时手工核对",
                reason="确认跟踪起始日前一日的期末账户情况",
                holdings=positions,
            ),
            str(uuid4()),
        )
        if financing:
            check = facts.manual(
                ManualFactBatch(
                    portfolio_id=portfolio.id,
                    account_id=account.id,
                    record_date=day,
                    cash_balance=seed.cash,
                    available_cash=available,
                    entries=[],
                    broker=BrokerCheck(
                        baseline=None, debt=seed.debt, credit=seed.credit or Decimal(0), sellable={}
                    ),
                ),
                str(uuid4()),
            )
            facts.confirm(
                portfolio.id,
                account.id,
                check.id,
                FactDecision(
                    expected_version=check.review_version,
                    reason="启动时已核对实际融资负债和剩余额度",
                ),
            )
        return account.id
