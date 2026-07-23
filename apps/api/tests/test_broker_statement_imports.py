from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.time import CHINA_TZ, now_china
from app.models import (
    Account,
    BrokerSafetySwitch,
    BrokerStatementImport,
    CashMovement,
    CorporateAction,
    CorporateActionBrokerSettlement,
    CorporateActionEntitlement,
    CorporateActionLedgerEvent,
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    Market,
    PortfolioLedgerSnapshot,
    Trade,
    User,
)
from app.services.instrument_identity import ensure_ticker_identifier
from app.services.reviews import rebuild_daily_performance
from tests.test_risk_analytics_api import build_api_client, headers, register


def _seed_statement_case(
    client: TestClient,
    session_local: sessionmaker[Session],
    tokens: dict[str, object],
    *,
    email: str,
) -> tuple[str, str, str, str]:
    response = client.post(
        "/api/v1/portfolios",
        headers=headers(tokens),
        json={
            "name": "历史账单导入测试",
            "account_name": "人民币历史账户",
            "base_currency": "CNY",
            "initial_cash": "50000",
        },
    )
    assert response.status_code == 201
    portfolio_id = response.json()["portfolio"]["id"]
    account_id = response.json()["account"]["id"]
    first_date = now_china().date() - timedelta(days=2)
    second_date = first_date + timedelta(days=1)
    with session_local() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        market = Market(
            code="CN",
            name="中国内地",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(code="SSE", name="上海证券交易所", market=market)
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="510300.SH",
            name="沪深300ETF",
            instrument_type="etf",
            lot_size=100,
            tick_size="0.001",
            listing_status="listed",
        )
        provider = DataProviderRecord(
            code="statement-import-fixture",
            name="历史账单行情",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add_all([market, exchange, instrument, provider])
        db.flush()
        ensure_ticker_identifier(
            db,
            instrument=instrument,
            provider_code="statement-import-fixture",
        )
        for trade_date in (first_date, second_date):
            db.add(
                DailyBarRecord(
                    provider=provider,
                    instrument=instrument,
                    market="CN",
                    symbol=instrument.symbol,
                    trade_date=trade_date,
                    open=Decimal("10"),
                    high=Decimal("10"),
                    low=Decimal("10"),
                    close=Decimal("10"),
                    volume=100000,
                    amount=Decimal("1000000"),
                )
            )
        db.commit()
        return (
            portfolio_id,
            account_id,
            first_date.isoformat(),
            second_date.isoformat(),
        )


def _valid_csv(first_date: str, second_date: str) -> str:
    return (
        "record_type,record_date,currency,external_id,traded_at,cash_flow_type,"
        "market,symbol,side,quantity,available_quantity,price,average_cost,"
        "last_price,market_value,commission,tax,other_fee,amount,cash_balance,"
        "available_cash\n"
        f"balance,{first_date},CNY,,,,,,,,,,,,,,,,,10000,10000\n"
        f"balance,{second_date},CNY,,,,,,,,,,,,,,,,,8995,8995\n"
        f"position,{second_date},CNY,,,,CN,510300.SH,,100,100,,10,10,1000"
        ",,,,,,,\n"
        f"trade,{second_date},CNY,execution-001,{second_date}T10:15:00+08:00,,"
        "CN,510300.SH,buy,100,,10,,,,5,0,0,,,\n"
    )


def test_statement_import_is_private_idempotent_and_builds_history() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "statement-owner@example.com"
        owner = register(client, owner_email)
        other = register(client, "statement-other@example.com")
        portfolio_id, account_id, first_date, second_date = _seed_statement_case(
            client,
            session_local,
            owner,
            email=owner_email,
        )
        payload = {
            "portfolio_id": portfolio_id,
            "account_id": account_id,
            "broker_type": "fixture-broker",
            "source_file_name": "../历史账单.csv",
            "csv_content": _valid_csv(first_date, second_date),
            "idempotency_key": "statement-import-001",
        }

        first = client.post(
            "/api/v1/broker-statement-imports",
            headers=headers(owner),
            json=payload,
        )
        repeated = client.post(
            "/api/v1/broker-statement-imports",
            headers=headers(owner),
            json=payload,
        )

        assert first.status_code == 201, first.text
        assert repeated.status_code == 201, repeated.text
        statement_import = first.json()
        assert repeated.json()["id"] == statement_import["id"]
        assert statement_import["status"] == "review"
        assert statement_import["source_file_name"] == "历史账单.csv"
        assert statement_import["snapshot_count"] == 2
        assert statement_import["trade_count"] == 1
        assert len(statement_import["entries"]) == 4

        private = client.get(
            f"/api/v1/broker-statement-imports/{statement_import['id']}",
            headers=headers(other),
        )
        assert private.status_code == 404

        applied = client.post(
            f"/api/v1/broker-statement-imports/{statement_import['id']}/apply",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "reason": "账单来源已与券商原始报表逐项核对无误。",
            },
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["status"] == "applied"
        assert len(applied.json()["applied_snapshot_ids"]) == 2

        with session_local() as db:
            account = db.get(Account, account_id)
            assert account is not None
            assert account.cash_balance == Decimal("50000.0000")
            snapshots = list(
                db.scalars(
                    select(PortfolioLedgerSnapshot)
                    .where(PortfolioLedgerSnapshot.portfolio_id == portfolio_id)
                    .order_by(PortfolioLedgerSnapshot.snapshot_date)
                )
            )
            assert [snapshot.model_version for snapshot in snapshots] == [
                "broker-statement-import-v2",
                "broker-statement-import-v2",
            ]
            assert all(
                snapshot.data_lineage["current_account_mutation"] is False
                for snapshot in snapshots
            )
            trade = db.scalar(
                select(Trade).where(Trade.execution_id == "execution-001")
            )
            assert trade is not None
            assert trade.net_cash_effect == Decimal("-1005.0000")
            movement = db.scalar(
                select(CashMovement).where(
                    CashMovement.reference_id == trade.id,
                    CashMovement.movement_type == "trade",
                )
            )
            assert movement is not None
            performance = rebuild_daily_performance(
                db,
                user_id=statement_import["user_id"],
                portfolio_id=portfolio_id,
                performance_date=now_china().date() - timedelta(days=1),
            )
            assert Decimal(str(performance.attribution["net_pnl"])) == Decimal("-5")
            by_strategy = performance.attribution["by_strategy"]
            assert isinstance(by_strategy, list)
            assert by_strategy[0]["source"] == "unassigned_holdings"
            assert Decimal(str(by_strategy[0]["net_pnl"])) == Decimal("-5")
            assert by_strategy[0]["trade_ids"] == []


def test_statement_import_blocks_non_reconciled_cash() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "statement-blocked@example.com"
        owner = register(client, owner_email)
        portfolio_id, account_id, first_date, second_date = _seed_statement_case(
            client,
            session_local,
            owner,
            email=owner_email,
        )
        csv_content = _valid_csv(first_date, second_date).replace(
            f"balance,{second_date},CNY,,,,,,,,,,,,,,,,,8995,8995",
            f"balance,{second_date},CNY,,,,,,,,,,,,,,,,,9000,9001",
        )
        created = client.post(
            "/api/v1/broker-statement-imports",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "account_id": account_id,
                "broker_type": "fixture-broker",
                "source_file_name": "不守恒账单.csv",
                "csv_content": csv_content,
                "idempotency_key": "statement-import-blocked",
            },
        )
        assert created.status_code == 201, created.text
        payload = created.json()
        assert payload["status"] == "blocked"
        assert any(
            item["code"] == "daily_cash_reconciliation_failed"
            for item in payload["findings"]
        )
        assert any(
            item["code"] == "available_cash_exceeds_cash_balance"
            for item in payload["findings"]
        )

        applied = client.post(
            f"/api/v1/broker-statement-imports/{payload['id']}/apply",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "reason": "尝试应用一份未通过守恒校验的历史账单。",
            },
        )
        assert applied.status_code == 409
        with session_local() as db:
            persisted = db.get(BrokerStatementImport, payload["id"])
            assert persisted is not None
            assert persisted.status == "blocked"


