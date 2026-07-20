from datetime import datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import CHINA_TZ, now_china
from app.db.base import Base
from app.models import (
    Account,
    BrokerStatementEntry,
    BrokerStatementImport,
    CashMovement,
    CorporateAction,
    CorporateActionBrokerSettlement,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    CorporateActionLotAllocation,
    DailyBarRecord,
    DataProviderRecord,
    DataQualityIssue,
    Exchange,
    Instrument,
    Market,
    Portfolio,
    Position,
    PositionLot,
    User,
)
from app.schemas.corporate_action import CorporateActionTerminalSettlementCreate
from app.services.corporate_actions import (
    apply_broker_statement_corporate_action,
    process_portfolio_corporate_actions,
    register_terminal_cash_settlement,
)
from app.services.ledger_snapshots import capture_portfolio_ledger_snapshot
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


def seed_entitlement_fixture(
    db: Session,
    *,
    account_type: str = "simulated",
) -> tuple[User, Portfolio, Account, Position, PositionLot]:
    today = now_china().date()
    user = User(
        email=f"corporate-action-{account_type}@example.com",
        display_name="公司行动测试用户",
        password_hash="hashed-password",
    )
    portfolio = Portfolio(
        user=user,
        name=f"{account_type} 组合",
        base_currency="CNY",
        status="active",
    )
    account = Account(
        portfolio=portfolio,
        name=f"{account_type} 账户",
        account_type=account_type,
        currency="CNY",
        cash_balance=Decimal("1000"),
        available_cash=Decimal("1000"),
    )
    market = Market(
        code="CN_A",
        name="A 股",
        currency="CNY",
        timezone="Asia/Shanghai",
    )
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    instrument = Instrument(
        market=market,
        exchange=exchange,
        symbol="600000.SH",
        name="测试银行",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
    )
    position = Position(
        portfolio=portfolio,
        account=account,
        instrument=instrument,
        market="CN_A",
        symbol=instrument.symbol,
        quantity=Decimal("1000"),
        available_quantity=Decimal("1000"),
        average_cost=Decimal("10"),
        last_price=Decimal("8"),
        market_value=Decimal("8000"),
        industry="银行",
    )
    lot = PositionLot(
        portfolio=portfolio,
        account=account,
        instrument=instrument,
        source_type="manual_opening",
        source_id="fixture",
        opened_at=datetime.combine(today, time.min, tzinfo=CHINA_TZ),
        original_quantity=Decimal("1000"),
        remaining_quantity=Decimal("1000"),
        unit_cost=Decimal("10"),
        original_cost_basis=Decimal("10000"),
        remaining_cost_basis=Decimal("10000"),
        currency="CNY",
        status="open",
        provenance={"fixture": True},
    )
    action = CorporateAction(
        instrument=instrument,
        action_type="dividend_and_stock",
        provider_code="tushare",
        source_event_id="600000.SH-2026",
        source_hash="a" * 64,
        ex_date=today,
        record_date=today,
        payable_date=today,
        effective_at=datetime.combine(today, time.min, tzinfo=CHINA_TZ),
        known_at=datetime.combine(today, time.min, tzinfo=CHINA_TZ),
        ingested_at=datetime.combine(today, time.min, tzinfo=CHINA_TZ),
        status="implemented",
        terms={
            "cash_dividend_before_tax_per_share": "0.10",
            "cash_dividend_after_tax_per_share": "0.08",
            "stock_dividend_per_share": "0.20",
            "listing_date": today.isoformat(),
        },
    )
    db.add_all(
        [user, portfolio, account, market, exchange, instrument, position, lot, action]
    )
    db.flush()
    capture_portfolio_ledger_snapshot(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        snapshot_date=today,
    )
    db.flush()
    return user, portfolio, account, position, lot


