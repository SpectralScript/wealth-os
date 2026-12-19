"""隔离数据库验证竞价清单、实际回填及后续调整，不发送任何委托。"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import external_facts
from app.api.v1 import resonance as api
from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.domain.ddr_auction import NAMES, plan, reserve
from app.domain.strategy_kernel import FeedError, ddr, initial
from app.infrastructure.wealth_quant.series.ddr import live as ddr_live
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.models import Instrument, InstrumentIdentifier, Order, Role, User
from app.services.strategy_runtime import instruments as dividend_instruments
from app.services.strategy_runtime import tracking as svc
from tests.historical_strategies import use_historical_catalog
from tests.test_external_facts import DECIDE, assert_live_reversal, seed_instruments

pytest_plugins = ["tests.test_program_run_execution"]
S = "600000.SH"


def frame(day):
    bars = {
        s: dict(name=s, sector="行业", factor=1.0, close=10.0, amount=1e9, volume=1e8)
        for s in [S, *ddr.FUNDS]
    }
    return dict(
        day=str(day),
        version="DDR-A1",
        source="test",
        bars=bars,
        targets={S: 0.4},
        order=[],
        gate=False,
    )


@pytest.mark.parametrize("code", NAMES)
@pytest.mark.parametrize("cash", [0, 10, 1000, 3350, 100000, 500000])
def test_卖单绝不补充竞价资金且不截断订单(code, cash):
    data = frame("2026-12-14")
    state = initial(cash)
    state.update(balance=cash + 5000)
    for i in range(12):
        symbol = f"000{i:03d}.SZ"
        data["bars"][symbol] = data["bars"][S]
        state["positions"].append(
            dict(symbol=symbol, qty=500, available=300, bought="2025-01-01", age=200, cost=10)
        )
    plan(state, code, data, "2026-12-15", {}, 0)
    sell = [o for o in state["signals"] if o["side"] == "卖出"]
    buys = [o for o in state["signals"] if o["side"] == "买入"]
    assert state["days"][-1]["reserved_cash"] <= state["days"][-1]["opening_cash"] == cash
    assert len(sell) == 12 and all(o["qty"] == 300 for o in sell)
    assert sum(reserve(o["qty"], o["limit"]) for o in buys) <= Decimal(cash)
    assert bool(buys) == (cash >= 3350)
    assert state["cash"] == cash and not state["fills"]


@pytest.mark.parametrize("code", ddr_original.NAMES)
def test_开通调度部分成交确认重算冲销归档(database, monkeypatch, code):
    # 在隔离账户中保留原版执行链路的回归覆盖。
    use_historical_catalog(monkeypatch)
    import app.application.resonance_start as opening
    import app.db.session as sessions
    from app.workers import market_monitor_tasks as tasks

    factory = sessionmaker(database, autoflush=False)
    with factory.begin() as db:
        seed_instruments(db)
        db.execute(
            update(Instrument).where(Instrument.symbol == "SAMPLE-CN-STOCK").values(symbol=S)
        )
        db.execute(
            update(InstrumentIdentifier)
            .where(InstrumentIdentifier.value == "SAMPLE-CN-STOCK")
            .values(value=S)
        )
        db.get(User, "alice").roles = [Role(code="trader", name="交易员")]
    app = FastAPI()
    app.include_router(api.router)
    app.include_router(external_facts.router)
    who = User(id="alice", roles=[Role(code="trader")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = session
    now = [datetime.fromisoformat("2026-01-05T18:10:00+08:00")]
    for mod in (svc, api, opening):
        monkeypatch.setattr(mod, "now_china", lambda: now[0])
    monkeypatch.setattr(svc, "SessionLocal", factory)
    monkeypatch.setattr(sessions, "SessionLocal", factory)
    monkeypatch.setattr(
        svc, "market_data_cutoff", lambda: now[0].date() - timedelta(days=int(now[0].hour < 17))
    )

    def rows(key, **params):
        if key == "stock_st":
            return [{"ts_code": "600123.SH"}]
        assert key == "stk_limit" and params["trade_date"] == "20260106"
        return [
            dict(ts_code=f"{600000 + i}.SH", down_limit=9.0, up_limit=10.2) for i in range(3600)
        ]

    monkeypatch.setattr(
        svc,
        "CloseFeed",
        lambda *args: SimpleNamespace(
            proof=sha256(),
            rows=rows,
            suspended=lambda d: set(),
            source=SimpleNamespace(key="test"),
            days=[date(2026, 1, i) for i in range(5, 10)],
        ),
    )
    monkeypatch.setattr(api, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(dividend_instruments, "enabled_tushare_source", lambda: True)

    waiting = code in ddr_original.ORIGINAL

    def market(feed, d, held, **kwargs):
        if waiting:
            raise FeedError("三路信号尚未齐备")
        a = frame(d)
        if kwargs.get("strategy", "").removesuffix("-R1") in ddr_original.ddr_overlay.PROFILES:
            a.update(
                overlay_profile=code[:-3],
                overlay_pool=[],
                previous_day=str(d - timedelta(days=1)),
                dividends={},
            )
        if code in ddr_original.ORIGINAL:
            a["version"] = "DDR-R1"
        for s in ddr.FUNDS:
            a["bars"][s]["volume"] = 100
        return a

    monkeypatch.setattr(ddr_live, "market", market)
    if code in ddr_original.ORIGINAL:
        monkeypatch.setattr(ddr_original, "market", market)
        monkeypatch.setattr(
            ddr_original.continuation.ddr_history, "enabled_tushare_source", lambda: True
        )
    with TestClient(app) as c:
        seed = dict(cash="100000", confirmed=True)
        payload = dict(mode="live", strategy=code, opening=seed)
        assert c.post("/resonance", json={**payload, "strategy": code[:-3]}).status_code == 422
        if code in ddr_original.ORIGINAL:
            with monkeypatch.context() as blocked:
                blocked.setattr(ddr_original.ddr_history, "enabled_tushare_source", lambda: None)
                r = c.post("/resonance", json=payload)
                assert r.status_code == 200
                pending = c.get("/resonance?include_ddr=true").json()["run"]
                assert pending["error"] and not pending["signals"] and not pending["days"]
            tasks.update_resonance.run(ddr_only=True)
        else:
            r = c.post("/resonance", json=payload)
        assert r.status_code == 200, r.text
        path = "/resonance/" + r.json()["id"]

        def read():
            return c.get("/resonance?include_ddr=true").json()["run"]

        def change(action, **kwargs):
            return c.post(
                path + "/intervene",
                json=dict(action=action, version=read()["version"], reason="测试", **kwargs),
            )

        if waiting:
            pending = read()
            assert pending["error"] == "三路信号尚未齐备"
            assert not pending["signals"] and not pending["days"]
            waiting = False
            tasks.update_resonance.run(ddr_only=True)
        a = read()
        assert not a["error"], a
        monkeypatch.setattr(api, "enabled_tushare_source", lambda: None)
        assert not read()["signals"] and read()["error"]
        monkeypatch.setattr(api, "enabled_tushare_source", lambda: SimpleNamespace(key="changed"))
        assert not read()["signals"] and read()["error"]
        monkeypatch.setattr(api, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
        o = a["signals"][0]
        assert o["symbol"] == S and o["qty"] >= 200 and not a["positions"]
        who.id = "bob"
        assert c.get("/resonance?identity=" + a["id"]).status_code == 404
        who.id = "alice"
        opts = dict(symbol=S, due=o["due"])
        assert change("adjust", qty=o["qty"] + 100, **opts).status_code == 422
        assert change("skip", **opts).status_code == 200 and not read()["signals"]
        assert change("restore", **opts).status_code == 200
        assert change("adjust", qty=200, limit=10.0, **opts).status_code == 200
        assert read()["signals"][0]["qty"] == 200
        assert change("pause").status_code == 200 and not read()["signals"]
        assert change("resume").status_code == 200
        tasks.update_resonance.run()
        assert len(read()["days"]) == 1
        now[0] = (now[0] + timedelta(days=1)).replace(hour=9, minute=15)
        assert read()["error"] and not read()["signals"]
        tasks.update_resonance.run(ddr_only=True)
        result = read()
        assert not result["error"], result["error"]
        assert result["signals"][0]["limit"] == 10 and result["signals"][0]["qty"] == 200
        assert result["days"][-1]["auction_day"] == "2026-01-06"
        assert change("adjust", qty=200, limit=8.5, **opts).status_code == 422
        now[0] = now[0].replace(hour=18)
        assert read()["expired"]
        scope = dict(portfolio_id=a["actual"]["portfolio"], account_id=a["account_id"])
        trade = dict(
            kind="trade",
            traded_at="2026-01-06T09:25:00+08:00",
            market="CN",
            symbol=S,
            external_id="a1",
            side="buy",
            quantity="100",
            price="10",
            commission="5",
            available_quantity="0",
        )

        def submit(key):
            return c.post(
                "/external-facts/manual",
                headers={"Idempotency-Key": key},
                json={
                    **scope,
                    "record_date": "2026-01-06",
                    "cash_balance": "98995",
                    "available_cash": "98995",
                    "entries": [trade],
                },
            ).json()

        draft = submit("first")
        assert draft["status"] == "review", draft
        assert submit("retry")["id"] == draft["id"]
        assert not read()["actual"]["positions"]
        url = "/external-facts/" + draft["id"]
        now[0] = now[0].replace(hour=10)
        before = read()
        result = c.put(url + "/confirmation", params=scope, json=DECIDE)
        assert result.status_code == 200, result.text
        intraday = read()
        assert not intraday["error"] and intraday["actual"]["positions"][0]["qty"] == 100
        assert intraday["awaiting_close"]["day"] == "2026-01-06"
        assert intraday["days"] == before["days"]
        assert intraday["signal_timing"]["updated_at"] == before["signal_timing"]["updated_at"]
        now[0] = now[0].replace(hour=18)
        tasks.update_resonance.run()
        b = read()
        assert "awaiting_close" not in b and "signal_replay" not in b
        assert not b["error"], b
        assert len(b["days"]) == 2 and b["cash"] == 98995 and b["positions"][0]["qty"] == 100
        assert b["signals"][0]["qty"] < o["qty"]
        assert b["days"][0]["execution"][0]["qty"] == 200
        assert c.put(url + "/reversal", params=scope, json=DECIDE).status_code == 409
        assert (
            c.put(
                url + "/reversal", params=scope, json={**DECIDE, "expected_version": 1}
            ).status_code
            == 200
        )
        assert not read()["positions"] and read()["cash"] == 100000

        def fill(day, identity, cash, price="10"):
            entry = dict(
                trade, external_id=identity, price=price, traded_at=f"2026-01-0{day}T09:26:00+08:00"
            )
            draft = c.post(
                "/external-facts/manual",
                headers={"Idempotency-Key": identity},
                json=dict(
                    **scope,
                    record_date=f"2026-01-0{day}",
                    cash_balance=str(cash),
                    available_cash=str(cash),
                    entries=[entry],
                    broker=dict(
                        baseline=read()["actual"]["batch"], debt="0", credit="0", sellable={}
                    ),
                ),
            ).json()
            assert draft["status"] == "review", draft.get("findings")
            confirmed = c.put(
                "/external-facts/" + draft["id"] + "/confirmation", params=scope, json=DECIDE
            )
            assert confirmed.status_code == 200, confirmed.text

        fill(6, "again", 98995)
        now[0] = (now[0] + timedelta(days=1)).replace(hour=11)
        fill(7, "next", 97990)
        pending = read()
        assert pending["awaiting_close"]["day"] == "2026-01-07"
        fill(6, "intraday", 97035, "9.50")
        mixed = read()
        assert not mixed["error"], mixed["error"]
        assert mixed["signal_replay"]["end"] == "2026-01-06"
        assert mixed["positions"][0]["qty"] == 200
        assert mixed["actual"]["positions"][0]["qty"] == 300
        assert mixed["positions"][0]["cost"] == pytest.approx(9.80)
        assert mixed["actual"]["positions"][0]["cost"] == pytest.approx(2965 / 300, abs=0.0001)
        assert mixed["cash"] == 98040 and mixed["actual"]["cash"] == 97035
        assert (
            mixed["actual"]["trades_by_day"]["2026-01-07"]
            == pending["actual"]["trades_by_day"]["2026-01-07"]
        )
        assert_live_reversal(c, "/external-facts", scope, read, pending, mixed)
        now[0] = now[0].replace(hour=18)
        tasks.update_resonance.run()
        before = read()
        assert not before["error"], before["error"]
        fill(6, "late", 96985)
        after = read()
        assert not after["error"], after["error"]
        assert after["signal_replay"]["count"] == 2
        assert after["days"][0] == before["days"][0]
        assert [r["cash"] for r in after["days"][1:]] == [97990, 96985]
        assert [r["positions"][0]["qty"] for r in after["days"][1:]] == [200, 300]
        assert after["days"][1]["issued"] == before["days"][1]["signals"]
        assert after["actual"]["positions"][0]["qty"] == 300
        assert_live_reversal(c, "/external-facts", scope, read, before, after)
        assert c.post(path + "/stop", params={"version": read()["version"]}).status_code == 200
        assert c.post(path + "/refresh").status_code == 404
        with Session(database) as db:
            assert db.scalar(select(func.count()).select_from(Order)) == 0


@pytest.mark.parametrize("price,expected", [(11.19, 0), (11.20, 500), (12, 1000)])
def test_反弹触发边界与未成交不计作已退出(price, expected):
    a = frame("2026-01-05")
    a["targets"] = {}
    a["bars"][S]["close"] = price
    state = initial(0)
    state.update(
        balance=0,
        positions=[dict(symbol=S, cost=10, qty=1000, available=1000, age=3, bought="2025-12-31")],
    )
    plan(state, "DDR-M-A1", a, "2026-01-06", {}, 0)
    assert sum(x["qty"] for x in state["signals"]) == expected
    a.update(day="2026-01-06")
    a["bars"][S]["close"] = 10
    plan(state, "DDR-M-A1", a, "2026-01-07", {}, 1)
    assert sum(x["qty"] for x in state["signals"]) == expected


def test_财务可知日与重复行情拒绝():
    def rows(key, **params):
        return [
            dict(
                ann_date=pub,
                f_ann_date=None,
                report_type="1",
                end_date=end,
                n_income_attr_p=n,
                n_cashflow_act=n,
            )
            for pub, end, n in [
                ("20240301", "20231231", 50),
                ("20250301", "20241231", 80),
                ("20250302", "20241231", 20),
            ]
        ]

    feed = SimpleNamespace(rows=rows)
    assert ddr_live.growth(feed, S, date(2025, 3, 2))
    assert not ddr_live.growth(feed, S, date(2025, 3, 3))
    with pytest.raises(FeedError):
        ddr_live.unique([dict(ts_code=S)] * 2)


def test_动态预算与固定预算在六十日后分化():
    for code in NAMES:
        state = initial(100000)
        state.update(balance=100000)
        for i in range(60):
            d = date(2025, 1, 1) + timedelta(days=i)
            a = frame(d)
            a["bars"][S]["close"] = 10 + i % 2
            state.update(
                positions=[
                    dict(
                        symbol=S, cost=10, qty=5000, available=5000, age=i + 1, bought="2025-01-01"
                    )
                ]
            )
            plan(state, code, a, str(d + timedelta(days=1)), {}, i)
        assert state["days"][-1]["ddr"]["weight"] == (0.25 if code == "DDR-F-A1" else 0.10)


def test_减半只补未成交余量():
    state = initial(0)
    state.update(balance=0)
    for i, (qty, expected) in enumerate([(1000, 500), (900, 400), (600, 100), (500, 0)]):
        a = frame(f"2026-01-0{5 + i}")
        a["targets"] = {}
        a["bars"][S]["close"] = 11.2 if not i else 10
        state.update(
            positions=[
                dict(symbol=S, qty=qty, available=qty, cost=10, bought="2025-12-31", age=4 + i)
            ]
        )
        plan(state, "DDR-M-A1", a, f"2026-01-0{6 + i}", {}, i)
        assert sum(o["qty"] for o in state["signals"]) == expected


def test_竞价股票风险拦截与基金精度():
    from app.domain.resonance_controls import Intervention, adjust, effective
    from app.services.strategy_runtime.preopen import auction_check
    from app.workers.celery_app import celery_app

    assert not any(k.startswith("ddr-auction-check") for k in celery_app.conf.beat_schedule)
    state = initial(500000)
    state.update(balance=500000)
    a = frame("2026-01-05")
    plan(state, "DDR-M-A1", a, "2026-01-06", {}, 0)

    def revise(sym, px):
        return adjust(
            state,
            Intervention(
                version=1,
                reason="核对",
                action="adjust",
                qty=100,
                symbol=sym,
                due="2026-01-06",
                limit=px,
            ),
        )

    state["changes"] = {
        S: revise(S, 10.4),
        ddr.FUNDS[1]: revise(ddr.FUNDS[1], 10.001),
        ddr.FUNDS[0]: None,
    }
    limits = [dict(ts_code=f"{600000 + i}.SH", down_limit=9.0, up_limit=10.1) for i in range(3600)]
    warnings = []
    stops = set()
    feed = SimpleNamespace(
        proof=sha256(),
        rows=lambda k, **kw: limits if k == "stk_limit" else warnings,
        suspended=lambda d: stops,
    )

    def check():
        auction_check(feed, date(2026, 1, 6), state)
        return {o["symbol"]: o for o in effective(state)}

    r = check()
    assert ddr.FUNDS[0] not in r and r[ddr.FUNDS[1]]["limit"] == 10.001
    assert r[S]["limit"] == 10.1 and r[S]["reserved"] == float(reserve(100, 10.1))
    assert check() == r
    warnings.append({"ts_code": S})
    assert S not in check()
    warnings.clear()
    stops.add(S)
    assert S not in check()
    limits.clear()
    with pytest.raises(FeedError):
        check()


def test_原版反弹止盈按首次成交复权且保留账本成本():
    state = initial(500000)
    state.update(balance=500000, auction_version="DDR-R1")
    day = "2026-01-05"
    a = frame(day)
    a.update(version="DDR-R1", targets={})
    a["bars"][S].update(close=10, factor=1)
    state["positions"] = [dict(symbol=S, cost=10.05, bought=day, qty=1000, available=1000, age=1)]
    actual = dict(trades_by_day={day: [dict(symbol=S, price=10, qty=1000, side="买入")]})
    ddr_original.plan(state, "DDR-M-R1", a, "2026-01-06", actual, 0)
    state["positions"] = [dict(state["positions"][0], age=2)]
    a["day"] = "2026-01-06"
    a["bars"][S].update(close=6, factor=2)
    ddr_original.plan(state, "DDR-M-R1", a, "2026-01-07", {}, 1)
    sell = next(o for o in state["signals"] if o["symbol"] == S)
    assert sell["qty"] == 500 and sell["cost"] == 10.05
    assert state["positions"][0]["cost"] == 10.05


@pytest.mark.parametrize("code", ddr_original.ORIGINAL)
@pytest.mark.parametrize(
    "moment",
    [
        "11T18:00",
        "12T11:00",
        "13T23:00",
        "14T08:00",
        "14T09:24",
        "14T09:25",
        "14T14:30",
        "14T18:00",
    ],
)
def test_任意时点启动只使用未过期的首次竞价(monkeypatch, code, moment):
    from app.models.resonance import ResonanceRun

    now = datetime.fromisoformat("2026-12-" + moment + "+08:00")
    monkeypatch.setattr(svc, "now_china", lambda: now)
    feed = SimpleNamespace(
        days=[date(2026, 12, i) for i in [11, 14, 15]], source=SimpleNamespace(key="test")
    )
    run = ResonanceRun(
        mode="live",
        strategy=code,
        created_at=now,
        state=dict(initial(500000), auction_version="DDR-R1"),
    )
    actual = dict(
        cash=500000, balance=500000, positions=[], as_of=str(now.date() - timedelta(days=1))
    )

    def original(feed, d, held, **kwargs):
        if kwargs.get("strategy", "").removesuffix("-R1") in ddr_original.ddr_overlay.PROFILES:
            return dict(frame(d), version="DDR-R1", overlay_profile=code[:-3], overlay_pool=[])
        return dict(frame(d), version="DDR-R1")

    monkeypatch.setattr(ddr_original, "market", original)
    monkeypatch.setattr(ddr_live, "market", lambda *a: pytest.fail("不得回退到 A1"))
    cut = now.date() - timedelta(days=int(now.hour < 17))
    run.state = svc.process(run, feed, cut, actual)
    if "14T09:25" <= moment < "14T17:00":
        assert not run.state["signals"] and not run.state["days"] and "first_day" not in run.state
        now = now.replace(hour=18)
        run.state = svc.process(run, feed, now.date(), actual)
    assert run.state["first_day"] == ("2026-12-11" if moment < "14T09:25" else "2026-12-14")
    assert run.state["due"] == ("2026-12-14" if moment < "14T09:25" else "2026-12-15")
    assert run.state["signals"] and len(run.state["days"]) == 1
    assert run.state["days"][0]["ddr"]["version"] == "DDR-R1"


@pytest.mark.parametrize("code", ddr_original.ORIGINAL)
def test_基金限价留足费用且不改变原计划数量(code):
    state = dict(initial(433000), balance=433000, auction_version="DDR-R1")
    a = dict(frame("2026-12-11"), targets={}, version="DDR-R1")
    if code[:-3] in ddr_original.ddr_overlay.PROFILES:
        a.update(overlay_profile=code[:-3], overlay_pool=[])
    ddr_original.plan(state, code, a, "2026-12-14", {}, 0)
    assert len(state["signals"]) == 3
    for order in state["signals"]:
        enhanced = code in {
            "DDR-TL-R1",
            "DDR-CL-R1",
            "DDR-CLS-R1",
            "DDR-V16-R1",
            "DDR-Q20-R1",
            *(key + "-R1" for key in ddr_original.ddr_overlay.RECOVERY),
            "DDR-VXR-R1",
            "DDR-QB25-R1",
        }
        assert order["qty"] == (12100 if enhanced else 10000)
        assert 10 <= order["limit"] <= 10.1
        assert (
            reserve(order["qty"], order["limit"])
            <= Decimal("433000") * (85 if enhanced else 70) / 300
        )


@pytest.mark.parametrize("code", NAMES)
def test_周线暂停估值保留逐日实账且恢复后不改变风控窗口(code):
    state = initial(10000)
    state.update(balance=10000)
    original = dict(symbol=S, cost=10, qty=500, available=500, age=1, bought="2026-01-05")
    state["positions"] = [dict(original)]
    plan(state, code, frame("2026-01-05"), "2026-01-06", {}, 0)
    from copy import deepcopy

    reference = deepcopy(state)
    fact = dict(
        trades_by_day={"2026-01-06": [dict(symbol=S, side="卖出", qty=100, price=10, fee=5)]}
    )
    for i in (6, 7):
        data = frame(f"2026-01-0{i}")
        data["unpriced"] = [S]
        data["targets"] = {}
        del data["bars"][S]
        state.update(
            positions=[dict(original, qty=400, available=400, age=i - 4)], cash=10995, balance=10995
        )
        plan(state, code, data, f"2026-01-0{i + 1}", fact, i - 5)
        assert state["equity"] == 14995
        assert state["signals"] == []
        assert state["days"][-1]["valuation_only"]
        assert state["days"][-1]["positions"][0]["qty"] == 400
        assert state["days"][-1]["reserved_cash"] == 0
    for account in (state, reference):
        account.update(
            positions=[dict(original, qty=400, available=400, age=4)], cash=10995, balance=10995
        )
        plan(account, code, frame("2026-01-08"), "2026-01-09", fact, 3)
    assert state["days"][-1] == reference["days"][-1]
    assert len(state["days"]) == 4


def test_周线缺少同批次历史价格时拒绝估值():
    state = initial(10000)
    state.update(
        balance=10000,
        positions=[dict(symbol=S, qty=100, available=100, cost=10, bought="2026-01-05", age=1)],
    )
    with pytest.raises(ValueError, match="同批次"):
        plan(state, "DDR-M-A1", dict(frame("2026-01-05"), unpriced=[S]), "2026-01-06", {}, 0)
