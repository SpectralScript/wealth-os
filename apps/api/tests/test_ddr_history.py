"""固定历史入口、账户与实盘隔离。"""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import resonance
from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.domain.strategy_kernel import FeedError, ddr, ddr_dynamic
from app.infrastructure.wealth_quant.series.ddr import history as feed
from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history
from tests.historical_strategies import use_historical_catalog

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def api(monkeypatch, database):
    # 仅在隔离测试中重放下架前的历史接口契约。
    use_historical_catalog(monkeypatch)
    app = FastAPI()
    app.include_router(resonance.router)

    def connection():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = connection
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="test")
    monkeypatch.setattr(
        feed,
        "enabled_tushare_source",
        lambda: SimpleNamespace(
            key=ddr23_history.decode(ddr23_history.FILE.read_bytes())["source"]
        ),
    )
    return TestClient(app)


URL = "/resonance/ddr-history?strategy=DDR-M&start=2014-01-02&end=2014-03-31"


def test_竞价回放接口枚举与研究准入一致(api):
    from app.services.strategy_runtime.research import AUCTION_CODES

    assert "/resonance/ddr-history" not in api.get("/openapi.json").json()["paths"]
    assert "DDR-M" in AUCTION_CODES
    assert api.get(URL.replace("DDR-M", "DDR-M-A1")).status_code == 422


def test_运行准入与异常(api, monkeypatch):
    assert api.get(URL + "&limit=2").status_code == 422
    assert api.get(URL + "&capital=-1").status_code == 422
    assert api.get(URL + "&phase=5").status_code == 422
    assert api.get(URL.replace("2014-03-31", "2026-12-18")).status_code == 422
    assert api.get(URL + "&missed=2014-01-02").status_code == 422
    assert api.get(URL.replace("DDR-M", "N4")).status_code == 422
    monkeypatch.setattr(feed, "enabled_tushare_source", lambda: None)
    assert api.get(URL).status_code == 503
    with pytest.raises(FeedError):
        feed.decode(b"unverified")


def test_未登录不能运行():
    app = FastAPI()
    app.include_router(resonance.router)
    assert TestClient(app).get(URL).status_code in (401, 403)


def test_跳过当日不会记为成交(api):
    run = api.get(URL + "&limit=3").json()
    other = api.get(URL + "&limit=3&missed=2014-01-03").json()
    assert len([o for o in run["orders"] if o["day"] == "2014-01-03"]) == 3
    assert other["daily"][1]["cash"] == 500000
    assert other["daily"][1]["stocks"] == 0
    assert all(o["quantity"] == 0 for o in other["orders"] if o["day"] == "2014-01-03")
    assert api.get(URL + "&limit=3").json() == run


@pytest.mark.parametrize(
    ("key", "annual"),
    [
        ("DDR-M", 0.202295994874186),
        ("DDR-F", 0.214412279971078),
        ("DDR-Half", 0.158174662008903),
        ("DDR-Cap6", 0.156371738677562),
    ],
)
def test_完整账户与原零相位相符(key, annual):
    data = feed.decode(feed.FILE.read_bytes())
    run = ddr.Account(data, key, 500000, 0).run("2014-01-02", "2026-09-04", 0)
    assert run["annual"] == pytest.approx(annual)
    assert len(run["daily"]) == 3083
    for d in run["daily"]:
        assert d["cash"] >= 0
        assert d["equity"] == pytest.approx(d["cash"] + d["stocks"] + d["funds"] + d["due"])
    assert all(o["signal"] < o["day"] for o in run["orders"])


def test_原版续算和缺失信号隔离(api):
    from app.infrastructure.wealth_quant.series.ddr import original as ddr_original

    body = api.get(URL.replace("2014-03-31", "2026-12-16")).json()
    assert body["daily"][-1]["day"] == "2026-12-16"
    assert "valuation" not in body and len(body["daily"]) == 3150
    assert body["strategy"] == "DDR-M-R1"
    assert body["daily"][-1]["equity"] == pytest.approx(4385512.40190)
    from app.infrastructure.wealth_quant.series.ddr import continuation as ddr_continuation

    legacy = ddr_continuation.replay("DDR-M", 500000, 0, "2014-01-02", "2026-12-16", 0, None)
    assert legacy["daily"][-1]["equity"] == pytest.approx(4573740.51305)
    assert all(o["day"] <= "2026-12-04" for o in body["orders"])
    with pytest.raises(FeedError):
        ddr_original.verified("2026-12-17")