def test_statement_import_matches_broker_corporate_action_and_requires_review() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "statement-corporate-action@example.com"
        owner = register(client, owner_email)
        portfolio_id, account_id, first_date_raw, second_date_raw = (
            _seed_statement_case(
                client,
                session_local,
                owner,
                email=owner_email,
            )
        )
        first_date = date.fromisoformat(first_date_raw)
        second_date = date.fromisoformat(second_date_raw)
        with session_local() as db:
            account = db.get(Account, account_id)
            instrument = db.scalar(
                select(Instrument).where(Instrument.symbol == "510300.SH")
            )
            user = db.scalar(select(User).where(User.email == owner_email))
            assert account is not None
            assert instrument is not None
            assert user is not None
            account.account_type = "brokerage"
            action = CorporateAction(
                instrument=instrument,
                action_type="dividend_and_stock",
                provider_code="tushare",
                source_event_id="510300.SH-corporate-action",
                source_hash="b" * 64,
                ex_date=first_date,
                record_date=first_date,
                payable_date=second_date,
                effective_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                known_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                ingested_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                status="implemented",
                terms={},
            )
            db.add(action)
            db.flush()
            entitlement = CorporateActionEntitlement(
                user_id=user.id,
                portfolio_id=portfolio_id,
                account_id=account_id,
                corporate_action_id=action.id,
                instrument_id=instrument.id,
                provider_code=action.provider_code,
                source_event_id=action.source_event_id,
                source_hash=action.source_hash,
                action_type=action.action_type,
                record_date=first_date,
                ex_date=first_date,
                payable_date=second_date,
                share_delivery_date=second_date,
                currency="CNY",
                execution_mode="broker_expected",
                status="awaiting_broker",
                quantity_basis=Decimal("1000"),
                gross_cash_amount=Decimal("100"),
                estimated_tax_amount=Decimal("20"),
                net_cash_amount=Decimal("80"),
                share_quantity=Decimal("200"),
                price_adjustment_policy="raw-corporate-action-ledger-v1",
                input_hash="c" * 64,
                terms={},
                evidence={"fixture": True},
            )
            db.add(entitlement)
            db.commit()
            entitlement_id = entitlement.id

        header = (
            "record_type,record_date,currency,external_id,market,symbol,"
            "corporate_action_type,entitlement_id,gross_cash_amount,tax,"
            "cash_in_lieu,share_quantity_delta\n"
        )
        csv_content = (
            header
            + f"corporate_action,{second_date},CNY,ca-event-001,CN,510300.SH,"
            + f"dividend_and_stock,{entitlement_id},100,25,0,200\n"
        )
        created = client.post(
            "/api/v1/broker-statement-imports",
            headers=headers(owner),
            json={
                "portfolio_id": portfolio_id,
                "account_id": account_id,
                "broker_type": "fixture-broker",
                "source_file_name": "公司行动实际结算.csv",
                "csv_content": csv_content,
                "idempotency_key": "statement-corporate-action-001",
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["status"] == "review"
        assert created.json()["snapshot_count"] == 0
        assert created.json()["corporate_action_count"] == 1

        applied = client.post(
            f"/api/v1/broker-statement-imports/{created.json()['id']}/apply",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "reason": "已与券商公司行动、股息和预扣税原始报表逐项核对。",
            },
        )
        assert applied.status_code == 200, applied.text
        with session_local() as db:
            settlement = db.scalar(
                select(CorporateActionBrokerSettlement).where(
                    CorporateActionBrokerSettlement.external_event_id
                    == "ca-event-001"
                )
            )
            entitlement = db.get(CorporateActionEntitlement, entitlement_id)
            switch = db.scalar(
                select(BrokerSafetySwitch).where(
                    BrokerSafetySwitch.portfolio_id == portfolio_id,
                    BrokerSafetySwitch.switch_code == "reconciliation_block",
                )
            )
            assert settlement is not None
            assert entitlement is not None
            assert settlement.match_status == "difference"
            assert settlement.review_status == "open"
            assert settlement.actual_net_cash == Decimal("75.0000")
            assert {item["field"] for item in settlement.differences} == {
                "withholding_tax",
                "dividend_net_cash",
            }
            assert entitlement.status == "reconciliation_required"
            assert switch is not None
            assert switch.is_active is True
            assert switch.environment == "*"
            assert {
                event.event_type
                for event in db.scalars(
                    select(CorporateActionLedgerEvent).where(
                        CorporateActionLedgerEvent.entitlement_id == entitlement_id
                    )
                )
            } == {"broker_cash_settlement", "broker_share_settlement"}
            settlement_id = settlement.id

        resolved = client.post(
            f"/api/v1/corporate-actions/broker-settlements/{settlement_id}/resolve",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "resolution": "accepted_actual",
                "reason": "已确认券商按账户税务身份实际预扣二十五元，接受实际结果。",
            },
        )
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["review_status"] == "resolved"
        with session_local() as db:
            entitlement = db.get(CorporateActionEntitlement, entitlement_id)
            switch = db.scalar(
                select(BrokerSafetySwitch).where(
                    BrokerSafetySwitch.portfolio_id == portfolio_id,
                    BrokerSafetySwitch.switch_code == "reconciliation_block",
                )
            )
            assert entitlement is not None
            assert entitlement.status == "settled"
            assert switch is not None
            assert switch.is_active is True


