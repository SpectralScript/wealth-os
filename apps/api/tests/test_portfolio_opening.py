"""真实组合期初、修正与模拟路径隔离。"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.orders import router as orders_router
from app.api.v1.portfolios import router as portfolios_router
from app.api.v1.rebalance import router as rebalance_router
from app.db.session import get_db
from app.models import (
    Account,
    AuditLog,
    CashMovement,
    Exchange,
    Instrument,
    Market,
    Order,
    OrderPlan,
    PositionLot,
    Role,
    Trade,
    User,
)
from app.models.portfolio_opening import PortfolioOpeningFact
from app.services.orders import OrderApprovalError, submit_order_plan
from app.services.portfolio import record_cash_movement

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/portfolios"
INITIAL = {
    "expected_version": 0,
    "effective_on": "2026-01-05",
    "cash_balance": "117455.0000",
    "available_cash": "110000.0000",
    "source_reference": "SAMPLE-OPENING-001",
    "reason": "已核对合成期初凭据与批次。",
    "holdings": [
        {
            "market": "CN",
            "symbol": "SAMPLE-CN-STOCK",
            "quantity": "12",
            "available_quantity": "10",
            "reference_price": "1520",
            "lots": [
                {"opened_on": "2025-06-18", "quantity": "10", "cost_basis": "14500"},
                {"opened_on": "2026-01-05", "quantity": "2", "cost_basis": "3025"},
            ],
        }
    ],
}
CREATE = {
    "name": "账本验收",
    "base_currency": "CNY",
    "account": {"name": "核心账户", "currency": "CNY"},
}


@pytest.fixture
def actual(database):
    app = FastAPI()
    for router in (portfolios_router, orders_router, rebalance_router):
        app.include_router(router, prefix="/api/v1")
    actor = User(id="alice", is_active=True, roles=[Role(code="admin")])
    app.dependency_overrides[get_current_user] = lambda: actor

    def session():
        with Session(database, autoflush=False) as db:
            yield db

    app.dependency_overrides[get_db] = session
    with Session(database) as db, db.begin():
        for code, currency in (("CN", "CNY"), ("HK", "HKD")):
            market = Market(code=code, name=code, currency=currency, timezone="Asia/Shanghai")
            exchange = Exchange(market=market, code=f"{code}EX", name="合成交易所")
            db.add(
                Instrument(
                    market=market,
                    exchange=exchange,
                    symbol=f"SAMPLE-{code}-STOCK",
                    name="合成证券",
                    instrument_type="stock",
                    lot_size=1,
                    tick_size="0.01",
                    listing_status="active",
                )
            )
    with TestClient(app) as client:
        created = client.post(PATH + "/actual", json=CREATE)
        assert created.status_code == 201, created.json()
        p = created.json()["portfolio"]["id"]
        a = created.json()["account"]["id"]
        yield client, actor, p, a, f"{PATH}/{p}/actual-accounts/{a}/opening-facts"


def post(client, path, key, payload):
    return client.post(path, headers={"Idempotency-Key": key}, json=payload)


def test_期初与修正保留版本和批次及现金增量(actual, database):
    client, _, portfolio, account, path = actual
    assert client.get(path).json() == {"items": [], "next_before": None}
    first = post(client, path, "first", INITIAL)
    assert first.status_code == 201, first.json()
    before = first.json()
    assert post(client, path, "first", INITIAL).json() == before
    assert post(client, path, "first", {**INITIAL, "reason": "替换同一请求"}).status_code == 409
    entries = client.get(f"{PATH}/{portfolio}/positions").json()
    assert (entries[0]["quantity"], entries[0]["available_quantity"]) == ("12.0000", "10.0000")
    assert entries[0]["market_value"] == "18240.0000"
    assert entries[0]["average_cost"] == "1460.4167"
    original_position = entries[0]["id"]
    changed = deepcopy(INITIAL)
    changed.update(
        expected_version=1,
        cash_balance="117500",
        available_cash="110012",
        reason="复核后更正余额与第二批",
    )
    holding = changed["holdings"][0]
    holding["quantity"] = "13"
    holding["lots"][1].update(quantity="3", cost_basis="4537.5")
    second = post(client, path, "second", changed)
    assert second.status_code == 201, second.json()
    after = second.json()
    assert after["previous_id"] == before["id"] and after["version"] == 2
    assert client.get(path + "/1").json() == before
    assert client.get(path + "?before=2").json()["items"] == [before]
    assert post(client, path, "stale", changed).status_code == 409
    assert client.get(f"{PATH}/{portfolio}/positions").json()[0]["id"] == original_position
    accounts = client.get(f"{PATH}/{portfolio}/actual-accounts").json()
    assert accounts[0]["cash_balance"] == "117500.0000"
    assert accounts[0]["available_cash"] == "110012.0000"
    with Session(database) as db:
        cash = db.scalars(
            select(CashMovement)
            .where(CashMovement.account_id == account)
            .order_by(CashMovement.created_at)
        ).all()
        assert [(r.reference_id, r.amount) for r in cash] == [
            (before["id"], Decimal("117455")),
            (after["id"], Decimal("45")),
        ]
        initial_lots = db.scalars(
            select(PositionLot).where(PositionLot.source_id == before["id"])
        ).all()
        assert {x.original_cost_basis for x in initial_lots} == {Decimal("14500"), Decimal("3025")}
        assert all(
            lot.status == "superseded" and lot.remaining_quantity == 0 for lot in initial_lots
        )
        assert db.scalar(select(func.count()).select_from(PortfolioOpeningFact)) == 2
        actions = db.scalars(select(AuditLog.action)).all()
        assert (
            actions.count("portfolio.opening_confirmed")
            == actions.count("portfolio.opening_corrected")
            == 1
        )


def test_校验失败时整个登记保持未确认(actual, database):
    client, _, _, account, path = actual
    failed = deepcopy(INITIAL)
    holding = deepcopy(failed["holdings"][0])
    holding["symbol"] = "MISSING"
    failed["holdings"].append(holding)
    assert post(client, path, "fault", failed).status_code == 422
    failed["holdings"][1].update(market="HK", symbol="SAMPLE-HK-STOCK")
    assert post(client, path, "fault", failed).status_code == 422
    failed["holdings"].pop()
    failed["holdings"][0]["lots"][1]["quantity"] = "1"
    assert post(client, path, "fault", failed).status_code == 422
    assert (
        post(client, path, "future", {**INITIAL, "effective_on": "2999-01-01"}).status_code == 422
    )
    with Session(database) as db:
        assert db.get(Account, account).cash_balance == 0
        assert db.scalar(select(func.count()).select_from(CashMovement)) == 0
    assert client.get(path).json()["items"] == []
    assert post(client, path, "fault", INITIAL).status_code == 201


def test_已存在后续现金事实时拒绝覆盖(actual, database):
    client, _, _, account, path = actual
    saved = post(client, path, "v1", INITIAL).json()
    with Session(database) as db, db.begin():
        existing = db.get(Account, account)
        record_cash_movement(
            db,
            account=existing,
            movement_date=date(2026, 1, 6),
            amount=Decimal("100"),
            currency="CNY",
            movement_type="deposit",
            reference_type="external",
        )
    payload = {**INITIAL, "expected_version": 1, "reason": "尝试改写"}
    assert post(client, path, "v2", payload).status_code == 409
    assert client.get(path).json()["items"] == [saved]
    with Session(database) as db:
        assert db.get(Account, account).cash_balance == Decimal("117555")


def test_真实账户权限与账本模式隔离(actual):
    client, actor, portfolio, _, path = actual
    assert len(client.get(PATH + "/actual").json()) == 1
    more = client.post(
        f"{PATH}/{portfolio}/actual-accounts", json={"name": "外币账户", "currency": "HKD"}
    )
    assert more.status_code == 201 and more.json()["currency"] == "HKD"
    assert (
        client.post(
            f"{PATH}/{portfolio}/accounts",
            json={"name": "模拟", "currency": "CNY", "initial_cash": "1"},
        ).status_code
        == 400
    )
    simulated = client.post(PATH, json={"name": "模拟", "initial_cash": "0"}).json()["portfolio"][
        "id"
    ]
    assert (
        client.post(
            f"{PATH}/{simulated}/actual-accounts", json={"name": "尝试混入", "currency": "CNY"}
        ).status_code
        == 409
    )
    actor.roles = [Role(code="viewer")]
    assert client.get(path).status_code == 200
    assert post(client, path, "viewer", INITIAL).status_code == 403
    actor.id = "bob"
    actor.roles = [Role(code="trader")]
    assert client.get(PATH + "/actual").json() == []
    assert post(client, path, "cross", INITIAL).status_code == 404


def test_研究目标不写实仓且模拟订单不能选择真实账户(actual, database):
    client, _, portfolio, account, path = actual
    assert post(client, path, "baseline", INITIAL).status_code == 201
    position_path = f"{PATH}/{portfolio}/positions"
    before = client.get(position_path).json()
    target = client.post(
        "/api/v1/rebalance/targets",
        json={
            "portfolio_id": portfolio,
            "name": "研究目标",
            "source_type": "manual",
            "as_of": "2026-01-05",
            "cash_target_weight": "0.9",
            "positions": [{"market": "CN", "symbol": "SAMPLE-CN-STOCK", "target_weight": "0.1"}],
        },
    )
    assert target.status_code == 201, target.json()
    assert client.get(position_path).json() == before
    rejected = client.post(
        "/api/v1/orders/plans",
        json={
            "portfolio_id": portfolio,
            "planned_account_id": account,
            "source_type": "manual",
            "market": "CN",
            "symbol": "SAMPLE-CN-STOCK",
            "side": "buy",
            "order_type": "limit",
            "quantity": "1",
            "limit_price": "1",
        },
    )
    assert rejected.status_code == 400 and "真实账本账户" in rejected.json()["detail"]
    with Session(database) as db:
        draft = OrderPlan(user_id="alice", portfolio_id=portfolio, status="approved")
        with pytest.raises(OrderApprovalError, match="真实账本账户"):
            submit_order_plan(db, order_plan=draft, account_id=account, idempotency_key="actual")
        assert db.scalar(select(func.count()).select_from(Order)) == 0
        assert db.scalar(select(func.count()).select_from(Trade)) == 0


def test_并发修正仅确认一个版本(actual, database):
    client, _, _, _, path = actual
    assert post(client, path, "v1", INITIAL).status_code == 201
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(
            workers.map(
                lambda key: post(
                    client, path, key, {**INITIAL, "expected_version": 1, "reason": key}
                ),
                ("A", "B"),
            )
        )
    assert sorted(r.status_code for r in results) == [201, 409]
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(PortfolioOpeningFact)) == 2


def test_写入中途失败回滚期初和现金流水(actual, database, monkeypatch):
    client, _, _, account, path = actual

    def fail_after_cash(*args, **kwargs):
        record_cash_movement(*args, **kwargs)
        raise ValueError("合成故障")

    with monkeypatch.context() as patched:
        patched.setattr("app.application.portfolio_opening.record_cash_movement", fail_after_cash)
        assert post(client, path, "retry", INITIAL).status_code == 422
    with Session(database) as db:
        assert db.get(Account, account).cash_balance == 0
        assert db.scalar(select(func.count()).select_from(CashMovement)) == 0
        assert db.scalar(select(func.count()).select_from(PortfolioOpeningFact)) == 0
    assert post(client, path, "retry", INITIAL).status_code == 201


def test_按投资方法分配并保留历史和未分配余额(actual):
    client, actor, _, _, path = actual
    assert post(client, path, "first", INITIAL).status_code == 201
    url = path.replace("opening-facts", "methods")
    view = client.get(url).json()
    one, two = view["items"]
    data = dict(
        version=0,
        basis=view["basis"],
        manual="50000",
        quant="40000",
        reason="核对批次",
        assignments={one["id"]: "manual", two["id"]: "quant"},
    )
    assert post(client, url, "bad", {**data, "manual": "90000"}).status_code == 409
    assert post(client, url, "bad", {**data, "assignments": {}}).status_code == 409
    response = post(client, url, "split", data)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert [Decimal(t["cash"]) for t in saved["totals"]] == [50000, 40000, 20000]
    assert [Decimal(t["cost"]) for t in saved["totals"]] == [14500, 3025, 0]
    assert post(client, url, "split", data).json() == saved
    assert post(client, url, "stale", data).status_code == 409
    assert client.get(url + "?version=1").json() == saved
    actor.roles = [Role(code="viewer")]
    assert post(client, url, "forbidden", data).status_code == 403
    actor.id = "other"
    assert client.get(url).status_code == 404