def test_simulated_account_posts_cash_and_shares_exactly_once() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, lot = seed_entitlement_fixture(db)

        first = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        second = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        events = list(db.scalars(select(CorporateActionLedgerEvent)))
        movements = list(db.scalars(select(CashMovement)))

        assert len(first) == 1
        assert len(second) == 1
        assert first[0].status == "settled"
        assert first[0].quantity_basis == Decimal("1000.0000")
        assert first[0].gross_cash_amount == Decimal("100.0000")
        assert first[0].estimated_tax_amount == Decimal("20.0000")
        assert first[0].net_cash_amount == Decimal("80.0000")
        assert first[0].share_quantity == Decimal("200.0000")
        assert account.cash_balance == Decimal("1080.0000")
        assert position.quantity == Decimal("1200.0000")
        assert position.average_cost == Decimal("8.3333")
        assert lot.remaining_quantity == Decimal("1200.0000")
        assert lot.remaining_cost_basis == Decimal("10000.0000")
        assert {event.event_type for event in events} == {
            "cash_accrual",
            "share_accrual",
            "cash_payment",
            "share_delivery",
        }
        assert len(movements) == 1
        assert movements[0].movement_date == today
        assert movements[0].movement_type == "dividend"


def test_broker_account_only_records_expected_entitlement() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, lot = seed_entitlement_fixture(
            db,
            account_type="brokerage",
        )

        entitlements = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )

        assert len(entitlements) == 1
        assert entitlements[0].status == "awaiting_broker"
        assert entitlements[0].execution_mode == "broker_expected"
        assert account.cash_balance == Decimal("1000")
        assert position.quantity == Decimal("1000")
        assert lot.remaining_quantity == Decimal("1000")
        assert db.scalar(select(CashMovement)) is None
        event_types = {
            event.event_type
            for event in db.scalars(select(CorporateActionLedgerEvent))
        }
        assert event_types == {"cash_accrual", "share_accrual"}


def test_broker_fractional_share_is_settled_with_cash_in_lieu() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, lot = seed_entitlement_fixture(
            db,
            account_type="brokerage",
        )
        action = db.scalar(select(CorporateAction))
        assert action is not None
        action.action_type = "split"
        action.terms = {
            "split_ratio": "1.0005",
            "listing_date": today.isoformat(),
        }
        entitlements = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        entitlement = entitlements[0]
        assert entitlement.status == "awaiting_broker"
        assert entitlement.share_quantity == Decimal("0.5000")

        statement_import = BrokerStatementImport(
            user_id=user.id,
            portfolio_id=portfolio.id,
            account_id=account.id,
            broker_type="fixture-broker",
            environment="historical_import",
            source_format="wealthquant-broker-history-csv-v1",
            source_file_name="现金替代.csv",
            source_sha256="d" * 64,
            idempotency_key="fractional-cash-in-lieu",
            status="review",
            review_version=0,
            period_start=today,
            period_end=today,
            currency="CNY",
            row_count=1,
            snapshot_count=1,
            trade_count=0,
            cash_flow_count=0,
            corporate_action_count=1,
            summary={},
            findings=[],
            applied_snapshot_ids=[],
        )
        entry = BrokerStatementEntry(
            statement_import=statement_import,
            row_number=2,
            record_type="corporate_action",
            record_date=today,
            source_row_hash="e" * 64,
            raw_data={},
            normalized_data={
                "matched_entitlement_id": entitlement.id,
                "external_id": "fractional-event-001",
                "actual_gross_cash": "0",
                "actual_tax": "0",
                "actual_cash_in_lieu": "5",
                "actual_net_cash": "5",
                "actual_share_quantity": "0",
                "match_basis": "explicit_entitlement_id",
            },
            findings=[],
        )
        db.add(statement_import)
        db.flush()

        settlement = apply_broker_statement_corporate_action(
            db,
            statement_import=statement_import,
            entry=entry,
        )

        assert settlement.match_status == "matched"
        assert settlement.differences == []
        assert settlement.actual_cash_in_lieu == Decimal("5")
        assert entitlement.status == "settled"
        assert account.cash_balance == Decimal("1000")
        assert position.quantity == Decimal("1000")
        assert lot.remaining_quantity == Decimal("1000")
        assert (
            db.scalar(
                select(CorporateActionBrokerSettlement).where(
                    CorporateActionBrokerSettlement.entitlement_id
                    == entitlement.id
                )
            )
            is not None
        )
        provider = DataProviderRecord(
            code="cash-in-lieu-performance-fixture",
            name="现金替代绩效测试行情",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all(
            [
                provider,
                DailyBarRecord(
                    provider=provider,
                    instrument=action.instrument,
                    market="CN_A",
                    symbol=action.instrument.symbol,
                    trade_date=today - timedelta(days=1),
                    open=Decimal("8"),
                    high=Decimal("8"),
                    low=Decimal("8"),
                    close=Decimal("8"),
                    volume=1000,
                    amount=Decimal("8000"),
                ),
                DailyBarRecord(
                    provider=provider,
                    instrument=action.instrument,
                    market="CN_A",
                    symbol=action.instrument.symbol,
                    trade_date=today,
                    open=Decimal("8"),
                    high=Decimal("8"),
                    low=Decimal("8"),
                    close=Decimal("8"),
                    volume=1000,
                    amount=Decimal("8000"),
                ),
            ]
        )
        account.cash_balance += settlement.actual_net_cash
        account.available_cash += settlement.actual_net_cash
        db.flush()

        performance = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=today,
        )

        assert performance.beginning_equity == Decimal("9000.0000")
        assert performance.ending_equity == Decimal("9005.0000")
        assert performance.cash_flow == Decimal("0")
        assert performance.return_rate == Decimal("0.00055556")
        assert Decimal(str(performance.attribution["net_pnl"])) == Decimal("5")
        instrument_row = performance.attribution["by_instrument"][0]
        assert Decimal(
            str(instrument_row["corporate_action_cash_income_local"])
        ) == Decimal("5")
        assert Decimal(str(instrument_row["net_pnl"])) == Decimal("5")
        assert performance.data_lineage["corporate_action_event_ids"] == [
            next(
                event.id
                for event in entitlement.events
                if event.event_type == "broker_cash_settlement"
            )
        ]