def test_ibkr_flex_endpoint_normalizes_and_applies_actual_settlement() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "statement-ibkr-flex@example.com"
        owner = register(client, owner_email)
        portfolio_id, account_id, first_date_raw, second_date_raw = (
            _seed_statement_case(
                client,
                session_local,
                owner,
                email=owner_email,
            )
        )
        first_date = date.fromisoformat(first_date_raw)
        second_date = date.fromisoformat(second_date_raw)
        with session_local() as db:
            account = db.get(Account, account_id)
            instrument = db.scalar(
                select(Instrument).where(Instrument.symbol == "510300.SH")
            )
            user = db.scalar(select(User).where(User.email == owner_email))
            assert account is not None
            assert instrument is not None
            assert user is not None
            account.account_type = "brokerage"
            account.currency = "USD"
            account.portfolio.base_currency = "USD"
            instrument.market.code = "US"
            instrument.market.currency = "USD"
            instrument.symbol = "AAPL"
            instrument.name = "Apple"
            ensure_ticker_identifier(
                db,
                instrument=instrument,
                provider_code="statement-import-fixture",
            )
            action = CorporateAction(
                instrument=instrument,
                action_type="dividend_and_stock",
                provider_code="fixture-us",
                source_event_id="AAPL-flex-event",
                source_hash="3" * 64,
                ex_date=first_date,
                record_date=first_date,
                payable_date=second_date,
                effective_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                known_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                ingested_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                status="implemented",
                terms={},
            )
            db.add(action)
            db.flush()
            entitlement = CorporateActionEntitlement(
                user_id=user.id,
                portfolio_id=portfolio_id,
                account_id=account_id,
                corporate_action_id=action.id,
                instrument_id=instrument.id,
                provider_code=action.provider_code,
                source_event_id=action.source_event_id,
                source_hash=action.source_hash,
                action_type=action.action_type,
                record_date=first_date,
                ex_date=first_date,
                payable_date=second_date,
                share_delivery_date=second_date,
                currency="USD",
                execution_mode="broker_expected",
                status="awaiting_broker",
                quantity_basis=Decimal("100"),
                gross_cash_amount=Decimal("100"),
                estimated_tax_amount=Decimal("20"),
                net_cash_amount=Decimal("80"),
                share_quantity=Decimal("20"),
                price_adjustment_policy="raw-corporate-action-ledger-v1",
                input_hash="4" * 64,
                terms={},
                evidence={"fixture": True},
            )
            db.add(entitlement)
            db.commit()
            entitlement_id = entitlement.id

        content = (
            Path(__file__).parent
            / "fixtures"
            / "brokers"
            / "ibkr"
            / "flex_corporate_actions.xml"
        ).read_text(encoding="utf-8")
        content = content.replace("20260720", second_date.strftime("%Y%m%d"))
        request_payload = {
            "portfolio_id": portfolio_id,
            "account_id": account_id,
            "market": "US",
            "environment": "paper",
            "external_account_id": "U1234567",
            "entitlement_id": entitlement_id,
            "content_format": "xml",
            "source_file_name": "ibkr-flex.xml",
            "content": content,
            "idempotency_key": "ibkr-flex-corporate-action-001",
        }
        created = client.post(
            "/api/v1/broker-statement-imports/ibkr-flex-corporate-actions",
            headers=headers(owner),
            json=request_payload,
        )
        repeated = client.post(
            "/api/v1/broker-statement-imports/ibkr-flex-corporate-actions",
            headers=headers(owner),
            json=request_payload,
        )

        assert created.status_code == 201, created.text
        assert repeated.status_code == 201, repeated.text
        assert repeated.json()["id"] == created.json()["id"]
        assert created.json()["source_format"] == "ibkr-flex-corporate-actions-v1"
        assert created.json()["external_account_id"] == "U1234567"
        assert created.json()["corporate_action_count"] == 1
        assert created.json()["snapshot_count"] == 0
        assert created.json()["status"] == "review", created.json()["findings"]
        source_adapter = created.json()["summary"]["source_adapter"]
        assert source_adapter["adapter"] == "ibkr-flex-corporate-actions-v1"
        assert source_adapter["content_format"] == "xml"
        assert source_adapter["raw_source_persisted"] is False
        assert source_adapter["required_sections"] == [
            "Corporate Actions",
            "Cash Transactions",
        ]
        entry = created.json()["entries"][0]
        assert entry["normalized_data"]["actual_gross_cash"] == "100.0000"
        assert entry["normalized_data"]["actual_tax"] == "20.0000"
        assert entry["normalized_data"]["actual_share_quantity"] == "20.0000"
        assert "ibkr_source_rows_json" in entry["raw_data"]

        applied = client.post(
            f"/api/v1/broker-statement-imports/{created.json()['id']}/apply",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "reason": "已核对 IBKR Flex transaction ID、股息、预扣税和送股数量。",
            },
        )
        assert applied.status_code == 200, applied.text
        with session_local() as db:
            entitlement = db.get(CorporateActionEntitlement, entitlement_id)
            settlement = db.scalar(
                select(CorporateActionBrokerSettlement).where(
                    CorporateActionBrokerSettlement.entitlement_id == entitlement_id
                )
            )
            assert entitlement is not None
            assert settlement is not None
            assert entitlement.status == "settled"
            assert settlement.match_status == "matched"
            assert settlement.broker_type == "ibkr"
            assert settlement.actual_net_cash == Decimal("80.0000")
            assert settlement.actual_share_quantity == Decimal("20.0000")


