from collections.abc import Generator
from contextlib import contextmanager
from datetime import time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    BrokerAccountBinding,
    BrokerConnection,
    BrokerLiveAdmission,
    BrokerSafetySwitch,
    CashMovement,
    DataProviderRecord,
    DataSourceSelection,
    FxConversionExecution,
    FxRateRecord,
    Portfolio,
    User,
)
from app.schemas.broker import BrokerAccountBindingCreate
from app.schemas.broker_fx import (
    BrokerFxConfirmationCreate,
    BrokerFxConversionCreate,
    BrokerFxExecutionRead,
    BrokerFxLedgerEntry,
    BrokerFxStatusRead,
    BrokerFxSubmissionRead,
)
from app.services.broker_accounts import upsert_broker_account_binding
from app.services.broker_fx_conversions import (
    create_broker_fx_submission,
    process_broker_fx_submission,
    request_broker_fx_confirmation,
)
from app.services.fx_conversions import (
    approve_fx_conversion_plan,
    create_fx_conversion_plan,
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


def seed_broker_fx_fixture(
    db: Session,
    *,
    environment: str = "paper",
) -> tuple[User, Portfolio, Account, Account, BrokerConnection]:
    current_time = now_china()
    user = User(
        email="broker-fx@example.com",
        display_name="真实换汇用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="IBKR 多币种组合",
        base_currency="CNY",
        status="active",
    )
    source = Account(
        portfolio=portfolio,
        name="IBKR 人民币子账户",
        account_type="brokerage",
        currency="CNY",
        cash_balance=Decimal("100000"),
        available_cash=Decimal("100000"),
    )
    destination = Account(
        portfolio=portfolio,
        name="IBKR 美元子账户",
        account_type="brokerage",
        currency="USD",
        cash_balance=Decimal("0"),
        available_cash=Decimal("0"),
    )
    connection = BrokerConnection(
        user=user,
        broker_type="ibkr",
        environment=environment,
        display_name="IBKR Paper",
        status="connected",
        capabilities={
            "account_snapshot": True,
            "account_snapshot_pull": True,
            "fx_conversion": True,
            "multi_currency_ledger": True,
        },
    )
    provider = DataProviderRecord(
        code="broker-fx-rate",
        name="正式 FX 测试源",
        provider_type="official_api",
        config={},
        is_active=True,
    )
    db.add_all([user, portfolio, source, destination, connection, provider])
    db.flush()
    for account in (source, destination):
        upsert_broker_account_binding(
            db,
            user_id=user.id,
            payload=BrokerAccountBindingCreate(
                connection_id=connection.id,
                portfolio_id=portfolio.id,
                account_id=account.id,
                external_account_id="DU1234567",
                reconciliation_interval_minutes=60,
                snapshot_max_age_minutes=60,
            ),
        )
    db.add(
        DataSourceSelection(
            dataset="global_fx_rates",
            market=None,
            provider_code=provider.code,
            priority=10,
            is_enabled=True,
            purpose="primary",
            config={"max_age_days": 7},
        )
    )
    for offset, rate, suffix in (
        (1, "0.1380000000", "a"),
        (0, "0.1400000000", "b"),
    ):
        db.add(
            FxRateRecord(
                provider=provider,
                base_currency="CNY",
                quote_currency="USD",
                rate_date=current_time.date() - timedelta(days=offset),
                rate=Decimal(rate),
                source_reference="正式汇率测试",
                source_hash=suffix * 64,
                known_at=current_time - timedelta(days=offset, minutes=1),
                ingested_at=current_time - timedelta(days=offset, minutes=1),
                created_at=current_time - timedelta(days=offset, minutes=1),
            )
        )
    db.flush()
    return user, portfolio, source, destination, connection


def create_approved_plan(
    db: Session,
    *,
    user: User,
    portfolio: Portfolio,
    source: Account,
    destination: Account,
):
    plan = create_fx_conversion_plan(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        source_account_id=source.id,
        destination_account_id=destination.id,
        sell_amount=Decimal("10000"),
        pricing_date=now_china().date(),
        reason="为美股目标仓位准备美元现金。",
        idempotency_key="broker-fx-plan-001",
    ).plan
    assert plan.execution_mode == "broker"
    return approve_fx_conversion_plan(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        plan_id=plan.id,
        expected_version=1,
        approval_reason="已核对 IBKR 账户、金额与市场换汇风险。",
    )


def ledger(
    source: str,
    destination: str,
) -> dict[str, BrokerFxLedgerEntry]:
    timestamp = now_china()
    return {
        "CNY": BrokerFxLedgerEntry(
            settled_cash=Decimal(source),
            cash_balance=Decimal(source),
            currency="CNY",
            timestamp=timestamp,
        ),
        "USD": BrokerFxLedgerEntry(
            settled_cash=Decimal(destination),
            cash_balance=Decimal(destination),
            currency="USD",
            timestamp=timestamp,
        ),
    }


class FilledFxAdapter:
    def submit(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConversionCreate,
    ) -> BrokerFxSubmissionRead:
        assert payload.expected_source_settled_cash == Decimal("100000")
        assert payload.expected_destination_settled_cash == Decimal("0")
        return BrokerFxSubmissionRead(
            status="accepted",
            broker_order_id="IBKR-FX-001",
            broker_status="Submitted",
            ledger=ledger("100000", "0"),
            raw_response={"order_id": "IBKR-FX-001"},
            occurred_at=now_china(),
        )

    def confirm(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConfirmationCreate,
    ) -> BrokerFxSubmissionRead:
        raise AssertionError("无警告订单不应调用 confirm")

    def status(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        client_order_id: str,
        broker_order_id: str,
        source_currency: str,
        destination_currency: str,
    ) -> BrokerFxStatusRead:
        return BrokerFxStatusRead(
            status="filled",
            broker_order_id="IBKR-FX-001",
            broker_status="Filled",
            ledger=ledger("89995", "1400"),
            executions=[
                BrokerFxExecutionRead(
                    execution_id="IBKR-EXEC-001",
                    side="BUY",
                    quantity=Decimal("1400"),
                    price=Decimal("7.1428571429"),
                    commission=Decimal("5"),
                    traded_at=now_china(),
                )
            ],
            raw_response={"execution_count": 1},
            occurred_at=now_china(),
        )


class WarningFxAdapter(FilledFxAdapter):
    def submit(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConversionCreate,
    ) -> BrokerFxSubmissionRead:
        return BrokerFxSubmissionRead(
            status="confirmation_required",
            confirmation_id="reply-001",
            confirmation_message="订单低于 IdealPro 最小规模。",
            ledger=ledger("100000", "0"),
            raw_response={"id": "reply-001"},
            occurred_at=now_china(),
        )

    def confirm(
        self,
        *,
        connection_id: str,
        external_account_id: str,
        payload: BrokerFxConfirmationCreate,
    ) -> BrokerFxSubmissionRead:
        assert payload.confirmation_id == "reply-001"
        return BrokerFxSubmissionRead(
            status="accepted",
            broker_order_id="IBKR-FX-001",
            broker_status="Submitted",
            ledger=ledger("100000", "0"),
            raw_response={"order_id": "IBKR-FX-001"},
            occurred_at=now_china(),
        )


class MismatchedFxAdapter(FilledFxAdapter):
    def status(self, **kwargs: object) -> BrokerFxStatusRead:
        result = super().status(**kwargs)  # type: ignore[arg-type]
        return result.model_copy(update={"ledger": ledger("89800", "1400")})


def create_submission_fixture(
    db: Session,
):
    user, portfolio, source, destination, _connection = seed_broker_fx_fixture(db)
    plan = create_approved_plan(
        db,
        user=user,
        portfolio=portfolio,
        source=source,
        destination=destination,
    )
    submission = create_broker_fx_submission(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        plan_id=plan.id,
        expected_version=2,
        idempotency_key="broker-fx-submit-001",
        settings=Settings(broker_live_trading_enabled=True),
    )
    return user, portfolio, source, destination, plan, submission


def test_broker_fx_submission_settles_only_after_trade_and_dual_ledger_match() -> None:
    with build_session() as db:
        user, _portfolio, source, destination, plan, submission = (
            create_submission_fixture(db)
        )
        assert source.available_cash == Decimal("89995")
        assert submission.status == "pending_submission"

        submitted = process_broker_fx_submission(
            db,
            submission_id=submission.id,
            adapter=FilledFxAdapter(),
        )
        assert submitted.status == "submitted"
        assert source.cash_balance == Decimal("100000")

        settled = process_broker_fx_submission(
            db,
            submission_id=submission.id,
            adapter=FilledFxAdapter(),
        )
        assert settled.status == "settled"
        assert settled.reservation_status == "released"
        assert plan.status == "executed"
        assert source.cash_balance == Decimal("89995")
        assert source.available_cash == Decimal("89995")
        assert destination.cash_balance == Decimal("1400")
        execution = db.scalar(
            select(FxConversionExecution).where(
                FxConversionExecution.plan_id == plan.id
            )
        )
        assert execution is not None
        assert execution.execution_mode == "broker"
        assert execution.source_debit == Decimal("10005")
        assert execution.destination_credit == Decimal("1400")
        assert execution.fee_amount == Decimal("5")
        assert execution.settlement_evidence["execution_ids"] == ["IBKR-EXEC-001"]
        assert (
            db.scalar(
                select(func.count())
                .select_from(CashMovement)
                .where(CashMovement.reference_id == execution.id)
            )
            == 2
        )
        assert {event.event_type for event in settled.events} >= {
            "submitted",
            "broker_status",
            "settled",
        }
        assert settled.user_id == user.id


def test_broker_fx_warning_requires_explicit_current_reply_confirmation() -> None:
    with build_session() as db:
        user, portfolio, _source, _destination, plan, submission = (
            create_submission_fixture(db)
        )
        warned = process_broker_fx_submission(
            db,
            submission_id=submission.id,
            adapter=WarningFxAdapter(),
        )
        assert warned.status == "confirmation_required"
        assert warned.confirmation_id == "reply-001"
        assert plan.status == "confirmation_required"

        requested = request_broker_fx_confirmation(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            submission_id=submission.id,
            expected_version=plan.review_version,
            confirmation_id="reply-001",
        )
        assert requested.status == "confirmation_pending"
        confirmed = process_broker_fx_submission(
            db,
            submission_id=submission.id,
            adapter=WarningFxAdapter(),
        )
        assert confirmed.status == "submitted"
        assert confirmed.confirmed_at is not None


def test_broker_fx_mismatch_blocks_without_mutating_cash_ledger() -> None:
    with build_session() as db:
        _user, portfolio, source, destination, plan, submission = (
            create_submission_fixture(db)
        )
        process_broker_fx_submission(
            db,
            submission_id=submission.id,
            adapter=MismatchedFxAdapter(),
        )
        blocked = process_broker_fx_submission(
            db,
            submission_id=submission.id,
            adapter=MismatchedFxAdapter(),
        )
        assert blocked.status == "reconciliation_required"
        assert blocked.reservation_status == "active"
        assert plan.status == "reconciliation_required"
        assert source.cash_balance == Decimal("100000")
        assert source.available_cash == Decimal("89995")
        assert destination.cash_balance == Decimal("0")
        assert (
            db.scalar(
                select(func.count()).select_from(FxConversionExecution)
            )
            == 0
        )
        safety_switch = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.scope_id == portfolio.id,
                BrokerSafetySwitch.switch_code == "reconciliation_block",
            )
        )
        assert safety_switch is not None
        assert safety_switch.is_active is True


