from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    BrokerConnection,
    BrokerSafetySwitch,
    Portfolio,
    User,
)
from app.orders.connector import BrokerConnectorError
from app.schemas.broker import (
    BrokerAccountBindingCreate,
    BrokerAccountSnapshotCreate,
    BrokerSnapshotCoverage,
)
from app.services.broker_accounts import (
    BrokerAccountBindingError,
    ingest_broker_account_snapshot,
    reconcile_due_broker_accounts,
    upsert_broker_account_binding,
)


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )()


def seed_binding_fixture(db: Session):
    user = User(
        email="broker-account@example.com",
        display_name="券商账户用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name="券商自动对账组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="Paper 现金账户",
        account_type="paper",
        currency="CNY",
        cash_balance=Decimal("100000"),
        available_cash=Decimal("88000"),
    )
    connection = BrokerConnection(
        user=user,
        broker_type="paper",
        environment="sandbox",
        display_name="Paper Sandbox",
        status="connected",
        capabilities={"submit_order": True, "account_snapshot": True},
    )
    db.add_all([user, portfolio, account, connection])
    db.flush()
    binding = upsert_broker_account_binding(
        db,
        user_id=user.id,
        payload=BrokerAccountBindingCreate(
            connection_id=connection.id,
            portfolio_id=portfolio.id,
            account_id=account.id,
            external_account_id="PAPER-ACCOUNT-001",
            reconciliation_interval_minutes=60,
            snapshot_max_age_minutes=60,
        ),
    )
    return user, portfolio, account, connection, binding


def matching_snapshot(*, as_of=None) -> BrokerAccountSnapshotCreate:
    return BrokerAccountSnapshotCreate(
        as_of=as_of or now_china(),
        cash_balance=Decimal("100000"),
        available_cash=Decimal("88000"),
        currency="CNY",
        positions=[],
        orders=[],
        raw_payload={"snapshot_id": "snapshot-1"},
    )


def test_same_external_broker_account_can_bind_distinct_currency_subaccounts() -> None:
    with build_session() as db:
        user, portfolio, _account, connection, first_binding = seed_binding_fixture(db)
        usd_account = Account(
            portfolio=portfolio,
            name="Paper 美元子账户",
            account_type="paper",
            currency="USD",
            cash_balance=Decimal("0"),
            available_cash=Decimal("0"),
        )
        duplicate_cny = Account(
            portfolio=portfolio,
            name="Paper 人民币重复账户",
            account_type="paper",
            currency="CNY",
            cash_balance=Decimal("0"),
            available_cash=Decimal("0"),
        )
        db.add_all([usd_account, duplicate_cny])
        db.flush()

        second_binding = upsert_broker_account_binding(
            db,
            user_id=user.id,
            payload=BrokerAccountBindingCreate(
                connection_id=connection.id,
                portfolio_id=portfolio.id,
                account_id=usd_account.id,
                external_account_id=first_binding.external_account_id,
                reconciliation_interval_minutes=60,
                snapshot_max_age_minutes=60,
            ),
        )

        assert second_binding.external_account_id == first_binding.external_account_id
        assert second_binding.account.currency == "USD"
        with pytest.raises(BrokerAccountBindingError, match="相同币种"):
            upsert_broker_account_binding(
                db,
                user_id=user.id,
                payload=BrokerAccountBindingCreate(
                    connection_id=connection.id,
                    portfolio_id=portfolio.id,
                    account_id=duplicate_cny.id,
                    external_account_id=first_binding.external_account_id,
                    reconciliation_interval_minutes=60,
                    snapshot_max_age_minutes=60,
                ),
            )


