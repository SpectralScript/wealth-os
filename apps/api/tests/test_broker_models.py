from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import User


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


def create_user(db: Session, email: str = "broker-owner@example.com") -> User:
    user = User(
        email=email,
        display_name="券商连接用户",
        password_hash="hashed-password",
    )
    db.add(user)
    db.flush()
    return user


def create_portfolio_fixture(db: Session):
    from app.models import Account, Portfolio

    user = create_user(db)
    portfolio = Portfolio(
        user=user,
        name="小资金实盘准备组合",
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
    db.add_all([portfolio, account])
    db.flush()
    return user, portfolio


def test_broker_connection_is_unique_by_user_type_and_environment() -> None:
    from app.models import BrokerConnection

    with build_session() as db:
        user = create_user(db)
        db.add(
            BrokerConnection(
                user=user,
                broker_type="paper",
                environment="sandbox",
                display_name="Paper Sandbox",
                status="connected",
                capabilities={"submit_order": True},
            )
        )
        db.commit()

        db.add(
            BrokerConnection(
                user=user,
                broker_type="paper",
                environment="sandbox",
                display_name="Duplicate Paper Sandbox",
                status="connected",
                capabilities={"submit_order": True},
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_broker_credentials_are_unique_per_connection_and_masked() -> None:
    from app.models import BrokerConnection, BrokerCredential

    with build_session() as db:
        user = create_user(db)
        connection = BrokerConnection(
            user=user,
            broker_type="paper",
            environment="sandbox",
            display_name="Paper Sandbox",
            status="connected",
            capabilities={"submit_order": True},
        )
        db.add(connection)
        db.flush()
        db.add(
            BrokerCredential(
                connection=connection,
                key_name="api_key",
                encrypted_secret_ref="vault://paper/api-key",
                secret_hint="sk...abcd",
                status="active",
            )
        )
        db.commit()

        db.add(
            BrokerCredential(
                connection=connection,
                key_name="api_key",
                encrypted_secret_ref="vault://paper/duplicate",
                secret_hint="sk...efgh",
                status="active",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()

        db.rollback()
        credential = db.scalar(
            select(BrokerCredential).where(BrokerCredential.key_name == "api_key")
        )
        assert credential is not None
        assert credential.encrypted_secret_ref == "vault://paper/api-key"
        assert credential.secret_hint == "sk...abcd"
        assert "secret" not in credential.secret_hint.lower()


def test_broker_safety_switch_defaults_to_disabled_by_scope() -> None:
    from app.models import BrokerSafetySwitch

    with build_session() as db:
        _user, portfolio = create_portfolio_fixture(db)
        switches = [
            BrokerSafetySwitch(
                scope_type="global",
                switch_code="emergency_stop",
                reason="全局默认关闭。",
            ),
            BrokerSafetySwitch(
                portfolio=portfolio,
                scope_type="portfolio",
                scope_id=portfolio.id,
                switch_code="emergency_stop",
                reason="组合默认关闭。",
            ),
            BrokerSafetySwitch(
                scope_type="adapter",
                scope_id="paper:sandbox",
                broker_type="paper",
                environment="sandbox",
                switch_code="emergency_stop",
                reason="adapter 默认关闭。",
            ),
        ]
        db.add_all(switches)
        db.commit()

        stored = list(
            db.scalars(select(BrokerSafetySwitch).order_by(BrokerSafetySwitch.scope_type))
        )
        assert {switch.scope_type for switch in stored} == {"adapter", "global", "portfolio"}
        assert all(switch.is_active is False for switch in stored)


def test_portfolio_delete_cascades_to_portfolio_safety_switch() -> None:
    from app.models import BrokerSafetySwitch

    with build_session() as db:
        _user, portfolio = create_portfolio_fixture(db)
        db.add(
            BrokerSafetySwitch(
                portfolio=portfolio,
                scope_type="portfolio",
                scope_id=portfolio.id,
                switch_code="emergency_stop",
                reason="组合紧急停止。",
                is_active=True,
            )
        )
        db.commit()

        db.delete(portfolio)
        db.commit()

        assert db.scalars(select(BrokerSafetySwitch)).all() == []