def test_production_broker_fx_enforces_source_admission_notional_limit() -> None:
    with build_session() as db:
        user, portfolio, source, destination, _connection = seed_broker_fx_fixture(
            db,
            environment="production",
        )
        plan = create_approved_plan(
            db,
            user=user,
            portfolio=portfolio,
            source=source,
            destination=destination,
        )
        bindings = list(
            db.scalars(
                select(BrokerAccountBinding).where(
                    BrokerAccountBinding.portfolio_id == portfolio.id
                )
            )
        )
        current_time = now_china()
        for binding in bindings:
            db.add(
                BrokerLiveAdmission(
                    user_id=user.id,
                    portfolio_id=portfolio.id,
                    account_id=binding.account_id,
                    binding_id=binding.id,
                    version=1,
                    status="active",
                    automation_level="L2",
                    market="FX",
                    allowed_symbols=[],
                    allowed_strategy_version_ids=[],
                    max_order_notional=(
                        Decimal("5000")
                        if binding.account_id == source.id
                        else Decimal("100000")
                    ),
                    max_daily_notional=Decimal("200000"),
                    window_timezone="Asia/Shanghai",
                    window_start=time(0, 0),
                    window_end=time(23, 59, 59),
                    requires_manual_confirmation=True,
                    minimum_shadow_days=20,
                    shadow_days_at_approval=20,
                    approval_reason="允许在受控金额和时段内演练 production 换汇。",
                    approved_by_user_id=user.id,
                    approved_at=current_time,
                    expires_at=current_time + timedelta(days=1),
                )
            )
        db.flush()

        with pytest.raises(ValueError, match="超过单笔准入上限"):
            create_broker_fx_submission(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                plan_id=plan.id,
                expected_version=plan.review_version,
                idempotency_key="production-broker-fx-001",
                settings=Settings(broker_live_trading_enabled=True),
            )