def test_due_binding_without_snapshot_blocks_then_matching_snapshot_recovers() -> None:
    with build_session() as db:
        _user, portfolio, _account, _connection, binding = seed_binding_fixture(db)
        checked_at = now_china()

        missing_runs = reconcile_due_broker_accounts(
            db,
            checked_at=checked_at,
        )
        safety_switch = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.scope_id == portfolio.id,
                BrokerSafetySwitch.switch_code == "reconciliation_block",
            )
        )
        event_block = BrokerSafetySwitch(
            portfolio_id=portfolio.id,
            scope_type="portfolio",
            scope_id=portfolio.id,
            broker_type="paper",
            environment="sandbox",
            switch_code="broker_event_block",
            is_active=True,
            reason="券商终态冲突，等待完整快照。",
            activated_at=checked_at,
        )
        db.add(event_block)
        db.flush()

        assert len(missing_runs) == 1
        assert missing_runs[0].status == "failed"
        assert missing_runs[0].binding_id == binding.id
        assert missing_runs[0].issues[0].issue_type == "broker_snapshot_missing"
        assert safety_switch is not None
        assert safety_switch.is_active is True

        passed_run = ingest_broker_account_snapshot(
            db,
            binding=binding,
            snapshot=matching_snapshot(as_of=checked_at),
            received_at=checked_at,
        )
        db.flush()

        assert passed_run.status == "passed"
        assert passed_run.binding_id == binding.id
        assert binding.last_reconciliation_run_id == passed_run.id
        assert binding.last_error is None
        assert binding.snapshot_as_of == checked_at
        assert safety_switch.is_active is False
        assert event_block.is_active is False
        assert "完整账户对账" in (event_block.reason or "")


def test_due_binding_with_stale_snapshot_blocks_submission() -> None:
    with build_session() as db:
        _user, _portfolio, _account, _connection, binding = seed_binding_fixture(db)
        received_at = now_china()
        ingest_broker_account_snapshot(
            db,
            binding=binding,
            snapshot=matching_snapshot(as_of=received_at - timedelta(hours=2)),
            received_at=received_at,
        )
        checked_at = received_at + timedelta(hours=1)

        runs = reconcile_due_broker_accounts(db, checked_at=checked_at)

        assert len(runs) == 1
        assert runs[0].status == "failed"
        assert runs[0].issues[0].issue_type == "broker_snapshot_stale"
        assert binding.last_error == "券商账户快照已过期，已阻断后续提交。"


def test_one_passing_binding_cannot_clear_another_binding_block() -> None:
    with build_session() as db:
        user, portfolio, _account, connection, first_binding = seed_binding_fixture(db)
        second_account = Account(
            portfolio=portfolio,
            name="Paper 第二账户",
            account_type="paper",
            currency="CNY",
            cash_balance=Decimal("50000"),
            available_cash=Decimal("50000"),
        )
        db.add(second_account)
        db.flush()
        second_binding = upsert_broker_account_binding(
            db,
            user_id=user.id,
            payload=BrokerAccountBindingCreate(
                connection_id=connection.id,
                portfolio_id=portfolio.id,
                account_id=second_account.id,
                external_account_id="PAPER-ACCOUNT-002",
                reconciliation_interval_minutes=60,
                snapshot_max_age_minutes=60,
            ),
        )
        checked_at = now_china()
        reconcile_due_broker_accounts(db, checked_at=checked_at)
        safety_switch = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.scope_id == portfolio.id,
                BrokerSafetySwitch.switch_code == "reconciliation_block",
            )
        )
        assert safety_switch is not None
        assert safety_switch.is_active is True

        ingest_broker_account_snapshot(
            db,
            binding=first_binding,
            snapshot=matching_snapshot(as_of=checked_at),
            received_at=checked_at,
        )
        assert safety_switch.is_active is True
        assert "其它账户未通过" in (safety_switch.reason or "")

        ingest_broker_account_snapshot(
            db,
            binding=second_binding,
            snapshot=BrokerAccountSnapshotCreate(
                as_of=checked_at,
                cash_balance=Decimal("50000"),
                available_cash=Decimal("50000"),
                currency="CNY",
            ),
            received_at=checked_at,
        )
        assert safety_switch.is_active is False


