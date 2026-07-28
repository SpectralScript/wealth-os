from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    AuditLog,
    BrokerSafetySwitch,
    CashMovement,
    DataQualityIssue,
    DatasetRelease,
    DatasetSnapshot,
    Exchange,
    Instrument,
    InstrumentTradingStatus,
    Market,
    MarketCalendar,
    OrderPlan,
    Portfolio,
    Position,
    RiskRule,
    Trade,
    User,
)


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


def create_order_fixture(db: Session, *, available_cash: Decimal = Decimal("100000.00")):
    market = Market(code="CN", name="A 股", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    instruments = [
        Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        ),
        Instrument(
            market=market,
            exchange=exchange,
            symbol="000001.SZ",
            name="平安银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        ),
    ]
    user = User(
        email="order-service@example.com",
        display_name="订单服务用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="订单服务组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟现金账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=available_cash,
        available_cash=available_cash,
    )
    rule = RiskRule(
        portfolio=portfolio,
        rule_code="cash_check",
        name="现金检查",
        severity="critical",
        status="active",
        parameters={},
        effective_from=date(2026, 5, 15),
    )
    db.add_all([market, exchange, *instruments, user, portfolio, account, rule])
    db.flush()
    return user, portfolio


def test_create_order_plan_starts_as_draft_pending_risk() -> None:
    from app.services.orders import create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        assert plan.status == "draft"
        assert plan.risk_status == "PENDING"
        assert plan.estimated_amount == Decimal("10500.0000")
        assert plan.estimated_execution_price == Decimal("10.5053")
        assert plan.estimated_gross_amount == Decimal("10505.3000")
        assert plan.estimated_commission == Decimal("5.0000")
        assert plan.estimated_tax == Decimal("0.1100")
        assert plan.estimated_fee == Decimal("5.1100")
        assert plan.estimated_slippage == Decimal("5.3000")
        assert plan.estimated_net_cash_effect == Decimal("-10510.4100")
        assert plan.cost_model_version == "transaction-cost-v2"
        assert plan.cost_profile["market"] == "CN"
        assert plan.estimated_fee_breakdown == [
            {
                "code": "broker_commission",
                "name": "券商佣金",
                "category": "commission",
                "basis": "notional_and_quantity",
                "amount": "5.0000",
            },
            {
                "code": "cn_transfer_fee",
                "name": "证券过户费",
                "category": "tax",
                "basis": "notional",
                "amount": "0.1100",
            },
        ]
        assert plan.instrument_id is not None


def test_create_order_plan_normalizes_market_and_symbol() -> None:
    from app.services.orders import create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market=" cn ",
            symbol=" 600000.ss ",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        assert plan.market == "CN"
        assert plan.symbol == "600000.SS"
        assert plan.instrument_id is not None


def test_create_order_plan_rejects_unknown_instrument() -> None:
    from app.models import OrderPlan
    from app.services.orders import OrderPlanValidationError, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        with pytest.raises(OrderPlanValidationError, match="证券主数据"):
            create_order_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol="999999.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
            )

        assert db.scalars(select(OrderPlan)).all() == []


def test_create_order_plan_rejects_blank_market_or_symbol() -> None:
    from app.models import OrderPlan
    from app.services.orders import OrderPlanValidationError, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        with pytest.raises(OrderPlanValidationError, match="市场和证券代码"):
            create_order_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_type="manual",
                source_id=None,
                market="   ",
                symbol="600000.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
            )
        with pytest.raises(OrderPlanValidationError, match="市场和证券代码"):
            create_order_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol="   ",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
            )

        assert db.scalars(select(OrderPlan)).all() == []


def test_create_order_plan_rejects_unknown_side() -> None:
    from app.models import OrderPlan
    from app.services.orders import OrderPlanValidationError, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        with pytest.raises(OrderPlanValidationError, match="交易方向"):
            create_order_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol="600000.SS",
                side="hold",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=Decimal("10.5000"),
            )

        assert db.scalars(select(OrderPlan)).all() == []


def test_create_order_plan_rejects_market_order_until_risk_check_supports_it() -> None:
    from app.models import OrderPlan
    from app.services.orders import OrderPlanValidationError, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        with pytest.raises(OrderPlanValidationError, match="限价单"):
            create_order_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol="600000.SS",
                side="buy",
                order_type="market",
                quantity=Decimal("1000"),
                limit_price=None,
            )

        assert db.scalars(select(OrderPlan)).all() == []


def test_create_order_plan_rejects_limit_order_without_price() -> None:
    from app.models import OrderPlan
    from app.services.orders import OrderPlanValidationError, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)

        with pytest.raises(OrderPlanValidationError, match="限价"):
            create_order_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_type="manual",
                source_id=None,
                market="CN",
                symbol="600000.SS",
                side="buy",
                order_type="limit",
                quantity=Decimal("1000"),
                limit_price=None,
            )

        assert db.scalars(select(OrderPlan)).all() == []


def test_run_risk_check_moves_passed_plan_to_risk_checked() -> None:
    from app.services.orders import create_order_plan, run_order_plan_risk_check

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        result = run_order_plan_risk_check(db, order_plan=plan, trade_date=date(2026, 5, 15))

        assert result.status == "PASS"
        assert plan.risk_status == "PASS"
        assert plan.status == "risk_checked"
        assert plan.risk_result_id == result.id
        assert (
            plan.dataset_query_summary["price_adjustment_policy"]
            == "raw_price_plus_corporate_action_ledger"
        )
        assert plan.dataset_query_summary["adjustment_factor_dataset"]["read_mode"] == (
            "legacy_hot_projection"
        )
        assert plan.dataset_query_summary["adjustment_factor_dataset"]["usage_role"] == (
            "evidence_only_raw_trading_policy"
        )
        assert plan.dataset_query_summary["corporate_action_dataset"]["usage_role"] == (
            "source_evidence_for_execution_ledger"
        )


def test_blocked_order_plan_cannot_be_approved() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db, available_cash=Decimal("100.00"))
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.risk_status = "BLOCK"

        with pytest.raises(OrderApprovalError, match="BLOCK"):
            approve_order_plan(db, order_plan=plan)


def test_warn_order_plan_requires_reason_before_approval() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "WARN"

        with pytest.raises(OrderApprovalError, match="WARN"):
            approve_order_plan(db, order_plan=plan)


def test_warn_order_plan_rejects_blank_reason_before_approval() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "WARN"

        with pytest.raises(OrderApprovalError, match="WARN"):
            approve_order_plan(db, order_plan=plan, warn_reason="   ")

        assert plan.status == "risk_checked"
        assert plan.warn_reason is None


