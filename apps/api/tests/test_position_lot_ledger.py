from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    Exchange,
    Instrument,
    Market,
    Order,
    OrderPlan,
    Portfolio,
    PositionLot,
    Strategy,
    StrategyVersion,
    Trade,
    TradeLotAllocation,
    User,
)
from app.services.orders import apply_trade_to_position
from app.services.position_lots import apply_trade_to_lot_ledger


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def test_buy_splits_strategy_lots_and_sell_closes_fifo_with_realized_pnl() -> None:
    with build_session() as db:
        user = User(
            email="position-lot@example.com",
            display_name="持仓批次用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="批次账本组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("100000"),
            available_cash=Decimal("100000"),
        )
        market = Market(
            code="CN",
            name="中国内地",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="510300.SH",
            name="沪深300ETF",
            instrument_type="etf",
            lot_size=1,
            tick_size="0.01",
            listing_status="listed",
        )
        momentum = Strategy(code="lot_momentum", name="批次动量", is_active=True)
        value = Strategy(code="lot_value", name="批次价值", is_active=True)
        momentum_v1 = StrategyVersion(
            strategy=momentum,
            version="v1",
            parameters={},
            is_active=True,
        )
        value_v1 = StrategyVersion(
            strategy=value,
            version="v1",
            parameters={},
            is_active=True,
        )
        db.add_all(
            [
                user,
                portfolio,
                account,
                market,
                exchange,
                instrument,
                momentum,
                value,
                momentum_v1,
                value_v1,
            ]
        )
        db.flush()

        buy_plan = OrderPlan(
            user=user,
            portfolio=portfolio,
            instrument=instrument,
            source_type="rebalance_proposal",
            source_id="proposal-v1",
            market="CN",
            symbol=instrument.symbol,
            side="buy",
            order_type="limit",
            quantity=Decimal("10"),
            limit_price=Decimal("100"),
            estimated_amount=Decimal("1000"),
            ownership_allocation=[
                {
                    "weight": "0.6",
                    "source_type": "target_strategy_sleeve",
                    "source_id": "momentum-sleeve",
                    "strategy_id": momentum.id,
                    "strategy_version_id": momentum_v1.id,
                    "strategy_code": momentum.code,
                    "strategy_version": momentum_v1.version,
                },
                {
                    "weight": "0.4",
                    "source_type": "target_strategy_sleeve",
                    "source_id": "value-sleeve",
                    "strategy_id": value.id,
                    "strategy_version_id": value_v1.id,
                    "strategy_code": value.code,
                    "strategy_version": value_v1.version,
                },
            ],
            status="filled",
            risk_status="PASS",
        )
        buy_order = _order(
            user=user,
            portfolio=portfolio,
            account=account,
            plan=buy_plan,
            instrument=instrument,
            side="buy",
            quantity=Decimal("10"),
            suffix="buy",
        )
        buy_trade = _trade(
            user=user,
            portfolio=portfolio,
            account=account,
            order=buy_order,
            instrument=instrument,
            side="buy",
            quantity=Decimal("10"),
            price=Decimal("100"),
            fee=Decimal("2"),
            suffix="buy",
            traded_at=now_china() - timedelta(hours=1),
        )
        db.add_all([buy_plan, buy_order, buy_trade])
        db.flush()
        apply_trade_to_lot_ledger(db, order=buy_order, trade=buy_trade)
        position = apply_trade_to_position(db, order=buy_order, trade=buy_trade)
        db.flush()

        lots = list(
            db.scalars(
                select(PositionLot).order_by(
                    PositionLot.opened_at,
                    PositionLot.created_at,
                    PositionLot.id,
                )
            )
        )
        assert [lot.remaining_quantity for lot in lots] == [
            Decimal("6.0000"),
            Decimal("4.0000"),
        ]
        assert [lot.remaining_cost_basis for lot in lots] == [
            Decimal("601.2000"),
            Decimal("400.8000"),
        ]
        assert position.average_cost == Decimal("100.2000")

        sell_plan = OrderPlan(
            user=user,
            portfolio=portfolio,
            instrument=instrument,
            source_type="manual",
            source_id="take-profit",
            market="CN",
            symbol=instrument.symbol,
            side="sell",
            order_type="limit",
            quantity=Decimal("5"),
            limit_price=Decimal("110"),
            estimated_amount=Decimal("550"),
            status="filled",
            risk_status="PASS",
        )
        sell_order = _order(
            user=user,
            portfolio=portfolio,
            account=account,
            plan=sell_plan,
            instrument=instrument,
            side="sell",
            quantity=Decimal("5"),
            suffix="sell",
        )
        sell_trade = _trade(
            user=user,
            portfolio=portfolio,
            account=account,
            order=sell_order,
            instrument=instrument,
            side="sell",
            quantity=Decimal("5"),
            price=Decimal("110"),
            fee=Decimal("1"),
            suffix="sell",
            traded_at=now_china(),
        )
        db.add_all([sell_plan, sell_order, sell_trade])
        db.flush()
        allocations = apply_trade_to_lot_ledger(
            db,
            order=sell_order,
            trade=sell_trade,
        )
        position = apply_trade_to_position(db, order=sell_order, trade=sell_trade)
        db.flush()

        assert len(allocations) == 1
        assert allocations[0].position_lot_id == lots[0].id
        assert allocations[0].cost_basis == Decimal("501.0000")
        assert allocations[0].proceeds == Decimal("550.0000")
        assert allocations[0].fee == Decimal("1.0000")
        assert allocations[0].realized_pnl == Decimal("48.0000")
        assert lots[0].remaining_quantity == Decimal("1.0000")
        assert lots[0].remaining_cost_basis == Decimal("100.2000")
        assert lots[1].remaining_quantity == Decimal("4.0000")
        assert position.quantity == Decimal("5")
        assert position.average_cost == Decimal("100.2000")
        assert (
            db.scalar(
                select(TradeLotAllocation).where(
                    TradeLotAllocation.trade_id == sell_trade.id
                )
            )
            is not None
        )