def test_原版拒绝周线替代():
    from app.infrastructure.wealth_quant.series.ddr import original as ddr_original

    with pytest.raises(ValueError):
        ddr_original.plan(
            {"auction_version": "DDR-R1"}, "DDR-M-R1", {"version": "DDR-A1"}, "2026-12-16", {}, 0
        )


@pytest.mark.parametrize("code", ["DDR-M-R1", "DDR-F-R1", "DDR-Cap6-R1", "DDR-Half-R1"])
def test_原版按历史观察目标生成竞价计划(api, monkeypatch, code):
    from datetime import date
    from hashlib import sha256

    from app.domain.strategy_kernel import ddr, initial
    from app.infrastructure.wealth_quant.series.ddr import original as original

    day = "2026-05-08"
    data, i = original.verified(day)
    lo, hi = data["offset"][i : i + 2]
    bars = {
        data["names"][s]: (row[1], row[2], row[5])
        for s, row in zip(data["symbols"][lo:hi], data["bars"][lo:hi], strict=True)
    }
    from app.infrastructure.wealth_quant.series.ddr import live as ddr_live

    monkeypatch.setattr(ddr_live, "daily", lambda *_: bars)
    monkeypatch.setattr(ddr_live, "weekly", lambda *_: pytest.fail("禁止周线重选"))
    funds = [
        dict(ts_code=s, close=f[1], vol=f[2] / 100)
        for s, f in zip(ddr.FUNDS, data["funds"][:, i], strict=True)
    ]
    with pytest.raises(FeedError, match="禁止在线读取归档"):
        original.market(SimpleNamespace(), date.fromisoformat(day), set())
    frame = original.archive_market(
        SimpleNamespace(rows=lambda *a, **kw: funds, proof=sha256()), date.fromisoformat(day), set()
    )
    assert frame["targets"]["002980.SZ"] == 0.5
    state = initial(500000)
    state.update(auction_version="DDR-R1", balance=500000)
    original.plan(state, code, frame, "2026-05-11", {}, 0)
    assert state["auction_version"] == "DDR-R1"
    assert any(o["symbol"] == "002980.SZ" and o["leg"] == "趋势" for o in state["signals"])
    assert sum(o.get("reserved", 0) for o in state["signals"]) <= 500000


def test_观察账户每周复核且市场恢复时禁止延续空仓(monkeypatch):
    from datetime import date

    from app.infrastructure.wealth_quant.series.ddr import refresh as refresh

    days = [date(2026, 12, d) for d in [11, 14, 15, 16, 17, 18, 21]]
    f = SimpleNamespace(days=days, source=SimpleNamespace(key="test"))
    regime = refresh.continuation.certificate()["week"]["regime"]
    seen = []

    def week(feed, t):
        seen.append(t)
        return dict(source="test", regime=dict(regime, day=str(t), off_confirmed=t == days[0]))

    def inputs(feed, t, due, record, state):
        x = dict(
            day=str(t),
            next=str(due),
            held=[{}, {}],
            sales=[],
            price=100,
            dip=0,
            r20=0.05,
            breadth=0.8,
            trend=0.8,
        )
        if t == days[0]:
            x.update(dip=-0.2, r20=-0.1, breadth=0.1)
        if record:
            x.update(
                rows=[],
                sectors=[],
                market=[[0.8] * 6] * 2,
                paths={},
                scores={"wave35/p26": {}, "wave35/p52": {}},
                score_day=str(t),
            )
        return x

    monkeypatch.setattr(refresh, "observation_input", inputs)
    monkeypatch.setattr(refresh, "weekly", week)
    assert set(refresh.observers(f, days[3])["accounts"]) == {"CENTRE", "H1", "L5"}
    with pytest.raises(FeedError, match="主动选股"):
        refresh.observers(f, days[-2])
    assert seen == [days[0], days[0], days[-2]]
    with pytest.raises(FeedError, match="日历"):
        refresh.observers(f, days[-1])


def test_单日回放与接续区间的休市边界(api):
    path = "/resonance/ddr-history?strategy=DDR-M&start=2026-09-04&end=2026-09-05"
    result = api.get(path)
    assert result.status_code == 200
    book = result.json()
    assert [row["day"] for row in book["daily"]] == ["2026-09-04"]
    assert book["daily"][0]["equity"] == book["capital"]
    assert book["orders"] == [] and book["sharpe"] is None
    assert api.get(path.replace("09-04", "09-05")).status_code == 422
    assert api.get(path.replace("09-05", "09-04")).json() == book