def test_warn_order_plan_stores_trimmed_reason_after_approval() -> None:
    from app.services.orders import approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "WARN"

        approve_order_plan(
            db,
            order_plan=plan,
            warn_reason="  单笔金额接近阈值，已复核现金余量。  ",
        )

        assert plan.warn_reason == "单笔金额接近阈值，已复核现金余量。"
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "orders.plan_approve"))
        assert audit is not None
        assert audit.details["warn_reason"] == "单笔金额接近阈值，已复核现金余量。"


def test_emergency_stop_blocks_order_plan_approval() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "PASS"
        db.add(
            BrokerSafetySwitch(
                portfolio=portfolio,
                scope_type="portfolio",
                scope_id=portfolio.id,
                broker_type="*",
                environment="*",
                switch_code="emergency_stop",
                is_active=True,
                reason="暂停交易。",
            )
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="安全门"):
            approve_order_plan(db, order_plan=plan)

        assert plan.status == "risk_checked"
        assert (
            db.scalars(select(AuditLog).where(AuditLog.action == "orders.plan_approve")).all() == []
        )


def test_open_data_quality_issue_blocks_order_plan_approval() -> None:
    from app.services.orders import OrderApprovalError, approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "PASS"
        db.add(
            DataQualityIssue(
                dataset="daily_bars",
                provider_code="tushare",
                market="CN",
                symbol="600000.SS",
                issue_type="STALE_DATA",
                severity="warning",
                description="日线数据过期，不能用于当日交易确认。",
                status="OPEN",
            )
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="数据质量"):
            approve_order_plan(db, order_plan=plan)

        assert plan.status == "risk_checked"
        assert (
            db.scalars(select(AuditLog).where(AuditLog.action == "orders.plan_approve")).all() == []
        )
        blocked_audit = db.scalar(
            select(AuditLog).where(AuditLog.action == "orders.plan_approve_blocked")
        )
        assert blocked_audit is not None
        assert blocked_audit.details["reason"] == "data_quality_issue"


def test_unrelated_or_resolved_data_quality_issue_does_not_block_order_plan_approval() -> None:
    from app.services.orders import approve_order_plan, create_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "PASS"
        db.add_all(
            [
                DataQualityIssue(
                    dataset="daily_bars",
                    provider_code="tushare",
                    market="CN",
                    symbol="000001.SZ",
                    issue_type="STALE_DATA",
                    severity="warning",
                    description="其他标的数据过期。",
                    status="OPEN",
                ),
                DataQualityIssue(
                    dataset="daily_bars",
                    provider_code="tushare",
                    market="CN",
                    symbol="600000.SS",
                    issue_type="STALE_DATA",
                    severity="warning",
                    description="已关闭的问题不应阻断。",
                    status="RESOLVED",
                ),
            ]
        )
        db.flush()

        approve_order_plan(db, order_plan=plan)

        assert plan.status == "approved"


def test_approve_and_reject_order_plan_write_audit_logs() -> None:
    from app.services.orders import approve_order_plan, create_order_plan, reject_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        approved_plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )
        approved_plan.status = "risk_checked"
        approved_plan.risk_status = "PASS"
        rejected_plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="000001.SZ",
            side="sell",
            order_type="limit",
            quantity=Decimal("500"),
            limit_price=Decimal("12.0000"),
        )

        approve_order_plan(db, order_plan=approved_plan)
        reject_order_plan(db, order_plan=rejected_plan, reason="暂不交易。")
        db.commit()

        actions = list(
            db.scalars(
                select(AuditLog.action)
                .where(AuditLog.action.in_(["orders.plan_approve", "orders.plan_reject"]))
                .order_by(AuditLog.created_at.asc())
            )
        )
        assert actions == ["orders.plan_approve", "orders.plan_reject"]


def test_reject_order_plan_rejects_blank_reason() -> None:
    from app.services.orders import OrderPlanValidationError, create_order_plan, reject_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        with pytest.raises(OrderPlanValidationError, match="拒绝原因"):
            reject_order_plan(db, order_plan=plan, reason="   ")

        assert plan.status == "draft"
        assert plan.rejected_at is None
        assert db.scalars(select(AuditLog)).all() == []


def test_reject_order_plan_stores_trimmed_reason_in_audit() -> None:
    from app.services.orders import create_order_plan, reject_order_plan

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("1000"),
            limit_price=Decimal("10.5000"),
        )

        reject_order_plan(db, order_plan=plan, reason="  价格偏离计划区间，暂不执行。  ")

        audit = db.scalar(select(AuditLog).where(AuditLog.action == "orders.plan_reject"))
        assert audit is not None
        assert audit.details["reason"] == "价格偏离计划区间，暂不执行。"


def create_approved_plan(
    db: Session,
    *,
    side: str = "buy",
    symbol: str = "600000.SS",
    quantity: Decimal = Decimal("1000"),
    limit_price: Decimal = Decimal("10.5000"),
):
    from app.services.orders import approve_order_plan, create_order_plan

    user, portfolio = create_order_fixture(db)
    plan = create_order_plan(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        source_type="manual",
        source_id=None,
        market="CN",
        symbol=symbol,
        side=side,
        order_type="limit",
        quantity=quantity,
        limit_price=limit_price,
    )
    plan.status = "risk_checked"
    plan.risk_status = "PASS"
    approve_order_plan(db, order_plan=plan)
    return user, portfolio, portfolio.accounts[0], plan


def test_simulated_buy_order_can_fill_and_create_trade() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-001",
        )
        trade = simulate_fill_order(db, order=order)

        assert order.status == "filled"
        assert plan.status == "filled"
        assert trade.order_id == order.id
        assert plan.instrument_id is not None
        assert order.instrument_id == plan.instrument_id
        assert trade.instrument_id == plan.instrument_id
        assert trade.quantity == Decimal("1000.0000")
        assert trade.reference_price == Decimal("10.5000")
        assert trade.price == Decimal("10.5053")
        assert trade.gross_amount == Decimal("10505.3000")
        assert trade.commission == Decimal("5.0000")
        assert trade.tax == Decimal("0.1100")
        assert trade.fee == Decimal("5.1100")
        assert trade.slippage == Decimal("5.3000")
        assert trade.net_cash_effect == Decimal("-10510.4100")
        assert trade.cost_model_version == "transaction-cost-v2"