def _order(
    *,
    user: User,
    portfolio: Portfolio,
    account: Account,
    plan: OrderPlan,
    instrument: Instrument,
    side: str,
    quantity: Decimal,
    suffix: str,
) -> Order:
    return Order(
        user=user,
        portfolio=portfolio,
        account=account,
        order_plan=plan,
        instrument=instrument,
        broker_type="simulated",
        client_order_id=f"lot-{suffix}",
        idempotency_key=f"lot-{suffix}",
        market="CN",
        symbol=instrument.symbol,
        side=side,
        order_type="limit",
        quantity=quantity,
        filled_quantity=quantity,
        remaining_quantity=Decimal("0"),
        average_fill_price=Decimal("100"),
        limit_price=Decimal("100"),
        status="filled",
    )


def _trade(
    *,
    user: User,
    portfolio: Portfolio,
    account: Account,
    order: Order,
    instrument: Instrument,
    side: str,
    quantity: Decimal,
    price: Decimal,
    fee: Decimal,
    suffix: str,
    traded_at: datetime,
) -> Trade:
    gross_amount = quantity * price
    net_cash_effect = (
        gross_amount - fee if side == "sell" else -(gross_amount + fee)
    )
    return Trade(
        user=user,
        portfolio=portfolio,
        account=account,
        order=order,
        broker_type="simulated",
        execution_id=f"lot-{suffix}",
        instrument=instrument,
        market="CN",
        symbol=instrument.symbol,
        side=side,
        quantity=quantity,
        reference_price=price,
        price=price,
        amount=gross_amount,
        gross_amount=gross_amount,
        commission=fee,
        tax=Decimal("0"),
        fee=fee,
        slippage=Decimal("0"),
        net_cash_effect=net_cash_effect,
        currency="CNY",
        traded_at=traded_at,
    )
