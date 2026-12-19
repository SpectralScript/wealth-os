from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.strategy_center import router
from app.application import strategy_center as service
from app.db.session import get_db
from app.domain.strategy_kernel import FeedError
from app.infrastructure.wealth_quant.series.resonance.history import FILE, _decode
from app.models import Role, User
from tests.test_resonance import Feed

pytest_plugins = ["tests.test_program_run_execution"]
spec = dict(
    name="观察组合",
    weights={"N4": 40, "N稳": 40},
    capital=100000,
    start="2021-01-01",
    end="2026-12-11",
    confirmations=2,
    cap=50,
    trend=True,
)


def test_冻结与复核不启动模拟(database, monkeypatch):
    app = FastAPI()
    app.include_router(router)

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session

    def login(owner, role):
        app.dependency_overrides[get_current_user] = lambda: User(id=owner, roles=[Role(code=role)])

    login("alice", "trader")
    monkeypatch.setattr(service, "history_version", lambda: _decode(FILE.read_bytes()))
    path = "/strategy-center"
    with TestClient(app) as c:
        assert len(c.get(path).json()["boards"]) == 13
        for weights in ({"F稳": 100}, {"N4": 70, "N中": 40}, {"C2": 100}, {"N4": 0}):
            assert (
                c.post(path, json={**spec, "weights": weights, "confirmations": 1}).status_code
                == 422
            )
        assert not c.get(path).json()["registry"]
        assert c.post(path, json=spec).status_code == 410
        from tests.historical_strategies import use_historical_catalog

        with monkeypatch.context() as historical:
            use_historical_catalog(historical)
            p = c.post(path, json=spec).json()
            assert c.post(path, json=spec).json() == p
        assert c.post(path, json=spec).status_code == 410
        assert not c.get(path).json()["registry"]
        link = path + "/" + p["id"]
        result = c.get(link).json()["replay"]
        compact = c.get(link + "?compact=true").json()
        assert "accounts" not in compact["replay"]
        assert compact["replay"]["filters"]["sources"] == 1
        assert compact["replay"]["filters"]["after"] <= compact["replay"]["filters"]["before"]
        assert (
            c.get(link + "/day/0?mode=replay").json()["N4"]["days"]
            == result["accounts"]["N4"]["days"][:1]
        )
        assert c.get(link + "/day/99999?mode=replay").status_code == 404
        assert len(result["comparisons"]) == 6
        assert result["comparisons"][-1]["reserve"] == 20000
        for i, d in enumerate(result["comparisons"][-1]["daily"]):
            assert d["equity"] == pytest.approx(
                20000 + sum(s["days"][i]["equity"] for s in result["accounts"].values()), abs=0.01
            )
        assert (
            c.post(
                link, json=dict(action="review", revision=1, note="越权", decision_id="other")
            ).status_code
            == 409
        )
        for action in (
            "start",
            "refresh",
            "stop",
            "pause",
            "resume",
            "clone",
            "accept",
            "rebalance",
        ):
            assert (
                c.post(link, json=dict(action=action, revision=1, note="操作")).status_code == 422
            )
        cmd = dict(action="review", revision=1, note="确认回放")
        assert c.post(link, json=cmd).status_code == 200
        assert c.post(link, json=cmd).status_code == 409
        assert not c.get(path).json()["runs"]
        login("bob", "admin")
        assert c.get(link).status_code == 404
        assert c.post(link, json=cmd).status_code == 404
        assert not c.get(path).json()["portfolios"]
        login("alice", "viewer")
        assert c.post(path, json=spec).status_code == 403


def test_过滤不重复计票不修改原始候选():
    plan = service.Plan(**spec)
    row = dict(symbol="甲", weight=1)
    pools = {"N4": [row], "N稳": [row, row]}
    assert plan.entries("N4", pools, True)[0]["weight"] == 0.5
    assert row["weight"] == 1 and not plan.entries("N4", pools, False)
    pools["N4"] = []
    assert not plan.entries("N稳", pools, True)


def test_行业集中约束不影响其他行业():
    plan = service.Plan(**{**spec, "industry_cap": 60, "confirmations": 1})
    pool = [dict(symbol=s, weight=0.5, industry=i) for s, i in zip("甲乙丙", "一一二", strict=True)]
    selected = plan.entries("N4", {"N4": pool}, True)
    assert [r["weight"] for r in selected] == [0.3, 0.3, 0.5]
    assert all(r["weight"] == 0.5 for r in pool)


def test_重叠市值和风险贡献():
    from app.application.strategy_analysis import diagnostics, exposure

    positions = tuple(
        dict(positions=[dict(symbol="甲", industry="A", qty=q, close=10)]) for q in (30, 20, 10)
    )
    r = exposure(positions, 1000)
    assert (r["gross"], r["overlap_value"], r["shock"]) == (600, 300, -60)
    states = {
        k: dict(capital=100, days=[dict(equity=100), dict(equity=v)])
        for k, v in [("A", 110), ("B", 105)]
    }
    report = diagnostics(
        states,
        dict(
            daily=[
                dict(day="2026-01-01", equity=200, change=0),
                dict(day="2026-01-02", equity=215, change=0.075),
            ]
        ),
        200,
    )
    assert sum(report["risk"].values()) == pytest.approx(1)
    assert report["risk"]["A"] == pytest.approx(2 / 3)
    assert report["pairs"][0]["drawdowns"] is None