def test_order_plan_cannot_be_submitted_to_a_different_planned_account() -> None:
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(db)
        other_account = Account(
            portfolio=portfolio,
            name="其他账户",
            account_type="simulated",
            currency="CNY",
            cash_balance=Decimal("100000"),
            available_cash=Decimal("100000"),
        )
        db.add(other_account)
        plan.planned_account_id = account.id
        db.flush()

        with pytest.raises(OrderApprovalError, match="冻结计划账户"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=other_account.id,
                idempotency_key="planned-account-mismatch",
            )


def test_fill_updates_same_position_after_ticker_change() -> None:
    from app.models import Instrument
    from app.services.orders import (
        approve_order_plan,
        create_order_plan,
        simulate_fill_order,
        submit_order_plan,
    )

    with build_session() as db:
        user, portfolio = create_order_fixture(db)
        account = portfolio.accounts[0]
        instrument = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SS"))
        assert instrument is not None
        position = Position(
            portfolio=portfolio,
            account=account,
            instrument=instrument,
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("1000"),
            average_cost=Decimal("10.0000"),
            last_price=Decimal("10.0000"),
            market_value=Decimal("10000.0000"),
        )
        db.add(position)
        instrument.symbol = "600001.SS"
        db.flush()

        plan = create_order_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600001.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("100"),
            limit_price=Decimal("11.0000"),
        )
        plan.status = "risk_checked"
        plan.risk_status = "PASS"
        approve_order_plan(db, order_plan=plan)
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-ticker-change",
        )
        simulate_fill_order(db, order=order)

        positions = list(db.scalars(select(Position).where(Position.account_id == account.id)))
        assert positions == [position]
        assert position.instrument_id == instrument.id
        assert position.symbol == "600001.SS"
        assert position.quantity == Decimal("1100.0000")


def test_simulated_buy_fill_deducts_cash_and_records_cash_movement() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-002",
        )
        assert order.reservation_status == "active"
        assert order.reserved_cash == Decimal("10510.4100")
        assert order.reserved_quantity == Decimal("1000.0000")
        assert account.available_cash == Decimal("89489.5900")
        simulate_fill_order(db, order=order)

        movement = db.scalar(select(CashMovement).where(CashMovement.reference_id == order.id))
        assert account.cash_balance == Decimal("89489.5900")
        assert account.available_cash == Decimal("89489.5900")
        assert movement is not None
        assert movement.amount == Decimal("-10510.4100")
        assert movement.movement_type == "trade"
        assert order.reservation_status == "released"
        assert order.reserved_cash == Decimal("0.0000")
        assert order.reserved_quantity == Decimal("0.0000")


def test_simulated_buy_partial_fills_keep_remaining_cash_reserved() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(db)
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-partial",
        )

        first_trade = simulate_fill_order(
            db,
            order=order,
            fill_quantity=Decimal("400"),
        )

        assert order.status == "partially_filled"
        assert plan.status == "partially_filled"
        assert order.filled_quantity == Decimal("400.0000")
        assert order.remaining_quantity == Decimal("600.0000")
        assert order.average_fill_price == Decimal("10.5053")
        assert order.reservation_status == "active"
        assert order.reserved_cash == Decimal("6303.2500")
        assert order.reserved_quantity == Decimal("600.0000")
        assert account.cash_balance == Decimal("95792.8400")
        assert account.available_cash == Decimal("89489.5900")
        assert first_trade.commission == Decimal("5.0000")
        assert first_trade.tax == Decimal("0.0400")
        assert first_trade.net_cash_effect == Decimal("-4207.1600")
        assert first_trade.execution_id.endswith("-400.0000")
        position = db.scalar(select(Position).where(Position.portfolio_id == portfolio.id))
        assert position is not None
        assert position.quantity == Decimal("400.0000")

        second_trade = simulate_fill_order(
            db,
            order=order,
            fill_quantity=Decimal("600"),
        )

        assert order.status == "filled"
        assert plan.status == "filled"
        assert order.filled_quantity == Decimal("1000.0000")
        assert order.remaining_quantity == Decimal("0.0000")
        assert order.reservation_status == "released"
        assert order.reserved_cash == Decimal("0.0000")
        assert order.reserved_quantity == Decimal("0.0000")
        assert second_trade.commission == Decimal("0.0000")
        assert second_trade.tax == Decimal("0.0700")
        assert second_trade.net_cash_effect == Decimal("-6303.2500")
        assert second_trade.execution_id.endswith("-1000.0000")
        assert account.cash_balance == Decimal("89489.5900")
        assert account.available_cash == Decimal("89489.5900")
        assert position.quantity == Decimal("1000.0000")
        assert (
            sum(
                (trade.fee for trade in order.trades),
                Decimal("0"),
            )
            == plan.estimated_fee
        )


def test_simulated_sell_partial_fill_then_cancel_keeps_only_remainder_reserved() -> None:
    from app.services.orders import cancel_order, simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(
            db,
            side="sell",
            quantity=Decimal("200"),
            limit_price=Decimal("12.0000"),
        )
        position = Position(
            portfolio=portfolio,
            account=account,
            instrument_id=plan.instrument_id,
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("1000"),
            average_cost=Decimal("10"),
            last_price=Decimal("12"),
            market_value=Decimal("12000"),
        )
        db.add(position)
        db.flush()
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-sell-partial-cancel",
        )

        simulate_fill_order(
            db,
            order=order,
            fill_quantity=Decimal("50"),
        )

        assert order.status == "partially_filled"
        assert order.filled_quantity == Decimal("50.0000")
        assert order.remaining_quantity == Decimal("150.0000")
        assert order.reserved_quantity == Decimal("150.0000")
        assert position.quantity == Decimal("950.0000")
        assert position.available_quantity == Decimal("800.0000")

        cancel_order(db, order=order, reason="剩余数量不再追价。")

        assert order.status == "canceled"
        assert plan.status == "canceled"
        assert order.reservation_status == "released"
        assert order.filled_quantity == Decimal("50.0000")
        assert order.remaining_quantity == Decimal("150.0000")
        assert position.quantity == Decimal("950.0000")
        assert position.available_quantity == Decimal("950.0000")


def test_simulated_partial_fill_rejects_quantity_above_remaining() -> None:
    from app.services.orders import (
        OrderPlanValidationError,
        simulate_fill_order,
        submit_order_plan,
    )

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-partial-overfill",
        )

        with pytest.raises(OrderPlanValidationError, match="剩余数量"):
            simulate_fill_order(
                db,
                order=order,
                fill_quantity=Decimal("1001"),
            )

        assert order.status == "submitted"
        assert order.filled_quantity == Decimal("0.0000")
        assert order.remaining_quantity == Decimal("1000.0000")
        assert db.scalars(select(Trade)).all() == []


