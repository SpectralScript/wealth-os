from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.data_products import (
    create_pipeline_run_use_case,
    execute_pipeline_run_use_case,
    query_pipeline_lineage,
)
from app.artifacts.storage import LocalObjectStorage
from app.core.config import Settings
from app.core.time import CHINA_TZ, now_china
from app.db.base import Base
from app.models import (
    Account,
    AuditLog,
    CashMovement,
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    Market,
    Order,
    OrderPlan,
    Portfolio,
    Position,
    PositionLot,
    Trade,
    TradeLotAllocation,
    User,
)
from app.schemas.data_products import DataPipelineRunCreate
from app.services.reviews import rebuild_daily_performance


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def test_rebuild_daily_performance_reconciles_ledger_and_strategy_source(
    tmp_path,
) -> None:
    performance_date = now_china().date()
    with build_session() as db:
        user = User(
            email="performance-rebuild@example.com",
            display_name="绩效重建用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="自动绩效组合",
            base_currency="CNY",
            status="active",
        )
        account = Account(
            portfolio=portfolio,
            name="模拟账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("98998"),
            available_cash=Decimal("98998"),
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
        provider = DataProviderRecord(
            code="performance-fixture",
            name="绩效行情",
            provider_type="file",
            config={},
            is_active=True,
        )
        plan = OrderPlan(
            user=user,
            portfolio=portfolio,
            instrument=instrument,
            source_type="research_signal",
            source_id="signal-v1",
            market="CN",
            symbol=instrument.symbol,
            side="buy",
            order_type="limit",
            quantity=Decimal("10"),
            limit_price=Decimal("100"),
            estimated_amount=Decimal("1000"),
            status="filled",
            risk_status="passed",
        )
        order = Order(
            user=user,
            portfolio=portfolio,
            account=account,
            order_plan=plan,
            instrument=instrument,
            broker_type="simulated",
            client_order_id="performance-order",
            idempotency_key="performance-order",
            market="CN",
            symbol=instrument.symbol,
            side="buy",
            order_type="limit",
            quantity=Decimal("10"),
            filled_quantity=Decimal("10"),
            remaining_quantity=Decimal("0"),
            average_fill_price=Decimal("100"),
            limit_price=Decimal("100"),
            status="filled",
        )
        traded_at = datetime.combine(
            performance_date,
            time(hour=14, minute=30),
            tzinfo=CHINA_TZ,
        )
        trade = Trade(
            user=user,
            portfolio=portfolio,
            account=account,
            order=order,
            broker_type="simulated",
            execution_id="performance-fill",
            instrument=instrument,
            market="CN",
            symbol=instrument.symbol,
            side="buy",
            quantity=Decimal("10"),
            reference_price=Decimal("100"),
            price=Decimal("100"),
            amount=Decimal("1000"),
            gross_amount=Decimal("1000"),
            commission=Decimal("2"),
            tax=Decimal("0"),
            fee=Decimal("2"),
            slippage=Decimal("0"),
            net_cash_effect=Decimal("-1002"),
            currency="CNY",
            traded_at=traded_at,
        )
        position = Position(
            portfolio=portfolio,
            account=account,
            instrument=instrument,
            market="CN",
            symbol=instrument.symbol,
            quantity=Decimal("10"),
            available_quantity=Decimal("10"),
            average_cost=Decimal("100"),
            last_price=Decimal("100"),
            market_value=Decimal("1000"),
            industry="银行",
        )
        position_lot = PositionLot(
            portfolio=portfolio,
            account=account,
            instrument=instrument,
            opened_by_trade=trade,
            source_type="research_signal",
            source_id="signal-v1",
            opened_at=traded_at,
            original_quantity=Decimal("10"),
            remaining_quantity=Decimal("10"),
            unit_cost=Decimal("100.2"),
            original_cost_basis=Decimal("1002"),
            remaining_cost_basis=Decimal("1002"),
            currency="CNY",
            status="open",
            provenance={"model_version": "position-lot-fifo-v1"},
        )
        lot_allocation = TradeLotAllocation(
            trade=trade,
            position_lot=position_lot,
            allocation_type="open",
            quantity=Decimal("10"),
            cost_basis=Decimal("1002"),
            proceeds=Decimal("0"),
            fee=Decimal("2"),
            realized_pnl=Decimal("0"),
            provenance={"model_version": "position-lot-fifo-v1"},
        )
        movement = CashMovement(
            account=account,
            movement_date=performance_date,
            amount=Decimal("-1002"),
            currency="CNY",
            movement_type="trade",
            reference_type="order",
            reference_id="performance-order",
        )
        bars = [
            DailyBarRecord(
                provider=provider,
                instrument=instrument,
                market="CN",
                symbol=instrument.symbol,
                trade_date=trade_date,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=100000,
                amount=price * Decimal("100000"),
            )
            for trade_date, price in (
                (performance_date - timedelta(days=1), Decimal("95")),
                (performance_date, Decimal("110")),
            )
        ]
        db.add_all(
            [
                user,
                portfolio,
                account,
                market,
                exchange,
                instrument,
                provider,
                plan,
                order,
                trade,
                position,
                position_lot,
                lot_allocation,
                movement,
                *bars,
            ]
        )
        db.flush()
        settings = Settings(artifact_local_root=str(tmp_path))
        run = create_pipeline_run_use_case(
            db,
            product_code="cn_a_daily_bars",
            payload=DataPipelineRunCreate(
                start=performance_date - timedelta(days=1),
                end=performance_date,
                symbols=[instrument.symbol],
                release_alias="production",
            ),
            user_id=user.id,
            idempotency_key="performance-consumer-snapshot",
        )
        dataset_snapshot = execute_pipeline_run_use_case(
            db,
            pipeline_run_id=run.id,
            settings=settings,
            storage=LocalObjectStorage(str(tmp_path)),
        )
        assert dataset_snapshot is not None

        performance = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=performance_date,
            settings=settings,
        )
        db.commit()
        db.expire_all()
        repeated = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=performance_date,
            settings=settings,
        )

        assert repeated.id == performance.id
        assert performance.status == "ready"
        assert performance.model_version == "close-to-close-lot-ledger-v8"
        assert performance.generation == 1
        assert performance.dataset_snapshot_id == dataset_snapshot.id
        assert performance.dataset_release_id is not None
        assert performance.dataset_read_mode == "dataset_snapshot"
        assert performance.dataset_query_summary["dual_read_status"] == "matched"
        assert performance.beginning_equity == Decimal("100000")
        assert performance.ending_equity == Decimal("100098")
        assert performance.return_rate == Decimal("0.00098000")
        assert performance.realized_pnl == Decimal("0")
        assert performance.unrealized_pnl == Decimal("100")
        assert performance.fee == Decimal("2")
        assert performance.data_lineage["position_lot_ids"] == [position_lot.id]
        assert performance.data_lineage["dataset_snapshot_id"] == dataset_snapshot.id
        assert (
            performance.data_lineage["price_adjustment_policy"]
            == "raw_close_plus_corporate_action_ledger"
        )
        assert (
            performance.data_lineage["adjustment_factor_dataset"]["dual_read_status"]
            == "not_applicable"
        )
        assert (
            performance.data_lineage["corporate_action_dataset"]["dual_read_status"]
            == "not_applicable"
        )
        lineage = query_pipeline_lineage(db, pipeline_run_id=run.id)
        assert any(
            consumer.consumer_type == "performance_daily" and consumer.consumer_id == performance.id
            for consumer in lineage.consumers
        )
        by_strategy = performance.attribution["by_strategy"]
        assert isinstance(by_strategy, list)
        by_instrument = performance.attribution["by_instrument"]
        assert isinstance(by_instrument, list)
        assert by_instrument[0]["industry"] == "银行"
        by_currency = performance.attribution["by_currency"]
        assert isinstance(by_currency, list)
        assert by_currency[0]["currency"] == "CNY"
        assert Decimal(str(by_currency[0]["instrument_pnl"])) == Decimal("98")
        assert Decimal(str(by_currency[0]["cash_fx_pnl"])) == Decimal("0")
        assert Decimal(str(by_currency[0]["net_pnl"])) == Decimal("98")
        assert Decimal(str(by_currency[0]["fee"])) == Decimal("2")
        assert by_currency[0]["instrument_ids"] == [instrument.id]
        assert any(
            row["source"] == "research_signal:signal-v1"
            and Decimal(str(row["net_pnl"])) == Decimal("98")
            for row in by_strategy
            if isinstance(row, dict)
        )
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "reviews.performance_rebuilt",
                AuditLog.entity_id == performance.id,
            )
        )
        assert audit is not None

        bars[-1].close = Decimal("111")
        db.flush()
        with pytest.raises(
            ValueError,
            match="production Snapshot 与兼容日线热投影不一致",
        ):
            rebuild_daily_performance(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                performance_date=performance_date,
                settings=settings,
            )