def test_broker_terminal_cash_settlement_matches_actual_without_mutating_position() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, lot = seed_entitlement_fixture(
            db,
            account_type="brokerage",
        )
        action = db.scalar(select(CorporateAction))
        assert action is not None
        action.action_type = "terminal_cash_settlement"
        action.payable_date = today
        action.terms = {
            "terminal_cash_before_tax_per_share": "12.00",
            "terminal_cash_after_tax_per_share": "11.50",
            "terminal_settlement_date": today.isoformat(),
            "currency": "CNY",
            "action_reason": "cash_merger",
            "source_authority": "上海证券交易所",
            "source_document_id": "SSE-BROKER-TERMINAL-001",
            "source_reference": "https://www.sse.com.cn/disclosure/broker-terminal-001",
            "source_published_at": action.known_at.isoformat(),
            "terms_confirmation": "explicit_authoritative_document",
        }
        entitlement = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )[0]
        statement_import = BrokerStatementImport(
            user_id=user.id,
            portfolio_id=portfolio.id,
            account_id=account.id,
            broker_type="fixture-broker",
            environment="historical_import",
            source_format="wealthquant-broker-history-csv-v1",
            source_file_name="终止结算.csv",
            source_sha256="f" * 64,
            idempotency_key="terminal-cash-settlement",
            status="review",
            review_version=0,
            period_start=today,
            period_end=today,
            currency="CNY",
            row_count=1,
            snapshot_count=1,
            trade_count=0,
            cash_flow_count=0,
            corporate_action_count=1,
            summary={},
            findings=[],
            applied_snapshot_ids=[],
        )
        entry = BrokerStatementEntry(
            statement_import=statement_import,
            row_number=2,
            record_type="corporate_action",
            record_date=today,
            source_row_hash="9" * 64,
            raw_data={},
            normalized_data={
                "matched_entitlement_id": entitlement.id,
                "external_id": "terminal-event-001",
                "actual_gross_cash": "12000",
                "actual_tax": "500",
                "actual_cash_in_lieu": "0",
                "actual_net_cash": "11500",
                "actual_share_quantity": "-1000",
                "match_basis": "explicit_entitlement_id",
            },
            findings=[],
        )
        db.add(statement_import)
        db.flush()

        settlement = apply_broker_statement_corporate_action(
            db,
            statement_import=statement_import,
            entry=entry,
        )
        movement = db.scalar(
            select(CashMovement).where(
                CashMovement.reference_id == settlement.id
            )
        )

        assert settlement.match_status == "matched"
        assert settlement.differences == []
        assert entitlement.status == "settled"
        assert movement is not None
        assert movement.movement_type == "terminal_cash_settlement"
        assert account.cash_balance == Decimal("1000")
        assert position.quantity == Decimal("1000")
        assert lot.remaining_quantity == Decimal("1000")