def test_simulated_buy_fill_rejects_when_cash_changed_after_submission() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-buy-cash-changed",
        )
        account.cash_balance = Decimal("100.0000")
        account.available_cash = Decimal("100.0000")
        db.flush()

        with pytest.raises(ValueError, match="现金流水会导致账户现金为负"):
            simulate_fill_order(db, order=order)

        assert account.cash_balance == Decimal("100.0000")
        assert account.available_cash == Decimal("100.0000")
        assert db.scalars(select(CashMovement)).all() == []
        assert db.scalars(select(Trade)).all() == []
        assert list(db.new) == []


def test_simulated_sell_fill_increases_cash_and_reduces_position() -> None:
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(
            db,
            side="sell",
            symbol="600000.SS",
            quantity=Decimal("200"),
            limit_price=Decimal("12.0000"),
        )
        position = Position(
            portfolio=portfolio,
            account=account,
            market="CN",
            symbol="600000.SS",
            quantity=Decimal("1000"),
            available_quantity=Decimal("1000"),
            average_cost=Decimal("10.0000"),
            last_price=Decimal("12.0000"),
            market_value=Decimal("12000.0000"),
            industry="银行",
        )
        db.add(position)
        db.flush()

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-sell-001",
        )
        assert position.available_quantity == Decimal("800.0000")
        assert order.reservation_status == "active"
        assert order.reserved_quantity == Decimal("200.0000")
        trade = simulate_fill_order(db, order=order)

        assert trade.reference_price == Decimal("12.0000")
        assert trade.price == Decimal("11.9940")
        assert trade.amount == Decimal("2398.8000")
        assert trade.commission == Decimal("5.0000")
        assert trade.tax == Decimal("1.2200")
        assert trade.slippage == Decimal("1.2000")
        assert trade.net_cash_effect == Decimal("2392.5800")
        assert account.cash_balance == Decimal("102392.5800")
        assert account.available_cash == Decimal("102392.5800")
        assert position.quantity == Decimal("800.0000")
        assert position.available_quantity == Decimal("800.0000")
        assert position.market_value == Decimal("9595.2000")


def test_sell_order_without_position_is_rejected_before_submission() -> None:
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(
            db,
            side="sell",
            symbol="600000.SS",
            quantity=Decimal("200"),
            limit_price=Decimal("12.0000"),
        )
        with pytest.raises(OrderApprovalError, match="卖出预占"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="idem-sell-no-position",
            )

        assert account.cash_balance == Decimal("100000.00")
        assert account.available_cash == Decimal("100000.00")
        assert plan.status == "approved"
        assert db.scalars(select(CashMovement)).all() == []
        assert db.scalars(select(Trade)).all() == []
        assert list(db.new) == []


def test_cancel_simulated_buy_order_releases_cash_reservation() -> None:
    from app.services.orders import cancel_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-cancel-buy",
        )

        cancel_order(db, order=order, reason="价格条件已经变化。")

        assert order.status == "canceled"
        assert plan.status == "canceled"
        assert order.reservation_status == "released"
        assert order.reserved_cash == Decimal("0.0000")
        assert order.reserved_quantity == Decimal("0.0000")
        assert account.available_cash == Decimal("100000.0000")
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "orders.cancel"))
        assert audit is not None
        assert audit.details["reason"] == "价格条件已经变化。"


def test_second_buy_order_cannot_use_cash_reserved_by_first_order() -> None:
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        user, portfolio, account, first_plan = create_approved_plan(
            db,
            quantity=Decimal("9000"),
            limit_price=Decimal("10"),
        )
        submit_order_plan(
            db,
            order_plan=first_plan,
            account_id=account.id,
            idempotency_key="idem-reserve-first",
        )
        second_plan = OrderPlan(
            user_id=user.id,
            portfolio_id=portfolio.id,
            instrument_id=first_plan.instrument_id,
            source_type="manual",
            source_id=None,
            market="CN",
            symbol="600000.SS",
            side="buy",
            order_type="limit",
            quantity=Decimal("2000"),
            limit_price=Decimal("10"),
            estimated_amount=Decimal("20000"),
            status="approved",
            risk_status="PASS",
        )
        db.add(second_plan)
        db.flush()

        with pytest.raises(OrderApprovalError, match="活动订单预占"):
            submit_order_plan(
                db,
                order_plan=second_plan,
                account_id=account.id,
                idempotency_key="idem-reserve-second",
            )

        assert account.available_cash == Decimal("9931.5900")


def test_submit_order_plan_reuses_existing_order_for_same_idempotency_key() -> None:
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        first_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-reused",
        )
        second_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="idem-reused",
        )

        assert second_order.id == first_order.id
        assert len(db.scalars(select(Trade)).all()) == 0


def test_submit_order_plan_rejects_blank_idempotency_key() -> None:
    from app.models import Order
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        with pytest.raises(OrderApprovalError, match="幂等键"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="   ",
            )

        assert plan.status == "approved"
        assert db.scalars(select(Order)).all() == []


def test_submit_order_plan_stores_trimmed_idempotency_key() -> None:
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="  idem-trimmed  ",
        )

        assert order.idempotency_key == "idem-trimmed"
        assert order.client_order_id == "simulated-idem-trimmed"
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "orders.submit"))
        assert audit is not None
        assert audit.details["idempotency_key"] == "idem-trimmed"


def test_emergency_stop_blocks_simulated_order_submit_after_approval() -> None:
    from app.models import Order
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(db)
        db.add(
            BrokerSafetySwitch(
                portfolio=portfolio,
                scope_type="portfolio",
                scope_id=portfolio.id,
                broker_type="*",
                environment="*",
                switch_code="emergency_stop",
                is_active=True,
                reason="批准后暂停交易。",
            )
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="安全门"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="simulated-stop",
            )

        assert plan.status == "approved"
        assert db.scalars(select(Order)).all() == []


def test_emergency_stop_blocks_before_paper_adapter_side_effect() -> None:
    from app.core.config import Settings
    from app.models import Order
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(db)
        initial_available_cash = account.available_cash
        db.add(
            BrokerSafetySwitch(
                portfolio=portfolio,
                scope_type="portfolio",
                scope_id=portfolio.id,
                broker_type="paper",
                environment="sandbox",
                switch_code="emergency_stop",
                is_active=True,
                reason="故障演练：提交前紧急停止。",
            )
        )
        db.flush()
        adapter = PaperBrokerAdapter()

        with pytest.raises(OrderApprovalError, match="安全门"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="paper-kill-switch-drill",
                broker_type="paper",
                environment="sandbox",
                adapter=adapter,
                settings=Settings(broker_live_trading_enabled=True),
            )

        assert adapter.submitted_count == 0
        assert account.available_cash == initial_available_cash
        assert plan.status == "approved"
        assert db.scalars(select(Order)).all() == []


