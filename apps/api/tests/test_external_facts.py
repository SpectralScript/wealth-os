"""离线真实账单、重复确认、费用与公司行动差异、冲销。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.external_facts import router
from app.api.v1.portfolios import router as portfolio_router
from app.db.session import get_db
from app.models import (
    Account,
    CashMovement,
    CorporateAction,
    CorporateActionEntitlement,
    Exchange,
    Instrument,
    InstrumentIdentifier,
    Market,
    Order,
    PositionLot,
    Role,
    Trade,
    User,
)
from app.models.external_fact import ExternalFactImport, ExternalLedgerPosting
from app.schemas.broker_statement import BrokerStatementImportCreate
from app.services.broker_statement_imports import (
    BrokerStatementImportError,
    apply_broker_statement_import,
    create_broker_statement_import,
)
from tests.managed_data_fixtures import seed_managed_source

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/external-facts"
FILE = (
    Path(__file__).parent / "fixtures/wealth_os/representative_portfolio/statements/account-cny.csv"
)
CSV = FILE.read_text()
OPEN = "2026-01-02"
OPENING = {
    "expected_version": 0,
    "effective_on": OPEN,
    "cash_balance": "100000",
    "available_cash": "100000",
    "source_reference": "合成账本期初",
    "reason": "核对样本首日余额、数量及两个原始批次。",
    "holdings": [
        {
            "market": "CN",
            "symbol": symbol,
            "quantity": quantity,
            "available_quantity": quantity,
            "reference_price": price,
            "lots": [{"opened_on": OPEN, "quantity": quantity, "cost_basis": basis}],
        }
        for symbol, quantity, price, basis in (
            ("SAMPLE-CN-STOCK", "10", "1500", "14500"),
            ("SAMPLE-CN-ETF", "1000", "4", "3800"),
        )
    ],
}
DECIDE = {
    "expected_version": 0,
    "reason": "已查阅合成账单凭据，确认实际原币金额。",
    "acknowledge_differences": True,
}
TIME = datetime(2025, 12, 31, 8, tzinfo=UTC)


def seed_instruments(db: Session) -> str:
    market = Market(code="CN", name="合成市场", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(market=market, code="SYN", name="合成交易所")
    for symbol in ("SAMPLE-CN-STOCK", "SAMPLE-CN-ETF"):
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol=symbol,
            name=symbol,
            instrument_type="stock",
            listing_status="active",
            lot_size=1,
            tick_size="0.01",
        )
        db.add(
            InstrumentIdentifier(
                instrument=instrument,
                identifier_type="ticker",
                value=symbol,
                provider_code="synthetic",
                valid_from=TIME.date(),
                known_at=TIME,
                ingested_at=TIME,
            )
        )
    db.flush()
    return instrument.id


def seed_entitlement(db: Session, owner: str, portfolio: str, account: str, etf: str) -> None:
    action = CorporateAction(
        instrument_id=etf,
        action_type="cash_dividend",
        provider_code="synthetic",
        source_event_id="synthetic-dividend",
        source_hash="a" * 64,
        ex_date=date(2026, 1, 3),
        payable_date=date(2026, 1, 5),
        effective_at=TIME,
        known_at=TIME,
        ingested_at=TIME,
        status="active",
    )
    db.add(
        CorporateActionEntitlement(
            id="entitlement-cn-etf-div-001",
            user_id=owner,
            portfolio_id=portfolio,
            account_id=account,
            corporate_action=action,
            instrument_id=etf,
            provider_code="synthetic",
            source_event_id="synthetic-dividend",
            source_hash="a" * 64,
            action_type=action.action_type,
            record_date=date(2026, 1, 2),
            ex_date=action.ex_date,
            payable_date=action.payable_date,
            currency="CNY",
            execution_mode="broker_expected",
            status="awaiting_broker",
            quantity_basis=Decimal("1000"),
            gross_cash_amount=Decimal("100"),
            estimated_tax_amount=Decimal("19"),
            net_cash_amount=Decimal("81"),
            share_quantity=Decimal(0),
            price_adjustment_policy="synthetic",
            input_hash="b" * 64,
        )
    )


@pytest.fixture
def context(database):
    test_app = FastAPI()
    for configured in (router, portfolio_router):
        test_app.include_router(configured, prefix="/api/v1")
    actor = User(id="alice", is_active=True, roles=[Role(code="admin")])
    test_app.dependency_overrides[get_current_user] = lambda: actor

    def session():
        with Session(database, autoflush=False) as db:
            yield db

    test_app.dependency_overrides[get_db] = session
    with Session(database) as db, db.begin():
        seed_managed_source(db, "broker_statement_file")
        etf = seed_instruments(db)
    with TestClient(test_app) as client:
        created = client.post(
            "/api/v1/portfolios/actual",
            json={
                "name": "离线对账",
                "base_currency": "CNY",
                "account": {"name": "原币实际账户", "currency": "CNY"},
            },
        )
        assert created.status_code == 201, created.json()
        portfolio = created.json()["portfolio"]["id"]
        account = created.json()["account"]["id"]
        opening_path = f"/api/v1/portfolios/{portfolio}/actual-accounts/{account}/opening-facts"
        opened = client.post(opening_path, headers={"Idempotency-Key": "open"}, json=OPENING)
        assert opened.status_code == 201, opened.json()
        with Session(database) as db, db.begin():
            seed_entitlement(db, "alice", portfolio, account, etf)
        yield client, actor, {"portfolio_id": portfolio, "account_id": account}, opening_path


def upload(context, source=CSV, key="primary"):
    client, _, selector, _ = context
    response = client.post(
        PATH,
        headers={"Idempotency-Key": key},
        json={
            **selector,
            "source_file_name": FILE.name,
            "csv_content": source,
        },
    )
    assert response.status_code == 201, response.json()
    return response.json()


def action(context, batch, mode, data):
    client, _, selector, _ = context
    return client.put(f"{PATH}/{batch}/{mode}", params=selector, json=data)


def test_手工成交费用股息和出入金共用真实账本并可冲销(database, context):
    client, actor, scope, _ = context
    security = {"market": "CN", "symbol": "SAMPLE-CN-STOCK"}
    trade = {"kind": "trade", "traded_at": "2026-01-05T10:00:00+08:00", **security}
    command = {
        **scope,
        "record_date": "2026-01-05",
        "cash_balance": "98500",
        "available_cash": "98400",
        "entries": [
            {
                **trade,
                "external_id": "buy-a",
                "side": "buy",
                "quantity": "2",
                "price": "1500",
                "commission": "5",
                "available_quantity": "10",
            },
            {
                **trade,
                "traded_at": "2026-01-05T14:00:00+08:00",
                "external_id": "sell-b",
                "side": "sell",
                "quantity": "1",
                "price": "1550",
                "tax": "3",
                "other_fee": "2",
                "available_quantity": "9",
            },
            {
                "kind": "dividend",
                "external_id": "div-c",
                **security,
                "gross_cash_amount": "40",
                "tax": "5",
            },
            {
                "kind": "cash_flow",
                "external_id": "out-d",
                "cash_flow_type": "withdrawal",
                "occurred_at": "2026-01-05T16:00:00+08:00",
                "amount": "75",
            },
        ],
    }

    def manual(payload, key):
        return client.post(f"{PATH}/manual", headers={"Idempotency-Key": key}, json=payload)

    wrong = manual({**command, "cash_balance": "98499"}, "wrong").json()
    assert wrong["status"] == "blocked"
    assert "manual_cash_mismatch" in {row["code"] for row in wrong["findings"]}
    response = manual(command, "manual")
    assert response.status_code == 201, response.json()
    batch = response.json()
    assert batch["source_kind"] == "manual" and batch["status"] == "review"
    assert batch["warning_count"] == 1
    assert manual(command, "retry").json()["id"] == batch["id"]
    assert (
        action(
            context, batch["id"], "confirmation", {**DECIDE, "acknowledge_differences": False}
        ).status_code
        == 409
    )
    confirmed = action(context, batch["id"], "confirmation", DECIDE)
    assert confirmed.status_code == 200, confirmed.json()
    assert Decimal(confirmed.json()["postings"][0]["cash_delta"]) == -1500
    with Session(database) as db:
        book = db.get(Account, scope["account_id"])
        assert (book.cash_balance, book.available_cash) == (Decimal("98500"), Decimal("98400"))
        position = next(row for row in book.positions if row.symbol == security["symbol"])
        assert (position.quantity, position.available_quantity, position.average_cost) == (
            11,
            9,
            Decimal("1459.5455"),
        )
        assert db.scalar(select(func.count()).select_from(Order)) == 0
        assert db.scalar(select(func.count()).select_from(Trade)) == 0
    actor.id = "bob"
    assert manual(command, "other-user").status_code == 404
    actor.id = "alice"
    assert manual({**command, "cash_balance": "98000"}, "same-date").json()["status"] == "blocked"
    reversed_batch = action(context, batch["id"], "reversal", {**DECIDE, "expected_version": 1})
    assert reversed_batch.status_code == 200, reversed_batch.json()
    assert reversed_batch.json()["status"] == "reversed"
    with Session(database) as db:
        assert db.get(Account, scope["account_id"]).cash_balance == 100000


def test_同一真实账单仅确认一次且可冲销到原成本批次(context, database):
    parsed = upload(context)
    bid = parsed["id"]
    assert parsed["status"] == "review", parsed["findings"]
    assert parsed["baseline_kind"] == "opening"
    assert {f["code"] for f in parsed["findings"]} == {"corporate_action_difference"}
    assert upload(context, key="another") == parsed
    assert (
        action(
            context, bid, "confirmation", {**DECIDE, "acknowledge_differences": False}
        ).status_code
        == 409
    )
    change = action(context, bid, "confirmation", DECIDE)
    assert change.status_code == 200, change.json()
    confirmed = change.json()
    assert (
        confirmed["status"] == "confirmed"
        and confirmed["postings"][0]["cash_delta"] == "17455.0000"
    )
    assert confirmed["postings"][0]["allocations"][1]["cost_basis"] == "380.0000"
    assert action(context, bid, "confirmation", DECIDE).json() == confirmed
    reversed_action = action(
        context,
        bid,
        "reversal",
        {
            "expected_version": 1,
            "reason": "合成样本确认后登记冲销，恢复原账本。",
        },
    )
    assert reversed_action.status_code == 200, reversed_action.json()
    result = reversed_action.json()
    assert result["status"] == "reversed" and result["postings"][1]["cash_delta"] == "-17455.0000"
    assert result["postings"][1]["reverses_id"] == confirmed["postings"][0]["id"]
    assert upload(context, key="try-again")["status"] == "reversed"
    assert action(context, bid, "confirmation", DECIDE).status_code == 409
    with Session(database) as db:
        raw = db.get(ExternalFactImport, bid)
        assert raw.source_text == CSV
        posting_records = list(
            db.scalars(select(ExternalLedgerPosting).order_by(ExternalLedgerPosting.recorded_at))
        )
        assert len(posting_records) == 2 and posting_records[0].before == posting_records[1].after
        assert db.get(Account, context[2]["account_id"]).cash_balance == Decimal("100000")
        lots = sorted(db.scalars(select(PositionLot)).all(), key=lambda lot: lot.remaining_quantity)
        assert [(row.remaining_quantity, row.remaining_cost_basis) for row in lots] == [
            (Decimal("0"), Decimal("0")),
            (Decimal("10"), Decimal("14500")),
            (Decimal("1000"), Decimal("3800")),
        ]
        assert lots[0].original_cost_basis == Decimal("3025") and lots[0].status == "reversed"
        assert db.scalar(select(func.count()).select_from(CashMovement)) == 3
        for model in (Order, Trade):
            assert db.scalar(select(func.count()).select_from(model)) == 0


def test_未知证券可重核同一账单且费用错误可重导(context, database):
    wrong = CSV.replace("SAMPLE-CN-STOCK", "MISSING-CODE")
    blocked = upload(context, wrong)
    assert blocked["status"] == "blocked"
    assert any(f["code"] == "instrument_not_found" for f in blocked["findings"])
    assert action(context, blocked["id"], "confirmation", DECIDE).status_code == 409
    with Session(database) as db, db.begin():
        known = db.scalar(select(Instrument.id).where(Instrument.symbol == "SAMPLE-CN-STOCK"))
        db.add(
            InstrumentIdentifier(
                instrument_id=known,
                identifier_type="ticker",
                value="MISSING-CODE",
                provider_code="synthetic",
                valid_from=TIME.date(),
                known_at=TIME,
                ingested_at=TIME,
            )
        )
    fixed = action(context, blocked["id"], "recheck", {"expected_version": 0})
    assert fixed.status_code == 200 and fixed.json()["status"] == "review"
    assert fixed.json()["source_sha256"] == blocked["source_sha256"]
    fee_error = upload(context, CSV.replace("1510,,,,5,0,0", "1510,,,,50,0,0"), "bad-fee")
    assert fee_error["status"] == "blocked"
    assert any(f["code"] == "daily_cash_reconciliation_failed" for f in fee_error["findings"])
    assert upload(context, key="fee-recovered")["status"] == "review"


def test_基线变化拒绝旧复核且同账户重复事件不入账(context):
    client, _, _, opening = context
    result = upload(context)
    change = {**OPENING, "expected_version": 1, "source_reference": "新凭据"}
    assert (
        client.post(opening, headers={"Idempotency-Key": "new-source"}, json=change).status_code
        == 201
    )
    assert action(context, result["id"], "confirmation", DECIDE).status_code == 409
    new = action(context, result["id"], "recheck", {"expected_version": 0}).json()
    assert new["status"] == "review" and new["baseline_id"] != result["baseline_id"]
    assert (
        action(context, result["id"], "confirmation", {**DECIDE, "expected_version": 1}).status_code
        == 200
    )
    duplicate = upload(context, CSV + "\n", "rewrapped")
    assert duplicate["status"] == "blocked"
    assert any(f["code"] == "event_duplicate" for f in duplicate["findings"])


def test_只读和跨账号隔离且旧历史导入不能写真实账户(context, database):
    client, actor, selector, _ = context
    batch = upload(context)
    actor.roles = [Role(code="viewer")]
    assert action(context, batch["id"], "confirmation", DECIDE).status_code == 403
    actor.id = "bob"
    actor.roles = [Role(code="trader")]
    assert client.get(PATH + "/" + batch["id"], params=selector).status_code == 404
    with Session(database) as db:
        legacy = create_broker_statement_import(
            db,
            user_id="alice",
            payload=BrokerStatementImportCreate(
                **selector,
                source_file_name=FILE.name,
                csv_content=CSV,
                idempotency_key="legacy-proof",
                broker_type="offline",
                environment="development",
            ),
        )
        with pytest.raises(BrokerStatementImportError, match="真实账本账户"):
            apply_broker_statement_import(
                db,
                user_id="alice",
                statement_import_id=legacy.id,
                expected_review_version=0,
                reason="不会触发任何正式入账。",
            )


def test_并发批次确认只产生一份回执且冲销检查账本变化(context, database):
    batch = upload(context)
    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(
            workers.map(
                lambda reason: action(
                    context, batch["id"], "confirmation", {**DECIDE, "reason": reason}
                ),
                ("合成样本复核理由甲。", "合成样本复核理由乙。"),
            )
        )
    assert sorted(response.status_code for response in responses) == [200, 409]
    with Session(database) as db, db.begin():
        assert db.scalar(select(func.count()).select_from(ExternalLedgerPosting)) == 1
        db.get(Account, context[2]["account_id"]).available_cash = Decimal("1")
    response = action(
        context,
        batch["id"],
        "reversal",
        {"expected_version": 1, "reason": "校验拒绝越过后续修改。"},
    )
    assert response.status_code == 409


def test_写入后发生故障回滚账本与确认状态(context, database, monkeypatch):
    from app.application.external_facts import project_ledger

    def fail_after_stage(*args, **kwargs):
        project_ledger(*args, **kwargs)
        raise ValueError("合成事务故障")

    batch = upload(context)
    with monkeypatch.context() as patched:
        patched.setattr("app.application.external_facts.project_ledger", fail_after_stage)
        assert action(context, batch["id"], "confirmation", DECIDE).status_code == 422
    with Session(database) as db:
        assert db.get(Account, context[2]["account_id"]).cash_balance == Decimal("100000")
        assert db.get(ExternalFactImport, batch["id"]).status == "review"
        assert db.scalar(select(func.count()).select_from(ExternalLedgerPosting)) == 0
    assert action(context, batch["id"], "confirmation", DECIDE).status_code == 200