def test_integral_reverse_split_reduces_quantity_without_changing_cost_basis() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, _account, position, lot = seed_entitlement_fixture(db)
        action = db.scalar(select(CorporateAction))
        assert action is not None
        action.action_type = "reverse_split"
        action.terms = {
            "split_ratio": "0.5",
            "listing_date": today.isoformat(),
        }
        db.flush()

        entitlements = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        share_event = db.scalar(
            select(CorporateActionLedgerEvent).where(
                CorporateActionLedgerEvent.event_type == "share_delivery"
            )
        )

        assert entitlements[0].status == "settled"
        assert entitlements[0].share_quantity == Decimal("-500.0000")
        assert share_event is not None
        assert share_event.quantity_delta == Decimal("-500.0000")
        assert position.quantity == Decimal("500.0000")
        assert position.average_cost == Decimal("20.0000")
        assert lot.remaining_quantity == Decimal("500.0000")
        assert lot.remaining_cost_basis == Decimal("10000.0000")


def test_simulated_terminal_cash_settlement_closes_all_lots_exactly_once() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, lot = seed_entitlement_fixture(db)
        action = db.scalar(select(CorporateAction))
        assert action is not None
        action.action_type = "terminal_cash_settlement"
        action.terms = {
            "terminal_cash_before_tax_per_share": "12.00",
            "terminal_cash_after_tax_per_share": "11.50",
            "terminal_settlement_date": today.isoformat(),
            "currency": "CNY",
            "action_reason": "cash_merger",
            "source_authority": "上海证券交易所",
            "source_document_id": "SSE-TERMINAL-001",
            "source_reference": "https://www.sse.com.cn/disclosure/terminal-001",
            "source_published_at": action.known_at.isoformat(),
            "terms_confirmation": "explicit_authoritative_document",
        }
        action.payable_date = today
        db.flush()

        first = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        second = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        events = list(
            db.scalars(
                select(CorporateActionLedgerEvent).order_by(
                    CorporateActionLedgerEvent.event_type
                )
            )
        )
        allocation = db.scalar(select(CorporateActionLotAllocation))
        movements = list(db.scalars(select(CashMovement)))

        assert len(first) == 1
        assert len(second) == 1
        assert first[0].status == "settled"
        assert first[0].share_quantity == Decimal("-1000.0000")
        assert first[0].gross_cash_amount == Decimal("12000.0000")
        assert first[0].net_cash_amount == Decimal("11500.0000")
        assert account.cash_balance == Decimal("12500.0000")
        assert account.available_cash == Decimal("12500.0000")
        assert position.quantity == Decimal("0")
        assert position.available_quantity == Decimal("0")
        assert position.average_cost == Decimal("0")
        assert position.market_value == Decimal("0")
        assert lot.original_quantity == Decimal("1000")
        assert lot.remaining_quantity == Decimal("0")
        assert lot.remaining_cost_basis == Decimal("0")
        assert lot.status == "closed"
        assert {event.event_type for event in events} == {
            "terminal_settlement_accrual",
            "terminal_cash_settlement",
        }
        assert allocation is not None
        assert allocation.quantity_delta == Decimal("-1000.0000")
        assert allocation.cost_basis_released == Decimal("10000.0000")
        assert allocation.cash_proceeds == Decimal("11500.0000")
        assert allocation.realized_pnl == Decimal("1500.0000")
        assert len(movements) == 1
        assert movements[0].movement_type == "terminal_cash_settlement"