def test_data_quality_issue_blocks_simulated_order_submit_after_approval() -> None:
    from app.models import Order
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        db.add(
            DataQualityIssue(
                dataset="daily_bars",
                provider_code="tushare",
                market="CN",
                symbol="600000.SS",
                issue_type="STALE_DATA",
                severity="warning",
                description="批准后发现行情数据过期。",
                status="OPEN",
            )
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="数据质量"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="simulated-quality-stop",
            )

        assert plan.status == "approved"
        assert db.scalars(select(Order)).all() == []
        blocked_audit = db.scalar(
            select(AuditLog).where(AuditLog.action == "orders.submit_blocked")
        )
        assert blocked_audit is not None
        assert blocked_audit.details["reason"] == "data_quality_issue"


def test_paper_order_submit_is_blocked_when_broker_submit_is_disabled() -> None:
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        with pytest.raises(OrderApprovalError, match="安全门"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="paper-disabled",
                broker_type="paper",
                environment="sandbox",
                adapter=PaperBrokerAdapter(),
            )

        assert db.scalars(select(Trade)).all() == []
        assert db.scalars(select(AuditLog).where(AuditLog.action == "orders.submit_blocked")).all()


def test_paper_order_submit_creates_submitted_order_when_safety_passes() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        adapter = PaperBrokerAdapter()

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-pass",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=Settings(broker_live_trading_enabled=True),
        )

        assert order.broker_type == "paper"
        assert order.environment == "sandbox"
        assert order.client_order_id == "paper-paper-pass"
        assert order.broker_order_id == "paper-paper-paper-pass"
        assert order.broker_status == "accepted"
        assert order.status == "submitted"
        assert plan.status == "submitted"
        assert adapter.submitted_count == 1


def test_paper_broker_events_are_idempotent_and_apply_partial_fills() -> None:
    from app.core.config import Settings
    from app.models import BrokerOrderEvent
    from app.orders.paper import PaperBrokerAdapter
    from app.schemas.broker import BrokerOrderEventCreate
    from app.services.broker_events import ingest_broker_order_event
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(
            db,
            quantity=Decimal("100"),
        )
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-events",
            broker_type="paper",
            environment="sandbox",
            adapter=PaperBrokerAdapter(),
            settings=Settings(broker_live_trading_enabled=True),
        )
        first_payload = BrokerOrderEventCreate(
            event_id="event-fill-40",
            event_type="partial_fill",
            broker_status="partially_filled",
            execution_id="paper-exec-40",
            cumulative_filled_quantity=Decimal("40"),
            last_fill_quantity=Decimal("40"),
            fill_price=Decimal("10.4000"),
            commission=Decimal("1.0000"),
            tax=Decimal("0"),
            currency="CNY",
            occurred_at=now_china(),
            raw_payload={"sequence": 1},
        )

        first_event = ingest_broker_order_event(db, order=order, payload=first_payload)
        duplicate_event = ingest_broker_order_event(
            db,
            order=order,
            payload=first_payload,
        )

        assert duplicate_event.id == first_event.id
        assert order.status == "partially_filled"
        assert order.filled_quantity == Decimal("40")
        assert order.remaining_quantity == Decimal("60")
        assert len(db.scalars(select(Trade)).all()) == 1
        assert len(db.scalars(select(BrokerOrderEvent)).all()) == 1

        second_event = ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="event-fill-60",
                event_type="filled",
                broker_status="filled",
                execution_id="paper-exec-60",
                cumulative_filled_quantity=Decimal("100"),
                last_fill_quantity=Decimal("60"),
                fill_price=Decimal("10.4000"),
                commission=Decimal("2.0000"),
                tax=Decimal("0"),
                currency="CNY",
                occurred_at=now_china(),
                raw_payload={"sequence": 2},
            ),
        )

        assert second_event.apply_status == "applied"
        assert order.status == "filled"
        assert order.broker_status == "filled"
        assert order.filled_quantity == Decimal("100")
        assert order.remaining_quantity == Decimal("0")
        assert order.reservation_status == "released"
        assert plan.status == "filled"
        assert len(db.scalars(select(Trade)).all()) == 2
        assert account.cash_balance == Decimal("98957.0000")
        assert account.available_cash == Decimal("98957.0000")


def test_out_of_order_broker_fills_are_buffered_and_replayed() -> None:
    from app.core.config import Settings
    from app.models import BrokerOrderEvent
    from app.orders.paper import PaperBrokerAdapter
    from app.schemas.broker import BrokerOrderEventCreate
    from app.services.broker_events import ingest_broker_order_event
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(
            db,
            quantity=Decimal("100"),
        )
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-out-of-order",
            broker_type="paper",
            environment="sandbox",
            adapter=PaperBrokerAdapter(),
            settings=Settings(broker_live_trading_enabled=True),
        )
        occurred_at = now_china()
        later_event = ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="event-sequence-2",
                event_type="filled",
                broker_status="filled",
                execution_id="paper-exec-sequence-2",
                cumulative_filled_quantity=Decimal("100"),
                last_fill_quantity=Decimal("60"),
                fill_price=Decimal("10.4000"),
                commission=Decimal("2"),
                tax=Decimal("0"),
                currency="CNY",
                occurred_at=occurred_at,
                raw_payload={"sequence": 2},
            ),
        )

        assert later_event.apply_status == "pending"
        assert "等待前序事件" in (later_event.apply_error or "")
        assert order.filled_quantity == Decimal("0")
        assert len(db.scalars(select(Trade)).all()) == 0

        earlier_event = ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="event-sequence-1",
                event_type="partial_fill",
                broker_status="partially_filled",
                execution_id="paper-exec-sequence-1",
                cumulative_filled_quantity=Decimal("40"),
                last_fill_quantity=Decimal("40"),
                fill_price=Decimal("10.4000"),
                commission=Decimal("1"),
                tax=Decimal("0"),
                currency="CNY",
                occurred_at=occurred_at - timedelta(seconds=1),
                raw_payload={"sequence": 1},
            ),
        )
        db.refresh(later_event)

        assert earlier_event.apply_status == "applied"
        assert later_event.apply_status == "applied"
        assert later_event.apply_error is None
        assert order.status == "filled"
        assert order.broker_status == "filled"
        assert order.filled_quantity == Decimal("100")
        assert order.remaining_quantity == Decimal("0")
        assert plan.status == "filled"
        assert len(db.scalars(select(Trade)).all()) == 2
        assert len(db.scalars(select(BrokerOrderEvent)).all()) == 2
        audit_actions = set(db.scalars(select(AuditLog.action)).all())
        assert "orders.broker_event_buffered" in audit_actions
        assert "orders.broker_event_applied" in audit_actions