@pytest.mark.parametrize(
    ("strategy", "annual", "sharpe", "drawdown", "orders"),
    [
        ("DDR-M-R1", 0.1897179857011324, 1.8417667828601543, -0.09803781111576126, 3582),
        ("DDR-F-R1", 0.20156910874221046, 1.9145521153522391, -0.10277313811561384, 3540),
        ("DDR-Half-R1", 0.14852821382805548, 1.727964903678392, -0.09907470913676608, 3453),
        ("DDR-Cap6-R1", 0.14657834287909832, 1.7343663454966978, -0.10699789428966444, 3620),
        ("DDR-TL-R1", 0.23047428426206307, 1.9547963211128543, -0.10842745324139202, 3625),
        ("DDR-CL-R1", 0.24674147105934807, 1.9632032590574688, -0.11024476935289496, 3660),
        ("DDR-CLS-R1", 0.24606701361620908, 1.967522357577991, -0.11072617202447999, 3676),
    ],
)
def test_原版全区间与逐日隔离基准一致(api, monkeypatch, strategy, annual, sharpe, drawdown, orders):
    monkeypatch.setattr(feed, "bundle", lambda: pytest.fail("禁止调用旧回放包"))
    path = f"/resonance/ddr-history?strategy={strategy}"
    run = api.get(path + "&end=2026-12-16").json()
    assert run["engine_version"] == "DDR-38.1"
    assert all(abs(o["quantity"]) <= abs(o["planned"]) for o in run["orders"])
    assert run["strategy"] == strategy
    assert run["coverage"] == {"start": "2014-01-02", "end": "2026-12-17"}
    assert len(run["daily"]) == 3150 and len(run["orders"]) == orders
    assert (run["annual"], run["sharpe"], run["drawdown"]) == pytest.approx(
        (annual, sharpe, drawdown)
    )
    custom = api.get(path + "&capital=123456789.12&start=2020-02-01&end=2020-02-09").json()
    assert custom["daily"][0]["day"] == "2020-02-03"
    assert custom["daily"][0]["cash"] == 123456789.12
    assert custom["daily"][-1]["day"] == "2020-02-07"
    assert custom["annual"] == pytest.approx(
        (custom["daily"][-1]["equity"] / custom["capital"]) ** (252 / 5) - 1
    )
    assert all(o["signal"] >= "2020-02-03" for o in custom["orders"])


def test_分级本金与版本隔离(api, monkeypatch):
    for amount in ("0", "0.001", "NaN", "inf", "1000000000000.01"):
        assert api.get(URL + "&capital=" + amount).status_code == 422
    for amount in ("0.01", "1000000000000"):
        assert api.get(URL + "&capital=" + amount).json()["capital"] == float(amount)
    assert api.get(URL.replace("DDR-M", "DDR-M-A1")).status_code == 422
    monkeypatch.setattr(feed, "enabled_tushare_source", lambda: SimpleNamespace(key="changed"))
    assert api.get(URL).status_code == 503
    with pytest.raises(FeedError):
        ddr23_history.decode(b"corrupt")


@pytest.mark.parametrize("profile", sorted(ddr_dynamic.UNLIMITED))
def test_主基准回放含最新已核验收盘(api, profile):
    result = api.get(f"/resonance/ddr-history?strategy={profile}&start=2026-12-15")
    assert result.status_code == 200
    data = result.json()
    assert data["coverage"]["end"] == "2026-12-17"
    assert [r["day"] for r in data["daily"]] == ["2026-12-15", "2026-12-16", "2026-12-17"]


@pytest.mark.parametrize("code", sorted(ddr_dynamic.UNLIMITED))
@pytest.mark.parametrize("mode", ["E1", "E2"])
def test_主基准竞价历史隔离(api, code, mode):
    path = URL.replace("DDR-M", code.removesuffix("-R1"))
    result = api.get(path + "&execution=" + mode)
    assert result.status_code == 200, result.text[:200]
    data = result.json()
    assert data["execution_scenario"] == mode
    assert data["coverage"]["end"] == "2026-12-16"
    assert all(abs(o["quantity"]) <= abs(o["planned"]) for o in data["orders"])


def test_竞价回放拒绝失配和越界(api, monkeypatch):
    from app.infrastructure.wealth_quant.series.ddr import history86 as ddr86_history

    path = URL.replace("DDR-M", "DDR-VXR-HT-B")
    assert api.get(path + "&execution=E0").json() == api.get(path).json()
    assert api.get(URL + "&execution=E1").status_code == 422
    assert api.get(path + "&execution=E4").status_code == 422
    assert api.get(path.replace("2014-03-31", "2026-12-17") + "&execution=E1").status_code == 422
    with pytest.raises(FeedError):
        ddr86_history.decode(b"corrupt")
    monkeypatch.setattr(feed, "enabled_tushare_source", lambda: None)
    assert api.get(path + "&execution=E2").status_code == 503