def test_snapshot_rejects_future_out_of_order_and_wrong_currency() -> None:
    with build_session() as db:
        _user, _portfolio, _account, _connection, binding = seed_binding_fixture(db)
        received_at = now_china()

        with pytest.raises(BrokerAccountBindingError, match="显著晚于"):
            ingest_broker_account_snapshot(
                db,
                binding=binding,
                snapshot=matching_snapshot(
                    as_of=received_at + timedelta(minutes=6),
                ),
                received_at=received_at,
            )

        ingest_broker_account_snapshot(
            db,
            binding=binding,
            snapshot=matching_snapshot(as_of=received_at),
            received_at=received_at,
        )
        with pytest.raises(BrokerAccountBindingError, match="早于已接收"):
            ingest_broker_account_snapshot(
                db,
                binding=binding,
                snapshot=matching_snapshot(
                    as_of=received_at - timedelta(seconds=1),
                ),
                received_at=received_at,
            )

        wrong_currency = matching_snapshot(as_of=received_at)
        wrong_currency.currency = "USD"
        with pytest.raises(BrokerAccountBindingError, match="币种"):
            ingest_broker_account_snapshot(
                db,
                binding=binding,
                snapshot=wrong_currency,
                received_at=received_at,
            )


def test_due_binding_actively_pulls_snapshot_from_connector() -> None:
    class MatchingPuller:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str]] = []

        def pull_snapshot(
            self,
            *,
            connection_id: str,
            external_account_id: str,
        ) -> BrokerAccountSnapshotCreate:
            self.calls.append((connection_id, external_account_id))
            return matching_snapshot()

    with build_session() as db:
        _user, _portfolio, _account, connection, binding = seed_binding_fixture(db)
        connection.capabilities = {
            **connection.capabilities,
            "account_snapshot_pull": True,
        }
        puller = MatchingPuller()

        runs = reconcile_due_broker_accounts(
            db,
            checked_at=now_china(),
            snapshot_puller=puller,
        )

        assert len(runs) == 1
        assert runs[0].status == "passed"
        assert puller.calls == [(connection.id, "PAPER-ACCOUNT-001")]
        assert binding.snapshot_as_of is not None
        assert binding.last_error is None


def test_due_binding_connector_failure_creates_blocking_issue() -> None:
    class FailingPuller:
        def pull_snapshot(
            self,
            *,
            connection_id: str,
            external_account_id: str,
        ) -> BrokerAccountSnapshotCreate:
            raise BrokerConnectorError("connector 当前不可达。")

    with build_session() as db:
        _user, portfolio, _account, connection, binding = seed_binding_fixture(db)
        connection.capabilities = {
            **connection.capabilities,
            "account_snapshot_pull": True,
        }

        runs = reconcile_due_broker_accounts(
            db,
            checked_at=now_china(),
            snapshot_puller=FailingPuller(),
        )
        safety_switch = db.scalar(
            select(BrokerSafetySwitch).where(
                BrokerSafetySwitch.scope_id == portfolio.id,
                BrokerSafetySwitch.switch_code == "reconciliation_block",
            )
        )

        assert runs[0].status == "failed"
        assert runs[0].issues[0].issue_type == "broker_snapshot_pull_failed"
        assert "主动补拉失败" in (binding.last_error or "")
        assert safety_switch is not None
        assert safety_switch.is_active is True


def test_partial_snapshot_compares_only_covered_domains_and_records_gap() -> None:
    with build_session() as db:
        _user, _portfolio, _account, _connection, binding = seed_binding_fixture(db)
        checked_at = now_china()

        run = ingest_broker_account_snapshot(
            db,
            binding=binding,
            snapshot=BrokerAccountSnapshotCreate(
                as_of=checked_at,
                cash_balance=Decimal("100000"),
                available_cash=Decimal("88000"),
                currency="CNY",
                positions=[],
                orders=[],
                coverage=BrokerSnapshotCoverage(
                    cash=True,
                    positions=True,
                    orders=False,
                    executions=False,
                ),
            ),
            received_at=checked_at,
        )

        assert run.status == "passed"
        assert run.summary["coverage_complete"] is False
        assert run.summary["uncovered_domains"] == ["orders", "executions"]
        assert [issue.issue_type for issue in run.issues] == [
            "snapshot_domain_not_covered",
            "snapshot_domain_not_covered",
        ]
        assert all(issue.blocks_submission is False for issue in run.issues)