def test_conflicting_buffered_broker_terminal_event_fails_closed() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.schemas.broker import BrokerOrderEventCreate
    from app.services.broker_events import ingest_broker_order_event
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, portfolio, account, plan = create_approved_plan(
            db,
            quantity=Decimal("100"),
        )
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-terminal-conflict",
            broker_type="paper",
            environment="sandbox",
            adapter=PaperBrokerAdapter(),
            settings=Settings(broker_live_trading_enabled=True),
        )
        occurred_at = now_china()
        conflicting_event = ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="conflicting-cancel",
                event_type="canceled",
                broker_status="canceled",
                cumulative_filled_quantity=Decimal("100"),
                currency="CNY",
                occurred_at=occurred_at,
            ),
        )
        assert conflicting_event.apply_status == "pending"

        ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="full-fill-before-cancel",
                event_type="filled",
                broker_status="filled",
                execution_id="full-fill-execution",
                cumulative_filled_quantity=Decimal("100"),
                last_fill_quantity=Decimal("100"),
                fill_price=Decimal("10.4000"),
                commission=Decimal("2"),
                tax=Decimal("0"),
                currency="CNY",
                occurred_at=occurred_at - timedelta(seconds=1),
            ),
        )
        db.refresh(conflicting_event)
        event_block = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.scope_id == portfolio.id,
                BrokerSafetySwitch.switch_code == "broker_event_block",
            )
        )

        assert order.status == "filled"
        assert conflicting_event.apply_status == "failed"
        assert "只有活动订单" in (conflicting_event.apply_error or "")
        assert event_block is not None
        assert event_block.is_active is True
        assert "conflicting-cancel" in (event_block.reason or "")


def test_broker_statement_reconciles_execution_fees_in_bounded_window() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.schemas.broker import (
        BrokerExecutionSnapshot,
        BrokerOrderEventCreate,
        BrokerPositionSnapshot,
        ReconciliationCreate,
    )
    from app.services.broker_events import ingest_broker_order_event
    from app.services.orders import submit_order_plan
    from app.services.reconciliation import run_broker_reconciliation

    with build_session() as db:
        user, portfolio, account, plan = create_approved_plan(
            db,
            quantity=Decimal("100"),
        )
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-fee-statement",
            broker_type="paper",
            environment="sandbox",
            adapter=PaperBrokerAdapter(),
            settings=Settings(broker_live_trading_enabled=True),
        )
        occurred_at = now_china()
        event = ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="statement-fill",
                event_type="filled",
                broker_status="filled",
                execution_id="statement-execution",
                cumulative_filled_quantity=Decimal("100"),
                last_fill_quantity=Decimal("100"),
                fill_price=Decimal("10.4000"),
                commission=Decimal("2"),
                tax=Decimal("0"),
                currency="CNY",
                occurred_at=occurred_at,
            ),
        )
        assert event.apply_status == "applied"
        position = db.scalar(select(Position).where(Position.account_id == account.id))
        assert position is not None
        assert order.broker_order_id is not None
        window_start = occurred_at - timedelta(seconds=1)
        as_of = occurred_at + timedelta(seconds=1)

        def reconciliation_payload(
            commission: Decimal,
        ) -> ReconciliationCreate:
            return ReconciliationCreate(
                portfolio_id=portfolio.id,
                account_id=account.id,
                broker_type="paper",
                environment="sandbox",
                as_of=as_of,
                cash_balance=account.cash_balance,
                available_cash=account.available_cash,
                currency=account.currency,
                positions=[
                    BrokerPositionSnapshot(
                        instrument_id=position.instrument_id,
                        market=position.market,
                        symbol=position.symbol,
                        quantity=position.quantity,
                        available_quantity=position.available_quantity,
                    )
                ],
                orders=[],
                execution_window_start=window_start,
                executions=[
                    BrokerExecutionSnapshot(
                        execution_id="statement-execution",
                        broker_order_id=order.broker_order_id,
                        quantity=Decimal("100"),
                        price=Decimal("10.4000"),
                        commission=commission,
                        tax=Decimal("0"),
                        currency="CNY",
                        traded_at=occurred_at,
                    )
                ],
            )

        failed_run = run_broker_reconciliation(
            db,
            user_id=user.id,
            payload=reconciliation_payload(Decimal("3")),
        )
        fee_issue = next(
            issue
            for issue in failed_run.issues
            if issue.issue_type == "execution_commission_mismatch"
        )
        assert failed_run.status == "failed"
        assert fee_issue.expected["commission"] == "2.0000"
        assert fee_issue.actual["commission"] == "3.0000"

        passed_run = run_broker_reconciliation(
            db,
            user_id=user.id,
            payload=reconciliation_payload(Decimal("2")),
        )
        safety_switch = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.scope_id == portfolio.id,
                BrokerSafetySwitch.switch_code == "reconciliation_block",
            )
        )

        assert passed_run.status == "passed"
        assert safety_switch is not None
        assert safety_switch.is_active is False


def test_paper_cancel_waits_for_broker_event_and_keeps_remaining_reservation() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.schemas.broker import BrokerOrderEventCreate
    from app.services.broker_events import ingest_broker_order_event
    from app.services.orders import cancel_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(
            db,
            quantity=Decimal("100"),
        )
        adapter = PaperBrokerAdapter()
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-cancel-race",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=Settings(broker_live_trading_enabled=True),
        )
        reserved_before_cancel = order.reserved_cash

        cancel_order(
            db,
            order=order,
            reason="价格条件变化，停止追价。",
            adapter=adapter,
        )

        assert order.status == "cancel_pending"
        assert plan.status == "cancel_pending"
        assert order.broker_status == "cancel_pending"
        assert order.cancel_request_reason == "价格条件变化，停止追价。"
        assert order.broker_cancel_request_id
        assert order.reservation_status == "active"
        assert order.reserved_cash == reserved_before_cancel

        ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="cancel-race-fill",
                event_type="partial_fill",
                broker_status="cancel_pending",
                execution_id="cancel-race-execution",
                cumulative_filled_quantity=Decimal("40"),
                last_fill_quantity=Decimal("40"),
                fill_price=Decimal("10.4000"),
                commission=Decimal("1"),
                tax=Decimal("0"),
                currency="CNY",
                occurred_at=now_china(),
            ),
        )

        assert order.status == "cancel_pending"
        assert plan.status == "cancel_pending"
        assert order.filled_quantity == Decimal("40")
        assert order.remaining_quantity == Decimal("60")
        assert order.reservation_status == "active"
        assert order.reserved_cash < reserved_before_cancel

        ingest_broker_order_event(
            db,
            order=order,
            payload=BrokerOrderEventCreate(
                event_id="cancel-confirmed",
                event_type="canceled",
                broker_status="canceled",
                cumulative_filled_quantity=Decimal("40"),
                last_fill_quantity=Decimal("0"),
                currency="CNY",
                occurred_at=now_china(),
            ),
        )

        assert order.status == "canceled"
        assert plan.status == "canceled"
        assert order.reservation_status == "released"
        assert order.reserved_cash == Decimal("0")
        assert account.available_cash == account.cash_balance


