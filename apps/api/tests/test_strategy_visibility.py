"""在实际发布配置下验证策略运行目录、回放、调度与历史账户。"""

from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import external_facts, portfolios, resonance
from app.api.v1.auth import get_current_user
from app.db import session
from app.db.session import get_db
from app.domain.strategy_core import STRATEGIES, published_codes
from app.models import ResonanceRun, Role, User
from app.services.strategy_runtime import tracking as live
from app.workers.market_monitor_tasks import _live_ids

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def client(database, monkeypatch):
    app = FastAPI()
    app.include_router(resonance.router)
    app.include_router(portfolios.router)
    app.dependency_overrides[get_current_user] = lambda: User(
        id="alice", roles=[Role(code="trader")]
    )
    factory = sessionmaker(database, autoflush=False)

    def connection():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = connection
    monkeypatch.setattr(session, "SessionLocal", factory)
    monkeypatch.setattr(live, "SessionLocal", factory)
    monkeypatch.setattr(resonance, "advance", lambda *_: pytest.fail("意外派发下架策略"))
    monkeypatch.setattr(live, "market_data_cutoff", lambda: pytest.fail("意外读取收盘行情"))
    with TestClient(app) as http:
        yield http


def test_下架入口不能被旧查询参数或直接请求绕过(client):
    expected = {"DIV-P16-M", "DIV-P12-M", "DIV-G4-C", "DIV-G4-HF", "DIV-G4-J40"}
    assert set(published_codes()) == expected
    assert client.get("/resonance/dividend-history?strategy=DIV-G4-B6").status_code == 410
    for query in ("", "?include_ddr=true&include_dividend=false"):
        catalog = client.get("/resonance" + query).json()["benchmarks"]
        assert {b["code"] for b in catalog} == expected
    from app.domain.dividend_manual import RETIRED
    from app.domain.strategy_kernel import IDENTITIES

    assert set(STRATEGIES) == expected
    for code in IDENTITIES.keys() - expected - RETIRED:
        response = client.post("/resonance", json={"strategy": code, "mode": "live"})
        assert response.status_code == 410
        endpoint = "ddr-history" if code.startswith("DDR-") else "history"
        resp = client.get(f"/resonance/{endpoint}?strategy={code}&start=2025-01-02")
        assert resp.status_code == 410
    assert client.get("/resonance/ddr-history?strategy=DDR-M").status_code == 410
    assert client.get("/resonance/history?start=2025-01-02").status_code == 410


@pytest.mark.parametrize("code", ["N4", "DDR-M-R1", "DDR-M-A1", "DIV-G4-B6"])
def test_下架实盘停止调度且可只读回看和解除绑定(client, database, code):
    account = client.post(
        "/portfolios/actual",
        json=dict(
            name="测试组合", base_currency="CNY", account=dict(name="测试账户", currency="CNY")
        ),
    ).json()["account"]["id"]
    state = dict(
        capital=100000,
        positions=[],
        signals=[{"symbol": "600000.SH"}],
        days=[{"day": "2025-01-02"}],
    )
    with Session(database) as db:
        run = ResonanceRun(
            owner="alice",
            strategy=code,
            mode="live",
            active_key=code,
            account_id=account,
            state=state,
        )
        db.add(run)
        db.commit()
        identity, version = run.id, run.version
    url = f"/resonance/{identity}"
    data = client.get("/resonance").json()
    assert data["run"] is None and not data["runs"][0]["active"]
    record = client.get(f"/resonance?identity={identity}").json()["run"]
    assert record["delisted"] and record["bound"] and not record["signals"]
    assert record["days"] == state["days"] and record["signal_timing"]["next_at"] is None
    assert client.post("/resonance/refresh-active?mode=live").json() == []
    assert client.post(url + "/refresh").status_code == 410
    assert (
        client.post(
            url + "/intervene", json=dict(version=version, action="resume", reason="测试")
        ).status_code
        == 410
    )
    assert not _live_ids(False, False) and not _live_ids(False, True)
    live.advance(identity)
    with Session(database) as db:
        tasks = BackgroundTasks()
        external_facts._refresh_live(SimpleNamespace(db=db, owner="alice"), account, tasks)
        assert not tasks.tasks
        assert db.get(ResonanceRun, identity).state == state
    assert client.post(f"{url}/stop?version={version}").status_code == 200
    with Session(database) as db:
        archived = db.get(ResonanceRun, identity)
        assert not archived.active_key and archived.state["days"] == state["days"]
        assert archived.account_id == account
