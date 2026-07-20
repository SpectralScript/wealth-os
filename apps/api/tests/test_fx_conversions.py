from collections.abc import Generator
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    Account,
    CashMovement,
    DataProviderRecord,
    DataSourceSelection,
    FxConversionExecution,
    FxConversionPlan,
    FxRateRecord,
    Portfolio,
    User,
)
from app.services.fx_conversions import (
    FxConversionConflictError,
    FxConversionError,
    approve_fx_conversion_plan,
    create_fx_conversion_plan,
    execute_fx_conversion_plan,
)


@contextmanager
def build_session() -> Generator[Session, None, None]:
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
    with session_local() as db:
        yield db
    Base.metadata.drop_all(engine)


@contextmanager
def build_api_client() -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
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

    def override_get_db() -> Generator[Session, None, None]:
        with session_local() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def seed_fixture(
    db: Session,
    *,
    email: str = "fx-owner@example.com",
    source_account_type: str = "simulated",
) -> tuple[User, Portfolio, Account, Account]:
    current_time = now_china()
    user = User(
        email=email,
        display_name="多币种投资者",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="全球配置组合",
        base_currency="CNY",
        status="active",
    )
    cny_account = Account(
        portfolio=portfolio,
        name="人民币账户",
        account_type=source_account_type,
        currency="CNY",
        cash_balance=Decimal("100000"),
        available_cash=Decimal("100000"),
    )
    usd_account = Account(
        portfolio=portfolio,
        name="美元账户",
        account_type="simulated",
        currency="USD",
        cash_balance=Decimal("0"),
        available_cash=Decimal("0"),
    )
    provider = DataProviderRecord(
        code="official-fx-fixture",
        name="正式汇率测试源",
        provider_type="official_api",
        config={},
        is_active=True,
    )
    db.add_all([user, portfolio, cny_account, usd_account, provider])
    db.flush()
    db.add_all(
        [
            DataSourceSelection(
                dataset="global_fx_rates",
                market=None,
                provider_code=provider.code,
                priority=10,
                is_enabled=True,
                purpose="primary",
                config={"max_age_days": 7},
            ),
            FxRateRecord(
                provider=provider,
                base_currency="CNY",
                quote_currency="USD",
                rate_date=current_time.date() - timedelta(days=1),
                rate=Decimal("0.1380000000"),
                source_reference="前一日正式值",
                source_hash="a" * 64,
                known_at=current_time - timedelta(days=1),
                ingested_at=current_time - timedelta(days=1),
                created_at=current_time - timedelta(days=1),
            ),
            FxRateRecord(
                provider=provider,
                base_currency="CNY",
                quote_currency="USD",
                rate_date=current_time.date(),
                rate=Decimal("0.1400000000"),
                source_reference="当日正式值",
                source_hash="b" * 64,
                known_at=current_time - timedelta(minutes=1),
                ingested_at=current_time - timedelta(minutes=1),
                created_at=current_time - timedelta(minutes=1),
            ),
        ]
    )
    db.flush()
    return user, portfolio, cny_account, usd_account


def create_plan(
    db: Session,
    *,
    user: User,
    portfolio: Portfolio,
    source: Account,
    destination: Account,
    idempotency_key: str = "fx-plan-20260719-001",
) -> FxConversionPlan:
    return create_fx_conversion_plan(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        source_account_id=source.id,
        destination_account_id=destination.id,
        sell_amount=Decimal("10000"),
        pricing_date=now_china().date(),
        reason="为美股目标仓位准备美元现金。",
        idempotency_key=idempotency_key,
    ).plan


def test_fx_conversion_executes_atomic_bilateral_cash_settlement() -> None:
    with build_session() as db:
        user, portfolio, source, destination = seed_fixture(db)
        plan = create_plan(
            db,
            user=user,
            portfolio=portfolio,
            source=source,
            destination=destination,
        )

        assert plan.reference_rate == Decimal("0.1400000000")
        assert plan.estimated_execution_rate == Decimal("0.1397900000")
        assert plan.fee_amount == Decimal("5.0000")
        assert plan.estimated_source_debit == Decimal("10005.0000")
        assert plan.estimated_destination_credit == Decimal("1397.9000")

        approve_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=1,
            approval_reason="已核对资金用途和保守成本估算。",
        )
        execution = execute_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=2,
            idempotency_key="fx-execution-20260719-001",
        )

        assert execution.source_debit == Decimal("10005.0000")
        assert execution.destination_credit == Decimal("1397.9000")
        assert source.cash_balance == Decimal("89995.0000")
        assert source.available_cash == Decimal("89995.0000")
        assert destination.cash_balance == Decimal("1397.9000")
        assert destination.available_cash == Decimal("1397.9000")
        assert plan.status == "executed"
        assert plan.review_version == 3
        movements = list(
            db.scalars(
                select(CashMovement)
                .where(CashMovement.reference_id == execution.id)
                .order_by(CashMovement.movement_type)
            )
        )
        assert [movement.movement_type for movement in movements] == [
            "fx_credit",
            "fx_debit",
        ]
        assert {movement.amount for movement in movements} == {
            Decimal("-10005.0000"),
            Decimal("1397.9000"),
        }