def test_跨页验证周线批次(monkeypatch):
    from types import SimpleNamespace as Obj

    from app.application import strategy_observations as obs

    def scan(day, scope, code, q, offset, limit, owner):
        return Obj(
            trade_date=Feed.days[0],
            status="ready",
            rules=[Obj(code=code)],
            updated_at=Feed.days[0],
            total=101,
            rule_version=9,
            opportunities_available=True,
            stock_weekly_pullback_analyzed=200,
            weekly_pullback_valuation_status="ok",
            items=[
                Obj(symbol=str(i), code=code, name="股票", weekly_pullback={"stage": "confirmed"})
                for i in range(offset, min(offset + limit, 101))
            ],
        )

    monkeypatch.setattr(obs, "read_market_anomalies", scan)
    result = obs.weekly("alice")
    assert result["items"][-1]["symbol"] == "100"
    assert result["rule_version"] == 9
    assert result["items"][-1]["weekly_pullback"]["stage"] == "confirmed"

    for field, value in (
        ("opportunities_available", False),
        ("stock_weekly_pullback_analyzed", 0),
        ("weekly_pullback_valuation_status", "permission"),
    ):
        empty = scan(None, None, "weekly_uptrend_pullback", None, 0, 0, "alice")
        empty.total = 0
        monkeypatch.setattr(obs, "read_market_anomalies", lambda *args, batch=empty: batch)
        assert obs.weekly("alice")["status"] == "ready"
        setattr(empty, field, value)
        assert obs.weekly("alice")["status"] == "unavailable"

    def drift(*args):
        page = scan(*args)
        if args[4]:
            page.updated_at = Feed.days[1]
        return page

    monkeypatch.setattr(obs, "read_market_anomalies", drift)
    with pytest.raises(FeedError):
        obs.weekly("alice")


def test_人工影子排除过期补算与未知周线():
    from app.application.strategy_observations import pilot

    day = dict(
        signals=[dict(symbol="甲", side="买入", due="2026-12-10")],
        observation={"甲": dict(research=True, weekly=None)},
    )
    state = dict(
        days=[dict(day, replayed=True), dict(day, replayed=False)],
        fills=[
            dict(day="2026-12-10", symbol="甲", side="买入", status="成交"),
            dict(day="2026-12-11", symbol="甲", side="卖出", status="成交", profit=-25),
        ],
    )
    report = pilot(
        dict(accounts={"N4": state}),
        [dict(action="decline", reference=dict(code="N4", symbol="甲", due="2026-12-10"))],
    )
    assert report["avoided"] == 1 and report["groups"]["周线回踩"]["known"] == 0
    assert report["groups"]["SC-02 研究"]["profit"] == -25


def test_成分重复或权重不足不能展示():
    import json

    from app.application.strategy_etf import members

    row = dict(symbol="600000.SH", weight_fraction=0.5)
    assert members(json.dumps([row, dict(row, symbol="000001.SZ")]))["600000.SH"] == 0.5
    for rows in ([row], [row, row], [], [dict(row, weight_fraction=True)]):
        with pytest.raises(ValueError):
            members(json.dumps(rows))


def test_首次观察不使用修改时间与未来记录():
    from app.application.strategy_observations import observation_time

    assert observation_time(dict(observed_at="2020-01-01T18:00:00Z")).day == 2
    assert observation_time(dict(updated_at="2020-01-01T18:00:00Z")) is None
    assert observation_time(dict(observed_at="2099-01-01T18:00:00Z")) is None


def test_版本身份忽略名称并核对规则改变():
    plan = service.Plan(**spec)
    a = service.frozen(plan)
    assert a["rule_id"] == service.frozen(plan.model_copy(update=dict(name="新名称")))["rule_id"]
    assert a["rule_id"] != service.frozen(plan.model_copy(update=dict(cap=40)))["rule_id"]


def test_正式决定仅在事前窗口关联同证券():
    from app.application.strategy_observations import link_evidence

    row = dict(
        recorded="2026-12-10T19:00:00+08:00",
        signals=[dict(symbol="甲", due="2026-12-11", side="买入")],
        day="2026-12-10",
    )
    ledger = dict(forward=dict(accounts=dict(N4=dict(days=[row]))))
    d = dict(symbol="甲", at=datetime(2026, 12, 11, 9, 24), hash="test", account="account")
    assert link_evidence(d, ledger)["symbol"] == "甲"
    for invalid in (
        dict(d, symbol="乙"),
        dict(d, at=datetime(2026, 12, 11, 9, 25)),
        dict(d, at=datetime(2026, 12, 10, 18)),
    ):
        with pytest.raises(FeedError):
            link_evidence(invalid, ledger)
