from __future__ import annotations

from datetime import time, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Account,
    BrokerAccountBinding,
    BrokerConnection,
    BrokerShadowObservation,
    Market,
    MarketCalendar,
    OrderPlan,
    Portfolio,
    Strategy,
    StrategyVersion,
    User,
)
from app.schemas.broker import (
    BrokerAccountSnapshotCreate,
    BrokerLiveAdmissionCreate,
    BrokerSnapshotCoverage,
)
from app.services.broker_accounts import ingest_broker_account_snapshot
from app.services.broker_admissions import (
    BrokerAdmissionError,
    approve_live_admission,
    check_live_admission,
    get_shadow_readiness,
    revoke_live_admission,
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


def seed_admission_fixture(db: Session):
    user = User(
        email="live-admission@example.com",
        display_name="有限实盘验收用户",
        password_hash="hashed-password",
    )
    market = Market(
        code="US",
        name="美国股票",
        currency="USD",
        timezone="America/New_York",
    )
    portfolio = Portfolio(
        user=user,
        name="QMT 有限实盘组合",
        base_currency="USD",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name="QMT 现金账户",
        account_type="brokerage",
        currency="USD",
        cash_balance=Decimal("10000"),
        available_cash=Decimal("9000"),
    )
    connection = BrokerConnection(
        user=user,
        broker_type="qmt",
        environment="production",
        display_name="QMT Windows Agent",
        status="connected",
        capabilities={
            "account_snapshot": True,
            "account_snapshot_pull": True,
            "shadow_mode": True,
            "submit_order": True,
        },
    )
    strategy = Strategy(
        code="us-low-frequency",
        name="美股中低频策略",
        is_active=True,
    )
    strategy_version = StrategyVersion(
        strategy=strategy,
        version="1.0.0",
        parameters={},
        language="builtin",
        runtime="signal_engine_v1",
        data_items=["us_daily_bars"],
        is_active=True,
    )
    db.add_all([user, market, portfolio, account, connection, strategy])
    db.flush()
    now = now_china()
    binding = BrokerAccountBinding(
        user_id=user.id,
        connection_id=connection.id,
        portfolio_id=portfolio.id,
        account_id=account.id,
        external_account_id="U1234567",
        status="active",
        reconciliation_interval_minutes=60,
        snapshot_max_age_minutes=120,
        latest_snapshot=complete_snapshot(now).model_dump(mode="json"),
        snapshot_as_of=now,
        snapshot_received_at=now,
        last_reconciled_at=now,
        next_reconcile_at=now + timedelta(hours=1),
        last_error=None,
    )
    db.add(binding)
    db.flush()
    start_date = now.date() - timedelta(days=19)
    for offset in range(20):
        trade_date = start_date + timedelta(days=offset)
        db.add(
            MarketCalendar(
                market=market,
                trade_date=trade_date,
                is_open=True,
            )
        )
        db.add(
            BrokerShadowObservation(
                user_id=user.id,
                portfolio_id=portfolio.id,
                account_id=account.id,
                binding_id=binding.id,
                observed_on=trade_date,
                status="passed",
                coverage={
                    "cash": True,
                    "positions": True,
                    "orders": True,
                    "executions": True,
                },
                issue_count=0,
                blocking_issue_count=0,
                summary={"coverage_complete": True},
                observed_at=now - timedelta(days=19 - offset),
            )
        )
    db.flush()
    return user, market, portfolio, account, connection, binding, strategy_version


def complete_snapshot(as_of) -> BrokerAccountSnapshotCreate:
    return BrokerAccountSnapshotCreate(
        as_of=as_of,
        cash_balance=Decimal("10000"),
        available_cash=Decimal("9000"),
        currency="USD",
        positions=[],
        orders=[],
        execution_window_start=as_of - timedelta(days=6),
        executions=[],
        coverage=BrokerSnapshotCoverage(
            cash=True,
            positions=True,
            orders=True,
            executions=True,
        ),
        raw_payload={"provider": "qmt-agent-v1"},
    )


def admission_payload(
    *,
    binding_id: str,
    strategy_version_id: str,
) -> BrokerLiveAdmissionCreate:
    return BrokerLiveAdmissionCreate(
        binding_id=binding_id,
        market="US",
        allowed_symbols=["AAPL"],
        allowed_strategy_version_ids=[strategy_version_id],
        max_order_notional=Decimal("1000"),
        max_daily_notional=Decimal("2000"),
        window_timezone="Asia/Shanghai",
        window_start=time(0, 0),
        window_end=time(23, 59, 59),
        minimum_shadow_days=20,
        approval_reason="已完成二十个交易日影子运行和紧急停止演练。",
        expires_at=now_china() + timedelta(days=30),
    )


def test_live_admission_rejects_unpromoted_python_strategy_version() -> None:
    with build_session() as db:
        user, _market, _portfolio, _account, _connection, binding, version = (
            seed_admission_fixture(db)
        )
        version.language = "python"
        version.source_code = "def handle_data(context, data):\n    pass"
        version.runtime = "python_research_v1"
        db.flush()

        with pytest.raises(BrokerAdmissionError, match="正式晋级"):
            approve_live_admission(
                db,
                user_id=user.id,
                payload=admission_payload(
                    binding_id=binding.id,
                    strategy_version_id=version.id,
                ),
            )


def test_live_admission_rejects_provider_outside_qmt_ptrade_allowlist() -> None:
    with build_session() as db:
        user, _market, _portfolio, _account, connection, binding, version = (
            seed_admission_fixture(db)
        )
        connection.broker_type = "ibkr"
        db.flush()

        with pytest.raises(BrokerAdmissionError, match="QMT/PTrade 白名单"):
            approve_live_admission(
                db,
                user_id=user.id,
                payload=admission_payload(
                    binding_id=binding.id,
                    strategy_version_id=version.id,
                ),
            )


def test_shadow_readiness_uses_latest_observation_for_each_market_day() -> None:
    with build_session() as db:
        user, _market, _portfolio, account, _connection, binding, _version = (
            seed_admission_fixture(db)
        )

        ready = get_shadow_readiness(
            db,
            user_id=user.id,
            binding_id=binding.id,
            market_code="US",
        )
        assert ready.ready is True
        assert ready.passed_shadow_days == 20

        db.add(
            BrokerShadowObservation(
                user_id=user.id,
                portfolio_id=binding.portfolio_id,
                account_id=account.id,
                binding_id=binding.id,
                observed_on=ready.latest_observed_on,
                status="partial",
                coverage={
                    "cash": True,
                    "positions": True,
                    "orders": False,
                    "executions": False,
                },
                issue_count=2,
                blocking_issue_count=0,
                summary={"coverage_complete": False},
                observed_at=now_china() + timedelta(seconds=1),
            )
        )
        db.flush()

        blocked = get_shadow_readiness(
            db,
            user_id=user.id,
            binding_id=binding.id,
            market_code="US",
        )
        assert blocked.ready is False
        assert blocked.passed_shadow_days == 19
        assert blocked.blockers == [
            "shadow_coverage_incomplete",
            "shadow_days_insufficient",
        ]


def test_live_admission_limits_submission_and_revoke_fails_closed() -> None:
    with build_session() as db:
        user, _market, portfolio, account, _connection, binding, strategy_version = (
            seed_admission_fixture(db)
        )
        admission = approve_live_admission(
            db,
            user_id=user.id,
            payload=admission_payload(
                binding_id=binding.id,
                strategy_version_id=strategy_version.id,
            ),
        )
        plan = OrderPlan(
            user_id=user.id,
            portfolio_id=portfolio.id,
            source_type="rebalance_proposal",
            source_id="proposal-1",
            market="US",
            symbol="AAPL",
            side="buy",
            order_type="limit",
            quantity=Decimal("2"),
            limit_price=Decimal("190"),
            estimated_amount=Decimal("380"),
            estimated_execution_price=Decimal("190"),
            estimated_gross_amount=Decimal("380"),
            estimated_commission=Decimal("0"),
            estimated_tax=Decimal("0"),
            estimated_fee=Decimal("0"),
            estimated_slippage=Decimal("0"),
            estimated_net_cash_effect=Decimal("-380"),
            status="approved",
            risk_status="PASS",
        )
        db.add(plan)
        db.flush()

        with patch(
            "app.services.broker_admissions._strategy_version_ids_for_plan",
            return_value=[strategy_version.id],
        ):
            decision = check_live_admission(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                account_id=account.id,
                broker_type="qmt",
                environment="production",
                order_plan=plan,
                manual_confirmation=True,
            )
        assert decision.status == "PASS"
        assert decision.evidence["admission_id"] == admission.id

        plan.estimated_gross_amount = Decimal("1000.01")
        with patch(
            "app.services.broker_admissions._strategy_version_ids_for_plan",
            return_value=[strategy_version.id],
        ):
            oversized = check_live_admission(
                db,
                user_id=user.id,
                portfolio_id=portfolio.id,
                account_id=account.id,
                broker_type="qmt",
                environment="production",
                order_plan=plan,
                manual_confirmation=True,
            )
        assert oversized.status == "BLOCK"
        assert oversized.rule_codes == ["admission_order_notional_exceeded"]

        revoke_live_admission(
            db,
            user_id=user.id,
            admission_id=admission.id,
            reason="立即停止该账户的所有真实订单提交。",
        )
        revoked = check_live_admission(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            account_id=account.id,
            broker_type="qmt",
            environment="production",
            order_plan=plan,
            manual_confirmation=True,
        )
        assert revoked.status == "BLOCK"
        assert revoked.rule_codes == ["live_admission_missing"]


def test_live_admission_rejects_partial_shadow_and_non_production_binding() -> None:
    with build_session() as db:
        user, _market, _portfolio, account, connection, binding, strategy_version = (
            seed_admission_fixture(db)
        )
        connection.environment = "sandbox"
        with pytest.raises(BrokerAdmissionError, match="production"):
            approve_live_admission(
                db,
                user_id=user.id,
                payload=admission_payload(
                    binding_id=binding.id,
                    strategy_version_id=strategy_version.id,
                ),
            )

        connection.environment = "production"
        latest_date = now_china().date()
        db.add(
            BrokerShadowObservation(
                user_id=user.id,
                portfolio_id=binding.portfolio_id,
                account_id=account.id,
                binding_id=binding.id,
                observed_on=latest_date,
                status="failed",
                coverage={
                    "cash": True,
                    "positions": True,
                    "orders": True,
                    "executions": True,
                },
                issue_count=1,
                blocking_issue_count=1,
                summary={"coverage_complete": True},
                observed_at=now_china() + timedelta(seconds=1),
            )
        )
        db.flush()
        with pytest.raises(BrokerAdmissionError, match="影子运行"):
            approve_live_admission(
                db,
                user_id=user.id,
                payload=admission_payload(
                    binding_id=binding.id,
                    strategy_version_id=strategy_version.id,
                ),
            )


def test_ingested_snapshot_automatically_records_shadow_observation() -> None:
    with build_session() as db:
        user, _market, _portfolio, _account, _connection, binding, _version = (
            seed_admission_fixture(db)
        )
        db.query(BrokerShadowObservation).delete()
        db.flush()
        timestamp = now_china()

        run = ingest_broker_account_snapshot(
            db,
            binding=binding,
            snapshot=complete_snapshot(timestamp),
            received_at=timestamp,
        )

        observation = db.query(BrokerShadowObservation).one()
        assert run.status == "passed"
        assert observation.user_id == user.id
        assert observation.reconciliation_run_id == run.id
        assert observation.status == "passed"
        assert observation.coverage["executions"] is True