def test_broker_reconciliation_blocks_submission_until_snapshot_matches() -> None:
    from app.core.config import Settings
    from app.models import BrokerSafetySwitch
    from app.orders.paper import PaperBrokerAdapter
    from app.schemas.broker import BrokerOrderSnapshot, ReconciliationCreate
    from app.services.broker_safety import check_broker_submit_safety
    from app.services.orders import submit_order_plan
    from app.services.reconciliation import run_broker_reconciliation

    with build_session() as db:
        user, portfolio, account, plan = create_approved_plan(
            db,
            quantity=Decimal("100"),
        )
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-reconciliation",
            broker_type="paper",
            environment="sandbox",
            adapter=PaperBrokerAdapter(),
            settings=Settings(broker_live_trading_enabled=True),
        )
        snapshot = ReconciliationCreate(
            portfolio_id=portfolio.id,
            account_id=account.id,
            broker_type="paper",
            environment="sandbox",
            as_of=now_china(),
            cash_balance=account.cash_balance + Decimal("1"),
            available_cash=account.available_cash,
            currency="CNY",
            positions=[],
            orders=[],
        )

        failed_run = run_broker_reconciliation(
            db,
            user_id=user.id,
            payload=snapshot,
        )

        assert failed_run.status == "failed"
        assert failed_run.summary["blocking_issue_count"] == 2
        switch = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.switch_code == "reconciliation_block"
            )
        )
        assert switch is not None
        assert switch.is_active is True
        decision = check_broker_submit_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            broker_type="paper",
            environment="sandbox",
            market=order.market,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=order.limit_price,
            settings=Settings(broker_live_trading_enabled=True),
        )
        assert decision.status == "BLOCK"
        assert decision.rule_codes == ["portfolio_reconciliation_block"]

        matching_snapshot = ReconciliationCreate(
            portfolio_id=portfolio.id,
            account_id=account.id,
            broker_type="paper",
            environment="sandbox",
            as_of=now_china(),
            cash_balance=account.cash_balance,
            available_cash=account.available_cash,
            currency="CNY",
            positions=[],
            orders=[
                BrokerOrderSnapshot(
                    broker_order_id=order.broker_order_id or "",
                    status=order.status,
                    filled_quantity=order.filled_quantity,
                    remaining_quantity=order.remaining_quantity,
                )
            ],
        )
        passed_run = run_broker_reconciliation(
            db,
            user_id=user.id,
            payload=matching_snapshot,
        )

        assert passed_run.status == "passed"
        assert passed_run.summary["blocking_issue_count"] == 0
        assert switch.is_active is False


def test_latest_instrument_suspension_blocks_order_before_resource_reservation() -> None:
    from app.models import Order
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        checked_at = now_china()
        db.add(
            InstrumentTradingStatus(
                instrument_id=plan.instrument_id,
                provider_code="tushare",
                status="suspended",
                reason="临时停牌。",
                effective_at=checked_at - timedelta(hours=1),
                known_at=checked_at - timedelta(hours=1),
                ingested_at=checked_at - timedelta(minutes=59),
            )
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="市场状态"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="suspended-before-reserve",
            )

        assert plan.status == "approved"
        assert account.available_cash == Decimal("100000.00")
        assert db.scalars(select(Order)).all() == []
        blocked = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "orders.submit_blocked",
                AuditLog.entity_id == plan.id,
            )
        )
        assert blocked is not None
        assert blocked.details["reason"] == "market_state"
        assert blocked.details["rule_codes"] == ["instrument_trading_suspended"]


def test_latest_resume_fact_allows_sandbox_submission_and_freezes_snapshot() -> None:
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        checked_at = now_china()
        db.add_all(
            [
                InstrumentTradingStatus(
                    instrument_id=plan.instrument_id,
                    provider_code="tushare",
                    status="suspended",
                    reason="上午停牌。",
                    effective_at=checked_at - timedelta(hours=2),
                    known_at=checked_at - timedelta(hours=2),
                    ingested_at=checked_at - timedelta(hours=2),
                ),
                InstrumentTradingStatus(
                    instrument_id=plan.instrument_id,
                    provider_code="tushare",
                    status="resumed",
                    reason="下午复牌。",
                    effective_at=checked_at - timedelta(hours=1),
                    known_at=checked_at - timedelta(hours=1),
                    ingested_at=checked_at - timedelta(minutes=59),
                ),
            ]
        )
        db.flush()

        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="resumed-submission",
        )

        assert order.status == "submitted"
        assert order.submission_checked_at is not None
        assert order.submission_market_snapshot["status"] == "PASS"
        assert order.submission_market_snapshot["instrument_trading_status"]["status"] == "resumed"


def test_production_submission_fails_closed_without_current_market_facts() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        with pytest.raises(OrderApprovalError, match="市场状态"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="production-market-fail-closed",
                broker_type="paper",
                environment="production",
                adapter=PaperBrokerAdapter(environment="production"),
                settings=Settings(broker_live_trading_enabled=True),
            )

        check = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "orders.market_state_check",
                AuditLog.entity_id == plan.id,
            )
        )
        assert check is not None
        assert set(check.details["rule_codes"]) == {
            "market_calendar_missing",
            "instrument_trading_status_missing",
        }


def test_production_submission_rejects_previous_trade_date_status_as_stale() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        checked_at = now_china()
        instrument = plan.instrument
        db.add_all(
            [
                MarketCalendar(
                    market_id=instrument.market_id,
                    trade_date=checked_at.date(),
                    is_open=True,
                    note="正常交易日。",
                ),
                InstrumentTradingStatus(
                    instrument_id=instrument.id,
                    provider_code="tushare",
                    status="trading",
                    reason="上一交易日正常交易。",
                    effective_at=checked_at - timedelta(days=1),
                    known_at=checked_at - timedelta(days=1),
                    ingested_at=checked_at - timedelta(days=1),
                ),
            ]
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="市场状态"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="production-stale-market-status",
                broker_type="paper",
                environment="production",
                adapter=PaperBrokerAdapter(environment="production"),
                settings=Settings(broker_live_trading_enabled=True),
            )

        check = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "orders.market_state_check",
                AuditLog.entity_id == plan.id,
            )
        )
        assert check is not None
        assert check.details["rule_codes"] == ["instrument_trading_status_stale"]
        evidence = check.details["evidence"]["instrument_trading_status"]
        assert evidence["freshness_status"] == "stale"
        assert evidence["same_trade_date"] is False