def test_terminal_cash_settlement_without_authoritative_terms_fails_closed() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, lot = seed_entitlement_fixture(db)
        action = db.scalar(select(CorporateAction))
        assert action is not None
        action.action_type = "terminal_cash_settlement"
        action.terms = {
            "terminal_cash_before_tax_per_share": "12",
            "terminal_cash_after_tax_per_share": "12",
            "currency": "CNY",
        }
        db.flush()

        entitlements = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )

        assert entitlements == []
        assert account.cash_balance == Decimal("1000")
        assert position.quantity == Decimal("1000")
        assert lot.remaining_quantity == Decimal("1000")
        assert db.scalar(select(CashMovement)) is None


def test_terminal_cash_settlement_rebuilds_performance_without_same_day_bar() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, _account, _position, _lot = seed_entitlement_fixture(db)
        action = db.scalar(select(CorporateAction))
        assert action is not None
        action.action_type = "terminal_cash_settlement"
        action.payable_date = today
        action.terms = {
            "terminal_cash_before_tax_per_share": "12.00",
            "terminal_cash_after_tax_per_share": "11.50",
            "terminal_settlement_date": today.isoformat(),
            "currency": "CNY",
            "action_reason": "cash_merger",
            "source_authority": "上海证券交易所",
            "source_document_id": "SSE-TERMINAL-PERFORMANCE-001",
            "source_reference": "https://www.sse.com.cn/disclosure/performance-001",
            "source_published_at": action.known_at.isoformat(),
            "terms_confirmation": "explicit_authoritative_document",
        }
        provider = DataProviderRecord(
            code="terminal-performance-fixture",
            name="终止结算绩效测试行情",
            provider_type="file",
            config={},
            is_active=True,
        )
        previous_bar = DailyBarRecord(
            provider=provider,
            instrument=action.instrument,
            market="CN_A",
            symbol=action.instrument.symbol,
            trade_date=today - timedelta(days=1),
            open=Decimal("8"),
            high=Decimal("8"),
            low=Decimal("8"),
            close=Decimal("8"),
            volume=1000,
            amount=Decimal("8000"),
        )
        db.add_all([provider, previous_bar])
        db.flush()
        process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )

        performance = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=today,
        )

        assert performance.status == "ready"
        assert performance.beginning_equity == Decimal("9000.0000")
        assert performance.ending_equity == Decimal("12500.0000")
        assert performance.cash_flow == Decimal("0")
        assert performance.realized_pnl == Decimal("3500.0000")
        assert performance.unrealized_pnl == Decimal("0.0000")
        assert performance.return_rate == Decimal("0.38888889")
        instrument_row = performance.attribution["by_instrument"][0]
        assert instrument_row["terminal_cash_settlement_quantity"] == "-1000.0000"
        assert instrument_row["terminal_cash_settlement_income_local"] == "11500.0000"
        assert performance.data_lineage["corporate_action_event_ids"]
        assert performance.data_lineage[
            "corporate_action_lot_allocation_ids"
        ]


