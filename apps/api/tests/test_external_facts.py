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


def assert_live_reversal(client, path, scope, read, before, after):
    """冲销补录后，后续真实成交、逐日账本及计划应恢复到补录前的结果。"""
    response = client.put(
        path + "/" + after["actual"]["batch"] + "/reversal",
        params=scope,
        json={**DECIDE, "expected_version": 1},
    )
    assert response.status_code == 200, response.text
    restored = read()
    assert not restored["error"], restored["error"]
    assert restored["actual"]["trades_by_day"] == before["actual"]["trades_by_day"]
    for row, original in zip(restored["days"], before["days"], strict=True):
        for key in ("day", "cash", "equity", "positions", "signals", "ddr", "allocation"):
            assert row.get(key) == original.get(key), (row["day"], key)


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
                "transfer_fee": "0.02",
                "other_fee": "1.98",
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
    sale = next(
        r["normalized_data"]
        for r in batch["rows"]
        if r["normalized_data"].get("external_id") == "sell-b"
    )
    assert sale["transfer_fee"] == "0.0200" and sale["other_fee"] == "1.9800"
    assert sale["fee"] == "5.0000" and sale["net_cash_effect"] == "1545.0000"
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


def test_方法归属按扣费净额分配且冲销自动移除(context):
    client, _, _, path = context
    url = path.replace("opening-facts", "methods")
    batch = upload(context)
    assert action(context, batch["id"], "confirmation", DECIDE).status_code == 200
    view = client.get(url).json()
    assert Decimal(view["totals"][2]["realized"]) == 100
    assert Decimal(view["totals"][2]["cost"]) == 14500 + 3025 + 3420
    command = dict(
        version=0,
        basis=view["basis"],
        manual="100",
        quant="500",
        reason="核对股票和基金归属",
        assignments={
            item["id"]: "manual" if item["kind"] == "dividend" else "quant"
            for item in view["items"]
        },
    )
    saved = client.post(url, json=command, headers={"Idempotency-Key": "allocation"}).json()
    assert [Decimal(t["realized"]) for t in saved["totals"]] == [80, 20, 0]
    assert (
        action(
            context, batch["id"], "reversal", {"expected_version": 1, "reason": "核对冲销"}
        ).status_code
        == 200
    )
    latest = client.get(url).json()
    assert latest["changed"] and len(latest["items"]) == 2
    assert [Decimal(t["cash"]) for t in latest["totals"]] == [0, 0, 100000]
    assert all(Decimal(t["realized"]) == 0 for t in latest["totals"])
    assert client.get(url + "?version=1").json() == saved


def test_融资合约部分还本展期与结清(context):
    client, _, scope, _ = context

    def submit(key, baseline, debt, paid, status="active", end="2026-07-03"):
        cash = str(100000 + debt)
        loan = dict(
            contract_id="L1",
            symbol="600000",
            opened="2026-01-03",
            maturity=end,
            principal=str(debt),
            status=status,
        )
        command = dict(
            **scope,
            record_date="2026-01-03",
            cash_balance=cash,
            available_cash=cash,
            entries=[],
            broker=dict(
                baseline=baseline,
                debt=str(debt),
                credit="5000",
                sellable={},
                contracts=[loan] if debt else [],
                borrowed="0" if baseline else "1000",
                repaid=str(paid),
            ),
        )
        result = client.post(
            PATH + "/manual", headers={"Idempotency-Key": key}, json=command
        ).json()
        if key.startswith("bad"):
            assert result.get("status") == "blocked", result
            return
        assert result.get("status") == "review", result
        response = action(context, result["id"], "confirmation", DECIDE)
        assert response.status_code == 200, response.text
        return result["id"]

    first = submit("first", None, 1000, 0)
    second = submit("second", first, 700, 300, "pending")
    submit("badextend", second, 700, 0, "pending", "2026-11-03")
    submit("badclear", second, 0, 0)
    extended = submit("extend", second, 700, 0, "extended", "2026-11-03")
    submit("clear", extended, 0, 700)