def test_futu_opend_cash_flow_preview_and_explicit_dividend_import() -> None:
    with build_api_client() as (client, session_local):
        owner_email = "statement-futu-opend@example.com"
        owner = register(client, owner_email)
        portfolio_id, account_id, first_date_raw, second_date_raw = (
            _seed_statement_case(
                client,
                session_local,
                owner,
                email=owner_email,
            )
        )
        first_date = date.fromisoformat(first_date_raw)
        second_date = date.fromisoformat(second_date_raw)
        with session_local() as db:
            account = db.get(Account, account_id)
            instrument = db.scalar(
                select(Instrument).where(Instrument.symbol == "510300.SH")
            )
            user = db.scalar(select(User).where(User.email == owner_email))
            assert account is not None
            assert instrument is not None
            assert user is not None
            account.account_type = "brokerage"
            account.currency = "USD"
            account.portfolio.base_currency = "USD"
            instrument.market.code = "US"
            instrument.market.currency = "USD"
            instrument.symbol = "AAPL"
            instrument.name = "Apple"
            ensure_ticker_identifier(
                db,
                instrument=instrument,
                provider_code="statement-import-fixture",
            )
            action = CorporateAction(
                instrument=instrument,
                action_type="cash_dividend",
                provider_code="fixture-us",
                source_event_id="AAPL-futu-event",
                source_hash="5" * 64,
                ex_date=first_date,
                record_date=first_date,
                payable_date=second_date,
                effective_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                known_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                ingested_at=datetime.combine(first_date, time.min, tzinfo=CHINA_TZ),
                status="implemented",
                terms={},
            )
            db.add(action)
            db.flush()
            entitlement = CorporateActionEntitlement(
                user_id=user.id,
                portfolio_id=portfolio_id,
                account_id=account_id,
                corporate_action_id=action.id,
                instrument_id=instrument.id,
                provider_code=action.provider_code,
                source_event_id=action.source_event_id,
                source_hash=action.source_hash,
                action_type=action.action_type,
                record_date=first_date,
                ex_date=first_date,
                payable_date=second_date,
                share_delivery_date=second_date,
                currency="USD",
                execution_mode="broker_expected",
                status="awaiting_broker",
                quantity_basis=Decimal("100"),
                gross_cash_amount=Decimal("100"),
                estimated_tax_amount=Decimal("20"),
                net_cash_amount=Decimal("80"),
                share_quantity=Decimal("0"),
                price_adjustment_policy="raw-corporate-action-ledger-v1",
                input_hash="6" * 64,
                terms={},
                evidence={"fixture": True},
            )
            db.add(entitlement)
            db.commit()
            entitlement_id = entitlement.id

        content = (
            Path(__file__).parent
            / "fixtures"
            / "brokers"
            / "futu"
            / "opend_cash_flow.csv"
        ).read_text(encoding="utf-8")
        content = content.replace("2026-06-15", second_date.isoformat())
        preview = client.post(
            "/api/v1/broker-statement-imports/futu-opend-cash-flow/preview",
            headers=headers(owner),
            json={"content": content},
        )
        assert preview.status_code == 200, preview.text
        assert preview.json()["source_row_count"] == 3
        assert preview.json()["rows"][0]["cashflow_id"] == "910001"
        assert preview.json()["rows"][0]["cashflow_amount"] == "100.00"

        request_payload = {
            "portfolio_id": portfolio_id,
            "account_id": account_id,
            "environment": "historical_import",
            "external_account_id": "281756457888247915",
            "entitlement_id": entitlement_id,
            "source_file_name": "futu-opend-cash-flow.csv",
            "content": content,
            "gross_cashflow_ids": ["910001"],
            "tax_cashflow_ids": ["910002"],
            "idempotency_key": "futu-opend-cash-dividend-001",
        }
        created = client.post(
            "/api/v1/broker-statement-imports/futu-opend-cash-dividends",
            headers=headers(owner),
            json=request_payload,
        )
        repeated = client.post(
            "/api/v1/broker-statement-imports/futu-opend-cash-dividends",
            headers=headers(owner),
            json=request_payload,
        )

        assert created.status_code == 201, created.text
        assert repeated.status_code == 201, repeated.text
        assert repeated.json()["id"] == created.json()["id"]
        assert created.json()["source_format"] == "futu-opend-cash-flow-v1"
        assert created.json()["external_account_id"] == "281756457888247915"
        assert created.json()["status"] == "review"
        source_adapter = created.json()["summary"]["source_adapter"]
        assert source_adapter["selection_basis"] == "explicit_cashflow_ids"
        assert source_adapter["remark_parsing"] is False
        assert source_adapter["raw_source_persisted"] is False
        entry = created.json()["entries"][0]
        assert entry["normalized_data"]["actual_gross_cash"] == "100.0000"
        assert entry["normalized_data"]["actual_tax"] == "20.0000"
        assert entry["normalized_data"]["actual_net_cash"] == "80.0000"
        assert entry["normalized_data"]["match_basis"] == "explicit_entitlement_id"
        assert entry["raw_data"]["futu_cashflow_ids"] == "910001|910002"

        applied = client.post(
            f"/api/v1/broker-statement-imports/{created.json()['id']}/apply",
            headers=headers(owner),
            json={
                "expected_review_version": 0,
                "reason": "已核对富途 OpenD 原始资金流水 ID、税前股息和预扣税。",
            },
        )
        assert applied.status_code == 200, applied.text
        with session_local() as db:
            entitlement = db.get(CorporateActionEntitlement, entitlement_id)
            settlement = db.scalar(
                select(CorporateActionBrokerSettlement).where(
                    CorporateActionBrokerSettlement.entitlement_id == entitlement_id
                )
            )
            assert entitlement is not None
            assert settlement is not None
            assert entitlement.status == "settled"
            assert settlement.match_status == "matched"
            assert settlement.broker_type == "futu"
            assert settlement.actual_net_cash == Decimal("80.0000")