def test_revision_after_settlement_keeps_original_performance_events() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, account, position, _lot = seed_entitlement_fixture(db)
        original_action = db.scalar(select(CorporateAction))
        assert original_action is not None
        provider = DataProviderRecord(
            code="revision-performance-fixture",
            name="公告修订绩效测试行情",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all(
            [
                provider,
                DailyBarRecord(
                    provider=provider,
                    instrument=original_action.instrument,
                    market="CN_A",
                    symbol=original_action.instrument.symbol,
                    trade_date=today - timedelta(days=1),
                    open=Decimal("8"),
                    high=Decimal("8"),
                    low=Decimal("8"),
                    close=Decimal("8"),
                    volume=1000,
                    amount=Decimal("8000"),
                ),
                DailyBarRecord(
                    provider=provider,
                    instrument=original_action.instrument,
                    market="CN_A",
                    symbol=original_action.instrument.symbol,
                    trade_date=today,
                    open=Decimal("8"),
                    high=Decimal("8"),
                    low=Decimal("8"),
                    close=Decimal("8"),
                    volume=1000,
                    amount=Decimal("8000"),
                ),
            ]
        )
        settled_entitlement = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )[0]
        before_revision = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=today,
        )
        frozen_event_ids = before_revision.data_lineage[
            "corporate_action_event_ids"
        ]
        before_values = (
            account.cash_balance,
            position.quantity,
            before_revision.ending_equity,
            before_revision.return_rate,
            before_revision.attribution["net_pnl"],
        )
        revision_time = datetime.combine(
            today,
            time(hour=1),
            tzinfo=CHINA_TZ,
        )
        revised_action = CorporateAction(
            instrument=original_action.instrument,
            action_type=original_action.action_type,
            provider_code=original_action.provider_code,
            source_event_id=original_action.source_event_id,
            source_hash="f" * 64,
            ex_date=today,
            record_date=today,
            payable_date=today,
            effective_at=revision_time,
            known_at=revision_time,
            ingested_at=revision_time,
            status="implemented",
            terms={
                "cash_dividend_before_tax_per_share": "0.12",
                "cash_dividend_after_tax_per_share": "0.09",
                "stock_dividend_per_share": "0.25",
                "listing_date": today.isoformat(),
            },
        )
        db.add(revised_action)
        db.flush()

        after_process = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )
        after_revision = rebuild_daily_performance(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            performance_date=today,
        )
        issue = db.scalar(
            select(DataQualityIssue).where(
                DataQualityIssue.issue_type
                == "CORPORATE_ACTION_REVISION_AFTER_SETTLEMENT"
            )
        )

        assert len(after_process) == 1
        assert settled_entitlement.status == "reconciliation_required"
        assert issue is not None
        assert db.scalar(
            select(CorporateActionEntitlement).where(
                CorporateActionEntitlement.corporate_action_id
                == revised_action.id
            )
        ) is None
        assert (
            account.cash_balance,
            position.quantity,
            after_revision.ending_equity,
            after_revision.return_rate,
            after_revision.attribution["net_pnl"],
        ) == before_values
        assert after_revision.data_lineage[
            "corporate_action_event_ids"
        ] == frozen_event_ids


def test_register_terminal_cash_settlement_is_idempotent_and_source_backed() -> None:
    today = now_china().date()
    with build_session() as db:
        user, _portfolio, _account, _position, _lot = seed_entitlement_fixture(db)
        published_at = now_china()
        payload = CorporateActionTerminalSettlementCreate(
            market="cn_a",
            symbol="600000.sh",
            action_reason="cash_merger",
            record_date=today,
            effective_date=today,
            settlement_date=today,
            currency="cny",
            gross_cash_per_share=Decimal("12"),
            net_cash_per_share=Decimal("11.5"),
            source_authority="上海证券交易所",
            source_document_id="SSE-TERMINAL-2026-001",
            source_reference="https://www.sse.com.cn/disclosure/terminal-2026-001",
            source_published_at=published_at,
            confirm_authoritative_terms=True,
        )

        first = register_terminal_cash_settlement(
            db,
            user_id=user.id,
            payload=payload,
        )
        repeated = register_terminal_cash_settlement(
            db,
            user_id=user.id,
            payload=payload,
        )

        assert repeated.id == first.id
        assert first.action_type == "terminal_cash_settlement"
        assert first.provider_code == "official_document_import"
        assert first.terms["source_document_id"] == "SSE-TERMINAL-2026-001"
        assert first.terms["source_reference"] == (
            "https://www.sse.com.cn/disclosure/terminal-2026-001"
        )


def test_missing_record_date_snapshot_opens_quality_issue_without_guessing() -> None:
    today = now_china().date()
    with build_session() as db:
        user, portfolio, _account, _position, _lot = seed_entitlement_fixture(db)
        snapshot = capture_portfolio_ledger_snapshot(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            snapshot_date=today,
        )
        db.delete(snapshot)
        db.flush()

        entitlements = process_portfolio_corporate_actions(
            db,
            user_id=user.id,
            portfolio_id=portfolio.id,
            as_of=today,
        )

        assert entitlements == []
        assert db.scalar(select(CorporateActionEntitlement)) is None