def test_同证券补录更正按实际成交时间重建成本并可冲销(database, context):
    client, _, scope, _ = context

    def record(key, baseline, day, side, qty, price, cash, ref=None):
        trade = dict(
            kind="trade",
            market="CN",
            symbol="SAMPLE-CN-STOCK",
            side=side,
            external_id="first" if ref else key,
            transfer_fee="0.03" if ref else "0",
            traded_at=day + "T10:00:00+08:00",
            quantity=str(qty),
            price=str(price),
        )
        command = dict(
            **scope,
            record_date=day,
            entries=[trade],
            cash_balance=str(cash),
            available_cash=str(cash),
            replaces_trade=ref,
            broker=dict(baseline=baseline, debt="0", credit="0", sellable={}),
        )
        result = client.post(
            PATH + "/manual", headers={"Idempotency-Key": key}, json=command
        ).json()
        if key.startswith("bad"):
            assert result["status"] == "blocked", result
            return
        assert result.get("status") == "review", result
        response = action(context, result["id"], "confirmation", DECIDE)
        assert response.status_code == 200, response.text
        return result["id"]

    first = record("first", None, "2026-01-05", "buy", 2, 1300, 97400)
    record("bad-t1", first, "2026-01-05", "sell", 11, 1500, 113900)
    second = record("second", first, "2026-01-06", "sell", 11, 1500, 113900)
    third = record("third", second, "2026-01-04", "buy", 1, 1200, 112700)

    def check(qty, cost):
        view = client.get(context[3].replace("opening-facts", "methods")).json()
        assert Decimal(view["totals"][2]["realized"]) == 800
        with Session(database) as db:
            account = db.get(Account, scope["account_id"])
            position = next(p for p in account.positions if p.symbol == "SAMPLE-CN-STOCK")
            assert (position.quantity, position.average_cost) == (qty, cost)
            return str(first) + ":" + str(db.get(ExternalFactImport, first).rows[0]["row_number"])

    ref = check(2, 1300)
    record("bad-time", third, "2026-01-03", "sell", 11, 1500, 131800, ref)
    fourth = record("fix", third, "2026-01-05", "buy", 3, 1400, "111099.97", ref)
    check(3, Decimal("1400.01"))
    from datetime import date

    from app.services.strategy_runtime.journal import affected_day, daily_books

    with Session(database) as db:
        days = [date(2026, 1, i) for i in (4, 5, 6)]
        account = scope["account_id"]
        assert affected_day(db, account, None) == days[0]
        timeline = daily_books(db, account, {"trades_by_day": {}, "report_days": []}, days)
        assert [timeline[d]["balance"] for d in days] == [98800, 94599.97, 111099.97]
        holdings = [
            next(p for p in timeline[d]["positions"] if p["symbol"] == "SAMPLE-CN-STOCK")
            for d in days
        ]
        assert [p["qty"] for p in holdings] == [11, 14, 3]
        assert [p["available"] for p in holdings] == [10, 11, 3]
        assert [p["next_available"] for p in holdings] == [11, 14, 3]
        assert holdings[-1]["cost"] == 1400.01
    record("bad-stale", fourth, "2026-01-05", "buy", 3, 1400, "111099.97", ref)
    assert action(context, fourth, "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    check(2, 1300)


def test_补录资金可沿用之后已确认的合约但不可提前新建(context):
    client, _, scope, _ = context
    loan = dict(
        contract_id="L1",
        symbol="600000",
        opened="2026-01-06",
        maturity="2026-07-06",
        principal="1000",
        status="active",
    )

    def submit(key, day, balance, broker, entries):
        command = dict(
            **scope,
            record_date=day,
            cash_balance=balance,
            available_cash=balance,
            entries=entries,
            broker=broker,
        )
        return client.post(PATH + "/manual", headers={"Idempotency-Key": key}, json=command).json()

    broker = dict(baseline=None, debt="1000", credit="5000", sellable={}, contracts=[loan])
    first = submit("loan", "2026-01-06", "101000", dict(broker, borrowed="1000"), [])
    assert first["status"] == "review"
    assert action(context, first["id"], "confirmation", DECIDE).status_code == 200
    broker.update(baseline=first["id"])
    flow = dict(
        kind="cash_flow",
        external_id="cash",
        cash_flow_type="deposit",
        occurred_at="2026-01-05T10:00:00+08:00",
        amount="500",
    )
    bad = dict(broker, contracts=[dict(loan, contract_id="L2")])
    assert submit("future", "2026-01-05", "101500", bad, [flow])["status"] == "blocked"
    late = submit("late", "2026-01-05", "101500", broker, [flow])
    assert late["status"] == "review", late
    assert action(context, late["id"], "confirmation", DECIDE).status_code == 200


def test_现金差额须逐分核对并确认且影响当日及后续账本(database, context):
    from datetime import date

    from app.services.strategy_runtime.journal import daily_books

    client, _, scope, _ = context
    command = dict(
        **scope,
        record_date="2026-01-05",
        cash_balance="98994.98",
        available_cash="98894.98",
        entries=[
            dict(
                kind="trade",
                market="CN",
                symbol="SAMPLE-CN-STOCK",
                external_id="adjusted",
                traded_at="2026-01-05T10:00:00+08:00",
                side="buy",
                quantity=1,
                price=1000,
                commission=5,
            )
        ],
        broker=dict(
            baseline=None,
            credit="4000",
            debt="0",
            cash_adjustment="-0.01",
            adjustment_reason="交割差额",
            sellable={},
        ),
    )

    def submit(key):
        return client.post(PATH + "/manual", headers={"Idempotency-Key": key}, json=command)

    assert submit("wrong-diff").json()["status"] == "blocked"
    command["broker"]["cash_adjustment"] = "-0.02"
    batch = submit("review-diff").json()
    assert batch["status"] == "review", batch
    assert "cash_adjustment" in {r["code"] for r in batch["findings"]}
    assert (
        action(
            context, batch["id"], "confirmation", {**DECIDE, "acknowledge_differences": False}
        ).status_code
        != 200
    )
    confirmed = action(context, batch["id"], "confirmation", DECIDE)
    assert confirmed.status_code == 200, confirmed.text
    with Session(database) as db:
        days = [date(2026, 1, i) for i in (5, 6)]
        books = daily_books(db, scope["account_id"], {"trades_by_day": {}, "report_days": []}, days)
        for day in days:
            assert books[day]["balance"] == 98994.98
            assert books[day]["cash"] == 98894.98
    view = client.get(context[3].replace("opening-facts", "methods")).json()
    assert Decimal(
        next(v["realized"] for v in view["items"] if v["kind"] == "adjustment")
    ) == Decimal("-0.02")
    assert (
        action(context, batch["id"], "reversal", {**DECIDE, "expected_version": 1}).status_code
        == 200
    )


def test_融资买入和卖券还款逐笔更正保留后续真实成交(database, context):
    from app.services.strategy_runtime.journal import daily_books

    client, _, scope, _ = context
    batch = None

    def post(key, day, side, qty, price, loan, cash, debt, ref=None):
        nonlocal batch
        stamp = f"2026-01-{day:02d}"
        trade = dict(
            kind="trade",
            market="CN",
            symbol="SAMPLE-CN-STOCK",
            side=side,
            external_id=key.split("-")[0],
            traded_at=stamp + "T10:00:00+08:00",
            quantity=str(qty),
            price=str(price),
            financing_amount=str(loan),
        )
        broker = dict(
            baseline=batch,
            debt=str(debt),
            credit=str(50000 - debt),
            sellable={},
            borrowed=str(loan if side == "buy" else 0),
            repaid=str(loan if side == "sell" else 0),
        )
        if not ref:
            broker.update(
                contracts=[
                    dict(
                        contract_id="L1",
                        symbol="600000",
                        opened="2026-01-05",
                        maturity="2026-07-05",
                        principal=str(debt),
                        status="active",
                    )
                ]
            )
        command = dict(
            **scope,
            record_date=stamp,
            entries=[trade],
            cash_balance=str(cash),
            available_cash=str(cash),
            replaces_trade=ref,
            broker=broker,
        )
        resp = client.post(PATH + "/manual", headers={"Idempotency-Key": key}, json=command)
        result = resp.json()
        if "bad" in key:
            assert result.get("status") == "blocked", result
            return
        assert result.get("status") == "review", result
        response = action(context, result["id"], "confirmation", DECIDE)
        assert response.status_code == 200, response.text
        batch = result["id"]
        return batch + ":" + str(result["rows"][0]["row_number"])

    buy = post("buy", 5, "buy", 10, 1000, 10000, 100000, 10000)
    sell = post("sell", 6, "sell", 4, 1200, 4000, 100800, 6000)
    later = post("later", 7, "buy", 1, 900, 0, 99900, 6000)
    with Session(database) as db:
        original = db.get(ExternalFactImport, later.split(":")[0]).rows
    post("buy-bad", 5, "buy", 3, 1000, 3000, 99900, 0, buy)
    reduced = post("buy-reduce", 5, "buy", 9, 1000, 9000, 99900, 5000, buy)
    revised = post("buy-fix", 5, "buy", 12, 1000, 12000, 99900, 8000, reduced)
    post("sell-fix", 6, "sell", 4, 1200, 3000, 100900, 9000, sell)
    post("buy-again", 5, "buy", 11, 1000, 11000, 100900, 8000, revised)
    with Session(database) as db:
        assert db.get(ExternalFactImport, later.split(":")[0]).rows == original
        days = [date(2026, 1, i) for i in (5, 6, 7)]
        books = daily_books(db, scope["account_id"], {"trades_by_day": {}, "report_days": []}, days)
        assert [books[d]["balance"] for d in days] == [100000, 101800, 100900]
        assert [books[d]["debt"] for d in days] == [11000, 8000.11, 8000.33]
        assert [books[d]["credit"] for d in days] == [39000, 42000, 42000]
        assert [
            next(p["qty"] for p in books[d]["positions"] if p["symbol"] == "SAMPLE-CN-STOCK")
            for d in days
        ] == [21, 17, 18]
        assert [Decimal(books[d]["broker"]["contracts"][0]["principal"]) for d in days] == [
            11000,
            8000,
            8000,
        ]


def test_融资日期提前到首次对账前只恢复本金不提前授信(database, context):
    from app.services.strategy_runtime.journal import daily_books

    client, _, scope, _ = context
    baseline = ref = None
    for day in ("2026-01-06", "2026-01-05"):
        trade = dict(
            kind="trade",
            market="CN",
            symbol="SAMPLE-CN-STOCK",
            side="buy",
            external_id="loan-1",
            traded_at=day + "T10:00:00+08:00",
            quantity="10",
            price="1000",
            financing_amount="10000",
        )
        command = dict(
            **scope,
            record_date=day,
            entries=[trade],
            cash_balance="100000",
            available_cash="100000",
            replaces_trade=ref,
            broker=dict(
                baseline=baseline, borrowed="10000", debt="10000", credit="9000", sellable={}
            ),
        )
        result = client.post(
            PATH + "/manual", headers={"Idempotency-Key": day}, json=command
        ).json()
        assert result.get("status") == "review", result
        baseline = result["id"]
        assert action(context, baseline, "confirmation", DECIDE).status_code == 200
        ref = baseline + ":" + str(result["rows"][0]["row_number"])
    with Session(database) as db:
        days = [date(2026, 1, i) for i in (5, 6)]
        books = daily_books(db, scope["account_id"], {"trades_by_day": {}, "report_days": []}, days)
        assert [books[d]["balance"] for d in days] == [100000, 100000]
        assert [books[d]["debt"] for d in days] == [10000, 10001.10]
        assert [books[d]["credit"] for d in days] == [0, 9000]
        assert not books[days[0]]["broker"]["current"]