def test_statement_import_template_requires_authentication() -> None:
    with build_api_client() as (client, _):
        anonymous = client.get("/api/v1/broker-statement-imports/template")
        assert anonymous.status_code == 401
        owner = register(client, "statement-template@example.com")
        response = client.get(
            "/api/v1/broker-statement-imports/template",
            headers=headers(owner),
        )
        assert response.status_code == 200
        assert response.json()["source_format"] == (
            "wealthquant-broker-history-csv-v1"
        )
        assert "record_type,record_date,currency" in response.json()["csv_content"]


def test_generic_statement_endpoint_cannot_claim_ibkr_adapter_source() -> None:
    with build_api_client() as (client, _):
        owner = register(client, "statement-source-format@example.com")
        response = client.post(
            "/api/v1/broker-statement-imports",
            headers=headers(owner),
            json={
                "portfolio_id": "portfolio-placeholder",
                "account_id": "account-placeholder",
                "broker_type": "ibkr",
                "source_format": "ibkr-flex-corporate-actions-v1",
                "source_file_name": "伪装 Flex.csv",
                "csv_content": "record_type,record_date,currency\n",
                "idempotency_key": "statement-source-format",
            },
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"][-1] == "source_format"


def test_viewer_cannot_create_statement_import() -> None:
    with build_api_client() as (client, session_local):
        register(client, "statement-admin@example.com")
        viewer_email = "statement-viewer@example.com"
        viewer = register(client, viewer_email)
        portfolio_id, account_id, first_date, second_date = _seed_statement_case(
            client,
            session_local,
            viewer,
            email=viewer_email,
        )

        response = client.post(
            "/api/v1/broker-statement-imports",
            headers=headers(viewer),
            json={
                "portfolio_id": portfolio_id,
                "account_id": account_id,
                "broker_type": "fixture-broker",
                "source_file_name": "只读角色账单.csv",
                "csv_content": _valid_csv(first_date, second_date),
                "idempotency_key": "statement-import-viewer",
            },
        )

        assert response.status_code == 403
        assert response.json()["detail"] == (
            "当前角色没有导入或处置历史券商账单的权限。"
        )