def test_production_submission_requires_live_admission_after_market_facts_pass() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        checked_at = now_china()
        instrument = plan.instrument
        db.add_all(
            [
                MarketCalendar(
                    market_id=instrument.market_id,
                    trade_date=checked_at.date(),
                    is_open=True,
                    note="正常交易日。",
                ),
                InstrumentTradingStatus(
                    instrument_id=instrument.id,
                    provider_code="tushare",
                    status="trading",
                    reason=None,
                    effective_at=checked_at.replace(
                        hour=0,
                        minute=0,
                        second=0,
                        microsecond=0,
                    ),
                    known_at=checked_at.replace(
                        hour=0,
                        minute=0,
                        second=0,
                        microsecond=0,
                    ),
                    ingested_at=checked_at,
                ),
            ]
        )
        db.flush()

        with pytest.raises(OrderApprovalError, match="安全门"):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="production-market-pass",
                broker_type="paper",
                environment="production",
                adapter=PaperBrokerAdapter(environment="production"),
                settings=Settings(broker_live_trading_enabled=True),
            )

        market_audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "orders.market_state_check",
                AuditLog.entity_id == plan.id,
            )
        )
        safety_audit = db.scalar(
            select(AuditLog)
            .where(
                AuditLog.action == "broker.safety_check",
                AuditLog.entity_id == plan.portfolio_id,
            )
            .order_by(AuditLog.created_at.desc())
        )
        assert market_audit is not None
        assert market_audit.details["status"] == "PASS"
        assert safety_audit is not None
        assert safety_audit.details["rule_codes"] == ["unsupported_live_broker"]


def test_production_market_state_snapshot_gate_accepts_frozen_refs_and_rejects_release_roll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import Settings
    from app.services import orders as order_service

    with build_session() as db:
        _user, _portfolio, _account, plan = create_approved_plan(db)
        checked_at = now_china()
        references: dict[str, object] = {}
        for index, product_code in enumerate(
            ("cn_a_trade_calendar", "cn_a_trading_statuses"),
            start=1,
        ):
            snapshot = DatasetSnapshot(
                id=f"market-snapshot-{index}",
                product_code=product_code,
                product_spec_id=f"product-spec-{index}",
                pipeline_run_id=f"pipeline-run-{index}",
                status="ready",
                as_of=checked_at,
                quality_status="passed",
                manifest_object_key=f"market-state/{index}/manifest.json",
                manifest_sha256=str(index) * 64,
                schema_hash=str(index) * 64,
                row_count=1,
                effective_start=checked_at.date(),
                effective_end=checked_at.date(),
                findings=[],
                created_by_user_id=plan.user_id,
            )
            release = DatasetRelease(
                id=f"market-release-{index}",
                product_code=product_code,
                alias="production",
                generation=1,
                snapshot_id=snapshot.id,
                released_by_user_id=plan.user_id,
                reason="生产市场状态门禁测试。",
            )
            db.add_all([snapshot, release])
            references[product_code] = {
                "snapshot_id": snapshot.id,
                "release_id": release.id,
                "read_mode": "dataset_snapshot",
                "query_summary": {
                    "trade_date": checked_at.date().isoformat(),
                },
            }
        db.flush()
        plan.market_state_dataset_refs = references

        monkeypatch.setattr(
            order_service,
            "freeze_market_state_dataset_evidence",
            lambda *args, **kwargs: (references, {}),
        )
        order_service._validate_order_plan_production_market_state(
            db,
            order_plan=plan,
            strict_execution=True,
            checked_at=checked_at,
            settings=Settings(),
        )

        moved_references = {
            **references,
            "cn_a_trade_calendar": {
                **dict(references["cn_a_trade_calendar"]),
                "snapshot_id": "new-calendar-snapshot",
                "release_id": "new-calendar-release",
            },
        }
        monkeypatch.setattr(
            order_service,
            "freeze_market_state_dataset_evidence",
            lambda *args, **kwargs: (moved_references, {}),
        )
        with pytest.raises(order_service.OrderApprovalError, match="Release 已更新"):
            order_service._validate_order_plan_production_market_state(
                db,
                order_plan=plan,
                strict_execution=True,
                checked_at=checked_at,
                settings=Settings(),
            )


def test_paper_order_cannot_be_simulated_filled() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import simulate_fill_order, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-no-simulate-fill",
            broker_type="paper",
            environment="sandbox",
            adapter=PaperBrokerAdapter(),
            settings=Settings(broker_live_trading_enabled=True),
        )

        with pytest.raises(ValueError, match="模拟券商订单"):
            simulate_fill_order(db, order=order)

        assert order.status == "submitted"
        assert plan.status == "submitted"
        assert db.scalars(select(Trade)).all() == []


def test_blocked_paper_order_submit_does_not_create_order() -> None:
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import OrderApprovalError, submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)

        with pytest.raises(OrderApprovalError):
            submit_order_plan(
                db,
                order_plan=plan,
                account_id=account.id,
                idempotency_key="paper-blocked",
                broker_type="paper",
                environment="sandbox",
                adapter=PaperBrokerAdapter(),
            )

        assert db.scalars(select(AuditLog).where(AuditLog.action == "orders.submit_blocked")).all()
        from app.models import Order

        assert db.scalars(select(Order)).all() == []


def test_paper_order_submit_reuses_existing_order_without_resubmitting_adapter() -> None:
    from app.core.config import Settings
    from app.orders.paper import PaperBrokerAdapter
    from app.services.orders import submit_order_plan

    with build_session() as db:
        _user, _portfolio, account, plan = create_approved_plan(db)
        adapter = PaperBrokerAdapter()
        settings = Settings(broker_live_trading_enabled=True)

        first_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-reused",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=settings,
        )
        second_order = submit_order_plan(
            db,
            order_plan=plan,
            account_id=account.id,
            idempotency_key="paper-reused",
            broker_type="paper",
            environment="sandbox",
            adapter=adapter,
            settings=settings,
        )

        assert second_order.id == first_order.id
        assert adapter.submitted_count == 1
