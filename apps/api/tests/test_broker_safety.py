from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.models import AuditLog, User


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


def create_portfolio_fixture(db: Session):
    from app.models import Account, Portfolio

    user = User(
        email="broker-safety@example.com",
        display_name="安全门用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="小资金安全门组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="模拟现金账户",
        account_type="simulated",
        currency="CNY",
        cash_balance=Decimal("100000.00"),
        available_cash=Decimal("100000.00"),
    )
    db.add_all([user, portfolio, account])
    db.flush()
    return user, portfolio


def live_settings() -> Settings:
    return Settings(broker_live_trading_enabled=True)


def check_safety(db: Session, *, user_id: str, portfolio_id: str, **overrides):
    from app.services.broker_safety import check_broker_submit_safety

    params = {
        "user_id": user_id,
        "portfolio_id": portfolio_id,
        "broker_type": "paper",
        "environment": "sandbox",
        "market": "CN",
        "symbol": "600000.SS",
        "side": "buy",
        "quantity": Decimal("1000"),
        "price": Decimal("10.5000"),
        "settings": live_settings(),
    }
    params.update(overrides)
    return check_broker_submit_safety(db, **params)


def test_live_broker_submit_is_blocked_when_live_trading_is_disabled() -> None:
    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        decision = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            broker_type="live",
            environment="production",
            settings=Settings(broker_live_trading_enabled=False),
        )

        assert decision.status == "BLOCK"
        assert decision.rule_codes == [
            "unsupported_live_broker",
            "live_trading_disabled",
        ]


def test_production_live_broker_allowlist_rejects_legacy_provider() -> None:
    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        legacy = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            broker_type="ibkr",
            environment="production",
        )
        qmt = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            broker_type="qmt",
            environment="production",
        )

        assert legacy.rule_codes == ["unsupported_live_broker"]
        assert qmt.status == "PASS"


def test_global_emergency_stop_blocks_all_broker_submit() -> None:
    from app.models import BrokerSafetySwitch

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        db.add(
            BrokerSafetySwitch(
                scope_type="global",
                switch_code="emergency_stop",
                is_active=True,
                reason="全局紧急停止。",
            )
        )
        db.flush()

        decision = check_safety(db, user_id=user.id, portfolio_id=portfolio.id)

        assert decision.status == "BLOCK"
        assert decision.rule_codes == ["global_emergency_stop"]
        assert decision.evidence["scope_type"] == "global"


def test_portfolio_emergency_stop_only_blocks_matching_portfolio() -> None:
    from app.models import BrokerSafetySwitch, Portfolio

    with build_session() as db:
        user, blocked_portfolio = create_portfolio_fixture(db)
        allowed_portfolio = Portfolio(
            user=user,
            name="未停止组合",
            base_currency="CNY",
            status="active",
        )
        db.add(allowed_portfolio)
        db.flush()
        db.add(
            BrokerSafetySwitch(
                portfolio=blocked_portfolio,
                scope_type="portfolio",
                scope_id=blocked_portfolio.id,
                switch_code="emergency_stop",
                is_active=True,
                reason="组合紧急停止。",
            )
        )
        db.flush()

        blocked = check_safety(db, user_id=user.id, portfolio_id=blocked_portfolio.id)
        allowed = check_safety(db, user_id=user.id, portfolio_id=allowed_portfolio.id)

        assert blocked.status == "BLOCK"
        assert blocked.rule_codes == ["portfolio_emergency_stop"]
        assert allowed.status == "PASS"


def test_adapter_emergency_stop_only_blocks_matching_adapter() -> None:
    from app.models import BrokerSafetySwitch

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        db.add(
            BrokerSafetySwitch(
                scope_type="adapter",
                scope_id="paper:sandbox",
                broker_type="paper",
                environment="sandbox",
                switch_code="emergency_stop",
                is_active=True,
                reason="Paper sandbox 停止。",
            )
        )
        db.flush()

        blocked = check_safety(db, user_id=user.id, portfolio_id=portfolio.id)
        allowed = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            broker_type="paper",
            environment="staging",
        )

        assert blocked.status == "BLOCK"
        assert blocked.rule_codes == ["adapter_emergency_stop"]
        assert allowed.status == "PASS"


def test_broker_event_block_stops_matching_portfolio_submit() -> None:
    from app.models import BrokerSafetySwitch

    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)
        db.add(
            BrokerSafetySwitch(
                portfolio_id=portfolio.id,
                scope_type="portfolio",
                scope_id=portfolio.id,
                broker_type="paper",
                environment="sandbox",
                switch_code="broker_event_block",
                is_active=True,
                reason="券商终态回报冲突。",
            )
        )
        db.flush()

        decision = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
        )

        assert decision.status == "BLOCK"
        assert decision.rule_codes == ["portfolio_broker_event_block"]


def test_order_amount_over_limit_is_blocked() -> None:
    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        decision = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            max_order_amount=Decimal("10000.00"),
        )

        assert decision.status == "BLOCK"
        assert decision.rule_codes == ["max_order_amount"]
        assert decision.evidence["order_amount"] == "10500.0000"


def test_symbol_outside_allowlist_is_blocked() -> None:
    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        decision = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            allowed_symbols=["000001.SZ"],
        )

        assert decision.status == "BLOCK"
        assert decision.rule_codes == ["symbol_allowlist"]
        assert decision.evidence["symbol"] == "600000.SS"


def test_safety_check_writes_audit_log_with_order_context() -> None:
    with build_session() as db:
        user, portfolio = create_portfolio_fixture(db)

        decision = check_safety(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            allowed_symbols=["000001.SZ"],
        )
        db.commit()

        audit = db.scalar(select(AuditLog).where(AuditLog.action == "broker.safety_check"))
        assert audit is not None
        assert audit.user_id == user.id
        assert audit.entity_type == "broker_safety"
        assert audit.details["status"] == decision.status
        assert audit.details["rule_codes"] == ["symbol_allowlist"]
        assert audit.details["portfolio_id"] == portfolio.id
        assert audit.details["symbol"] == "600000.SS"