def test_fx_conversion_execution_is_idempotent_without_duplicate_movements() -> None:
    with build_session() as db:
        user, portfolio, source, destination = seed_fixture(db)
        plan = create_plan(
            db,
            user=user,
            portfolio=portfolio,
            source=source,
            destination=destination,
        )
        approve_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=1,
            approval_reason="已核对资金用途和保守成本估算。",
        )
        first = execute_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=2,
            idempotency_key="fx-execution-idempotent-001",
        )
        replay = execute_fx_conversion_plan(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            plan_id=plan.id,
            expected_version=2,
            idempotency_key="fx-execution-idempotent-001",
        )

        assert replay.id == first.id
        assert (
            db.scalar(
                select(func.count())
                .select_from(FxConversionExecution)
                .where(FxConversionExecution.plan_id == plan.id)
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(CashMovement)
                .where(CashMovement.reference_id == first.id)
            )
            == 2
        )
        assert source.cash_balance == Decimal("89995.0000")
        assert destination.cash_balance == Decimal("1397.9000")


def test_fx_conversion_rejects_idempotency_payload_collision() -> None:
    with build_session() as db:
        user, portfolio, source, destination = seed_fixture(db)
        create_plan(
            db,
            user=user,
            portfolio=portfolio,
            source=source,
            destination=destination,
        )

        with pytest.raises(FxConversionConflictError, match="相同幂等键"):
            create_fx_conversion_plan(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                source_account_id=source.id,
                destination_account_id=destination.id,
                sell_amount=Decimal("12000"),
                pricing_date=now_china().date(),
                reason="改为准备更多美元现金。",
                idempotency_key="fx-plan-20260719-001",
            )


def test_fx_conversion_rejects_mixed_simulated_and_broker_accounts() -> None:
    with build_session() as db:
        user, portfolio, source, destination = seed_fixture(
            db,
            source_account_type="brokerage",
        )

        with pytest.raises(FxConversionError, match="同时为模拟账户或同时为券商"):
            create_plan(
                db,
                user=user,
                portfolio=portfolio,
                source=source,
                destination=destination,
            )


def test_fx_conversion_api_completes_review_and_settlement_workflow() -> None:
    with build_api_client() as (client, session_local):
        register = client.post(
            "/api/v1/auth/register",
            json={
                "email": "fx-api-owner@example.com",
                "password": "SecurePass123!",
                "display_name": "换汇管理员",
            },
        )
        assert register.status_code == 201
        token = register.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        with session_local() as db:
            user = db.scalar(
                select(User).where(User.email == "fx-api-owner@example.com")
            )
            assert user is not None
            _, portfolio, source, destination = seed_fixture(
                db,
                email="fx-api-fixture@example.com",
            )
            portfolio.user = user
            db.commit()
            portfolio_id = portfolio.id
            source_id = source.id
            destination_id = destination.id

        create_response = client.post(
            f"/api/v1/portfolios/{portfolio_id}/fx-conversions",
            headers=headers,
            json={
                "source_account_id": source_id,
                "destination_account_id": destination_id,
                "sell_amount": "10000",
                "pricing_date": now_china().date().isoformat(),
                "reason": "为美股目标仓位准备美元现金。",
                "idempotency_key": "fx-api-plan-20260719-001",
            },
        )
        assert create_response.status_code == 201
        plan = create_response.json()
        assert plan["status"] == "draft"
        assert plan["estimated_destination_credit"] == "1397.9000"

        approve_response = client.post(
            (
                f"/api/v1/portfolios/{portfolio_id}/fx-conversions/"
                f"{plan['id']}/approve"
            ),
            headers=headers,
            json={
                "expected_version": 1,
                "reason": "已核对账户余额和换汇成本估算。",
            },
        )
        assert approve_response.status_code == 200
        assert approve_response.json()["status"] == "approved"

        execute_response = client.post(
            (
                f"/api/v1/portfolios/{portfolio_id}/fx-conversions/"
                f"{plan['id']}/execute"
            ),
            headers=headers,
            json={
                "expected_version": 2,
                "idempotency_key": "fx-api-execution-20260719-001",
            },
        )
        assert execute_response.status_code == 200
        result = execute_response.json()
        assert result["plan"]["status"] == "executed"
        assert result["execution"]["destination_credit"] == "1397.9000"

        list_response = client.get(
            f"/api/v1/portfolios/{portfolio_id}/fx-conversions",
            headers=headers,
        )
        assert list_response.status_code == 200
        assert len(list_response.json()) == 1
        assert list_response.json()[0]["execution"]["id"] == result["execution"]["id"]
