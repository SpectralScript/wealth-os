"""在隔离账本与已知行情上验证前瞻信号和人工确认边界。"""

from contextlib import contextmanager
from datetime import date, datetime
from hashlib import sha256

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import resonance
from app.api.v1.auth import get_current_user
from app.api.v1.portfolios import router as portfolios
from app.db.session import get_db
from app.domain import dividend_manual as dividend_rules
from app.domain import strategy_core
from app.domain.resonance import BENCHMARKS, allocate, close_day, match
from app.domain.strategy_core import Family, codes_for
from app.domain.strategy_kernel import FeedError, initial
from app.models import ResonanceRun, Role, User
from app.services.strategy_runtime.tracking import process
from tests.historical_strategies import HISTORICAL, use_historical_catalog

pytest_plugins = ["tests.test_program_run_execution"]
stock = dict(
    symbol="600000.SH",
    name="测试股票",
    industry="行业",
    close=10,
    ratio=3,
    gain=0.01,
    cf=10,
    risk=0.01,
    z=1,
    gap=30,
    deep=False,
    quality=False,
)


@pytest.fixture(autouse=True)
def 固定测试行情的首次收盘时点(monkeypatch):
    monkeypatch.setattr(
        "app.services.strategy_runtime.tracking.now_china", lambda: datetime(2026, 12, 10, 19)
    )


class Feed:
    days = [date(2026, 12, i) for i in (10, 11, 14, 15)]
    proof = sha256()

    def bars(self, d, syms):
        return {
            s: dict(open=10, previous=10 if d.day == 11 else 10.3, upper=11, lower=9, close=10.3)
            for s in syms
        }

    def select(self, code, day):
        return ([dict(stock, weight=1)] if day.day == 10 else []), "筛选"


def run():
    return ResonanceRun(
        mode="live", strategy="N4", state=initial(100000), created_at=datetime(2026, 12, 10)
    )


def test_未成交退出顺延与融资利息():
    state = initial(100000)
    close_day(
        state,
        "2026-12-10",
        "2026-12-11",
        {},
        [dict(stock, weight=0.8), dict(stock, symbol="600001.SH", weight=0.4)],
        "",
        False,
        "a",
        leverage=True,
    )
    b = {stock["symbol"]: dict(open=10, close=9, upper=11, lower=9)}
    b["600001.SH"] = b[stock["symbol"]]
    match(state, "2026-12-11", b, True)
    assert [f["funding"] for f in state["fills"]] == ["现金买入", "现金买入", "融资买入"]
    assert state["cash"] > 0 and state["debt"] == pytest.approx(state["fills"][-1]["qty"] * 10.01)
    debt = state["debt"]
    close_day(state, "2026-12-11", "2026-12-14", b, [], "", False, "b")
    b[stock["symbol"]].update(open=9, close=10.5)
    match(state, "2026-12-14", b, True)
    close_day(state, "2026-12-14", "2026-12-15", b, [], "", False, "c")
    assert state["fills"][-1]["status"] == "开盘跌停"
    assert state["signals"][0]["reason"] == "成本止损"
    assert state["interest"] == pytest.approx(debt * 0.04 * 3 / 365)


@pytest.mark.parametrize("code", list(BENCHMARKS))
def test_单股和行业预算限制(code):
    for n in range(1, 8):
        a = allocate(code, [[dict(stock, symbol=str(j)) for j in range(n)]], True, True, True)
        assert 1 <= len(a) <= 6
        assert max(r["weight"] for r in a) <= BENCHMARKS[code][1] + 1e-9
        assert sum(r["weight"] for r in a) <= BENCHMARKS[code][2] + 1e-9
    assert not allocate(code, [[dict(stock, cf=0)]], True, True, True)


def test_真实账户只依据已确认库存生成卖出并不模拟交易():
    item = run()
    item.mode = "live"
    actual = dict(cash=1000, positions=[dict(stock, cost=11, bought="2026-12-10", qty=300)])
    item.state = process(item, Feed(), Feed.days[1], actual)
    assert (
        item.state["signals"][0]["qty"] == 300 and item.state["signals"][0]["reason"] == "成本止损"
    )
    assert not item.state["fills"]
    actual["positions"][0]["qty"] = 100
    item.state = process(item, Feed(), Feed.days[2], actual)
    assert item.state["signals"][0]["qty"] == 100
    actual["positions"][0]["bought"] = "2026-12-16"
    with pytest.raises(FeedError):
        process(item, Feed(), Feed.days[2], actual)


def test_账户隔离权限归档与模式独立(database, monkeypatch):
    use_historical_catalog(monkeypatch)
    app = FastAPI()
    app.include_router(resonance.router)
    app.include_router(portfolios)
    who = User(id="alice", roles=[Role(code="trader")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    monkeypatch.setattr(resonance, "advance", lambda key: None)
    with TestClient(app) as c:
        created = c.post(
            "/portfolios/actual",
            json=dict(
                name="组合", base_currency="CNY", account=dict(name="测试账本", currency="CNY")
            ),
        )
        acc = created.json()["account"]["id"]
        url = "/resonance"
        body = dict(mode="paper", strategy="N4")
        assert len(c.get(url).json()["benchmarks"]) == len(codes_for(Family.RESONANCE))
        assert c.post(url, json={**body, "account_id": acc}).status_code == 422
        assert c.post(url, json={**body, "strategy": "改参"}).status_code == 422
        from app.infrastructure.wealth_quant.series.resonance.history import FILE, _decode

        monkeypatch.setattr(resonance, "current_history", lambda db: _decode(FILE.read_bytes()))
        history_response = c.get(url + "/history?start=2026-12-05&end=2026-12-11&strategy=N4")
        assert history_response.status_code == 200, history_response.text[:150]
        assert history_response.json()["run"]["days"][0]["day"] == "2026-12-07"
        assert not c.get(url).json()["runs"]
        assert c.post(url, json={**body, "start_date": "2018-12-03"}).status_code == 422
        assert (
            c.post(
                url, json=dict(mode="live", strategy="F攻", account_id=acc, start_date="2026-12-01")
            ).status_code
            == 422
        )
        live = dict(mode="live", strategy="F攻", account_id=acc)
        rid = c.post(url, json=live).json()["id"]
        assert c.get(url + "?mode=paper").status_code == 422
        assert c.post(url + "/paper-batch", json={"N4": 100000}).status_code == 404
        assert c.post(url + "/comparison", json={}).status_code == 404
        assert c.get(url + "/history?start=2026-12-10").json()["coverage"]["end"] == "2026-12-11"
        assert c.get(url + "?mode=live").json()["run"]["actual"]["account"] == "测试账本"
        assert c.post(url, json={**live, "strategy": "N4"}).status_code == 409
        second = c.post(
            "/portfolios/actual",
            json=dict(
                name="另一组合", base_currency="CNY", account=dict(name="第二账户", currency="CNY")
            ),
        ).json()["account"]["id"]
        assert c.post(url, json={**live, "strategy": "N4", "account_id": second}).status_code == 200
        tracked = c.get(url + "?mode=live").json()["runs"]
        assert len(tracked) == 2
        with Session(database) as db, db.begin():
            for row in tracked:
                record = db.get(ResonanceRun, row["id"])
                record.state = {
                    **record.state,
                    "due": "2026-01-05",
                    "signals": [{"side": "买入"}],
                    "basis": resonance.account_basis(
                        dict(cash=1000 if row["strategy"] == "N4" else 0, positions=[])
                    ),
                    "cash": 1000 if row["strategy"] == "N4" else 0,
                }
        with monkeypatch.context() as clock:
            clock.setattr(resonance, "now_china", lambda: datetime(2026, 1, 5, 9, 24))
            before = c.get(url + "?mode=live").json()["runs"]
            assert all(
                not row["expired"] and row["buys"] == int(row["strategy"] != "N4") for row in before
            )
            assert any(row["strategy"] == "N4" and "账本已变动" in row["error"] for row in before)
            clock.setattr(resonance, "now_china", lambda: datetime(2026, 1, 5, 9, 25))
            after = c.get(url + "?mode=live").json()
            assert after["run"]["expired"] and all(row["expired"] for row in after["runs"])
        who.id = "bob"
        assert c.get(url).json()["run"] is None
        assert c.post(url, json=live).status_code == 422
        assert c.post(f"{url}/{rid}/stop").status_code == 404
        who.id = "alice"
        who.roles = []
        assert c.post(url + "/refresh-active?mode=live").status_code == 403
        assert c.post(f"{url}/{rid}/stop").status_code == 403
        who.roles = [Role(code="admin")]
        version = c.get(url + "?identity=" + rid).json()["run"]["version"]
        assert c.post(f"{url}/{rid}/stop?version={version}").status_code == 200
        assert len([r for r in c.get(url).json()["runs"] if r["active"]]) == 1
        assert c.post(f"{url}/{rid}/refresh").status_code == 404
        archived = c.get(url + "?identity=" + rid).json()["run"]
        assert archived["active"] is False
        assert archived["archived_trades"] == {} and "actual" not in archived
        assert c.post(url, json=body).status_code == 422


def test_停用数据源不读缓存(monkeypatch):
    from app.infrastructure.wealth_quant.series import market as feed

    monkeypatch.setattr(feed, "enabled_tushare_source", lambda: None)
    with pytest.raises(FeedError, match="未授权"):
        feed.CloseFeed(Feed.days[0], Feed.days[1])


def test_融资低于维持担保线强制退出():
    state = initial(100000)
    state.update(debt=50000, cash=0, positions=[dict(stock, cost=10, age=1, qty=7000)])
    close_day(
        state, "2026-12-10", "2026-12-11", {"600000.SH": {"close": 10}}, [], "", False, "test"
    )
    assert state["signals"][0]["reason"] == "维持担保不足"


def test_真实持仓未改变时刷新不覆盖首份信号():
    f = Feed()
    item = run()
    item.mode = "live"
    actual = dict(cash=100000, positions=[])
    item.state = process(item, f, f.days[0], actual)
    assert item.state == process(item, f, f.days[0], actual)
    changed = process(item, f, f.days[0], dict(cash=1000, positions=[]))
    assert changed["revisions"][0]["signals"][0]["qty"] == 9500
    assert changed["signals"] == []


@contextmanager
def cash_account(database):
    from sqlalchemy import update

    from app.api.v1.external_facts import router
    from app.models import Instrument, InstrumentIdentifier
    from tests.test_external_facts import OPENING, seed_instruments

    app = FastAPI()
    app.include_router(router)
    app.include_router(portfolios)
    who = User(id="alice", roles=[Role(code="admin")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with Session(database, autoflush=False) as db:
            yield db

    app.dependency_overrides[get_db] = session
    symbol = "600000.SH"
    with Session(database) as db, db.begin():
        seed_instruments(db)
        db.execute(
            update(Instrument).where(Instrument.symbol == "SAMPLE-CN-STOCK").values(symbol=symbol)
        )
        db.execute(
            update(InstrumentIdentifier)
            .where(InstrumentIdentifier.value == "SAMPLE-CN-STOCK")
            .values(value=symbol)
        )
    with TestClient(app) as c:
        created = c.post(
            "/portfolios/actual",
            json=dict(name="组合", base_currency="CNY", account=dict(name="券商", currency="CNY")),
        ).json()
        pid, aid = created["portfolio"]["id"], created["account"]["id"]
        scope = dict(portfolio_id=pid, account_id=aid)
        opening = c.post(
            f"/portfolios/{pid}/actual-accounts/{aid}/opening-facts",
            headers={"Idempotency-Key": "open"},
            json={**OPENING, "holdings": []},
        )
        assert opening.status_code == 201, opening.text
        yield c, scope, symbol


def test_实盘只跟踪已确认成交且冲销后恢复(database, monkeypatch):
    use_historical_catalog(monkeypatch)
    from app.services.strategy_runtime.tracking import book
    from tests.test_external_facts import DECIDE

    with cash_account(database) as (c, scope, symbol):
        aid = scope["account_id"]
        trade = dict(
            kind="trade",
            traded_at="2026-01-05T10:00:00+08:00",
            market="CN",
            symbol=symbol,
            external_id="buy-a",
            side="buy",
            quantity="100",
            price="10",
            commission="5",
            available_quantity="0",
        )
        draft = c.post(
            "/external-facts/manual",
            headers={"Idempotency-Key": "buy"},
            json={
                **scope,
                "record_date": "2026-01-05",
                "cash_balance": "98995",
                "available_cash": "98995",
                "entries": [trade],
            },
        )
        assert draft.status_code == 201, draft.text
        with Session(database) as db:
            assert not book(db, "alice", aid)["positions"]
        path = "/external-facts/" + draft.json()["id"]
        confirmed = c.put(path + "/confirmation", params=scope, json=DECIDE)
        assert confirmed.status_code == 200, confirmed.text
        with Session(database) as db:
            actual = book(db, "alice", aid)
            assert actual["cash"] == 98995
            assert actual["positions"][0]["qty"] == 100
            assert actual["positions"][0]["bought"] == "2026-01-05"
            assert actual["trades"][0]["price"] == 10
            assert actual["positions"][0]["cost"] == 10.05
            from app.services.strategy_runtime.journal import affected_day, daily_books

            dates = [date(2026, 1, i) for i in (2, 5, 6)]
            assert affected_day(db, aid, None) == dates[1]
            books = daily_books(db, aid, actual, dates)
            assert not books[dates[0]]["positions"] and not books[dates[0]]["trades_by_day"]
            assert books[dates[0]]["cash"] == 100000
            assert books[dates[1]]["positions"][0]["cost"] == 10.05
            assert books[dates[2]]["cash"] == 98995
        check = dict(
            baseline=draft.json()["id"],
            debt=5000,
            credit=1200,
            borrowed=5000,
            sellable={symbol: 80},
        )

        def reconcile(key, **values):
            return c.post(
                "/external-facts/manual",
                headers={"Idempotency-Key": key},
                json={
                    **scope,
                    "record_date": "2026-01-05",
                    "entries": [],
                    "cash_balance": "103995",
                    "available_cash": "1000",
                    "broker": {**check, **values},
                },
            ).json()

        assert reconcile("wrong", sellable={symbol: 200})["status"] == "blocked"
        assert reconcile("stale", baseline=None)["status"] == "blocked"
        assert reconcile("bad", borrowed=4000)["status"] == "blocked"
        correct = reconcile("check")
        assert correct["status"] == "review", correct
        url = "/external-facts/" + correct["id"]
        with Session(database) as db:
            assert book(db, "alice", aid)["debt"] == 0
        result = c.put(url + "/confirmation", params=scope, json=DECIDE)
        assert result.status_code == 200, result.text
        with Session(database) as db:
            actual = book(db, "alice", aid)
            assert (actual["balance"], actual["cash"], actual["debt"], actual["credit"]) == (
                103995,
                1000,
                5000,
                1200,
            )
            assert actual["positions"][0]["available"] == 80
            assert len(actual["trades"]) == 1
        extra = {
            **scope,
            "record_date": "2026-01-05",
            "entries": [
                {
                    **trade,
                    "price": "9.99",
                    "external_id": "buy-b",
                    "traded_at": "2026-01-05T11:00:00+08:00",
                    "available_quantity": 80,
                }
            ],
            "cash_balance": "102991",
            "available_cash": "500",
            "broker": {**check, "borrowed": 0, "baseline": correct["id"], "sellable": {}},
        }
        new = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "partial"}, json=extra
        ).json()
        assert new["status"] == "review", new
        second = "/external-facts/" + new["id"]
        assert c.put(second + "/confirmation", params=scope, json=DECIDE).status_code == 200
        with Session(database) as db:
            actual = book(db, "alice", aid)
            assert actual["positions"][0]["qty"] == 200 and actual["positions"][0]["cost"] == 10.045
            assert len(actual["trades"]) == 2 and actual["cash"] == 500
        calls = []
        monkeypatch.setattr("app.api.v1.external_facts.advance", calls.append)
        with Session(database) as db, db.begin():
            linked = ResonanceRun(
                owner="alice",
                mode="live",
                strategy="N4",
                account_id=aid,
                active_key="alice:live:N4",
                state=initial(100000),
            )
            db.add(linked)
            db.flush()
            rid = linked.id
        later = {
            **extra,
            "entries": [],
            "record_date": "2026-01-09",
            "broker": {**extra["broker"], "baseline": new["id"]},
        }
        newer = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "later"}, json=later
        ).json()
        newer_path = "/external-facts/" + newer["id"]
        assert c.put(newer_path + "/confirmation", params=scope, json=DECIDE).status_code == 200
        assert calls == [rid]
        late = {
            **extra,
            "record_date": "2026-01-06",
            "cash_balance": "102986",
            "entries": [
                {
                    **extra["entries"][0],
                    "external_id": "late-buy",
                    "financing_amount": "999",
                    "traded_at": "2026-01-06T09:35:00+08:00",
                    "available_quantity": 300,
                }
            ],
            "broker": {**extra["broker"], "baseline": newer["id"], "borrowed": 999, "debt": 5999},
        }
        for amount in (500, 1004, None):
            mixed = {
                **late,
                "entries": [{**late["entries"][0], "financing_amount": amount}],
                "broker": {**late["broker"], "borrowed": amount or 500},
            }
            assert (
                c.post(
                    "/external-facts/manual", headers={"Idempotency-Key": "mixed"}, json=mixed
                ).status_code
                == 422
            )
        conflict = {
            **late,
            "record_date": "2026-01-05",
            "entries": [{**late["entries"][0], "traded_at": "2026-01-05T09:35:00+08:00"}],
        }
        assert (
            c.post(
                "/external-facts/manual", headers={"Idempotency-Key": "conflict"}, json=conflict
            ).json()["status"]
            == "blocked"
        )
        late["entries"].append(
            {
                **late["entries"][0],
                "external_id": "late-cash",
                "financing_amount": "0",
                "available_quantity": 400,
            }
        )
        late["cash_balance"] = "101982"
        delayed = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "late"}, json=late
        ).json()
        assert delayed["status"] == "review" and delayed["warning_count"] == 1, delayed
        assert delayed["period_end"] == "2026-01-09" and calls == [rid]
        late_path = "/external-facts/" + delayed["id"]
        assert (
            c.put(
                late_path + "/confirmation",
                params=scope,
                json={**DECIDE, "acknowledge_differences": False},
            ).status_code
            == 409
        )
        assert c.put(late_path + "/confirmation", params=scope, json=DECIDE).status_code == 200
        assert calls == [rid, rid]
        with Session(database) as db:
            actual = book(db, "alice", aid)
            assert actual["as_of"] == "2026-01-09" and actual["trade_day"] == "2026-01-06"
            assert (
                actual["positions"][0]["qty"] == 400
                and actual["balance"] == 101982
                and actual["debt"] == 5999
            )
            assert len(actual["trades_by_day"]["2026-01-05"]) == 2 and len(actual["trades"]) == 2
            assert sorted(float(t["financing_amount"]) for t in actual["trades"]) == [0, 999]
            sessions = [date(2026, 1, i) for i in (5, 6, 7, 9)]
            timeline = daily_books(db, aid, actual, sessions)
            assert [timeline[d]["balance"] for d in sessions] == [102991, 101982, 101982, 101982]
            assert [timeline[d]["debt"] for d in sessions] == [5000, 5999, 5999, 5999]
            assert not timeline[sessions[1]]["broker"]["current"]
            assert timeline[sessions[-1]]["broker"]["current"]
        sale = {
            **late,
            "record_date": "2026-01-12",
            "cash_balance": "102476",
            "entries": [
                {
                    **late["entries"][0],
                    "side": "sell",
                    "financing_amount": "500",
                    "external_id": "sell-repay",
                    "traded_at": "2026-01-12T09:35:00+08:00",
                    "available_quantity": 200,
                }
            ],
            "broker": {**extra["broker"], "baseline": delayed["id"], "repaid": 500, "debt": 5499},
        }
        for amount in (499, 995):
            bad = {
                **sale,
                "entries": [{**sale["entries"][0], "financing_amount": amount}],
                "broker": {**sale["broker"], "repaid": max(500, amount)},
            }
            assert (
                c.post(
                    "/external-facts/manual", headers={"Idempotency-Key": "bad-repay"}, json=bad
                ).status_code
                == 422
            )
        repayment = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "repay"}, json=sale
        ).json()
        assert repayment["status"] == "review", repayment
        repay_path = "/external-facts/" + repayment["id"]
        assert c.put(repay_path + "/confirmation", params=scope, json=DECIDE).status_code == 200
        with Session(database) as db:
            actual = book(db, "alice", aid)
            assert actual["balance"] == 102476 and actual["debt"] == 5499
            original_loan = next(
                t for t in actual["trades_by_day"]["2026-01-06"] if t["external_id"] == "late-buy"
            )
            assert actual["trades"][0]["trade_ref"] and original_loan["trade_ref"]
        correction = {
            **late,
            "replaces_trade": original_loan["trade_ref"],
            "cash_balance": "102476",
            "entries": [{**late["entries"][0], "price": "10.99", "financing_amount": "1099"}],
            "broker": dict(
                baseline=repayment["id"], borrowed=1099, debt=5599, credit=1100, sellable={}
            ),
        }
        fixed = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "correct-loan"}, json=correction
        ).json()
        assert fixed["status"] == "review", fixed
        revision_path = "/external-facts/" + fixed["id"]
        assert c.put(revision_path + "/confirmation", params=scope, json=DECIDE).status_code == 200
        assert calls == [rid] * 4
        with Session(database) as db:
            current_book = book(db, "alice", aid)
            assert current_book["trades"] == actual["trades"]
            # 1 月 6 日至 9 日、9 日至 12 日各三天，总本金 5999→6099，每段利息 1.97→2.01。
            assert current_book["debt"] == 5599.08 and current_book["credit"] == 1100
            assert current_book["balance"] == 102476
            timeline = daily_books(db, aid, current_book, [*sessions, date(2026, 1, 12)])
            assert timeline[sessions[1]]["debt"] == 6099
            assert timeline[date(2026, 1, 12)]["debt"] == current_book["debt"]
        for source in (revision_path, repay_path, late_path, newer_path):
            assert (
                c.put(
                    source + "/reversal", params=scope, json={**DECIDE, "expected_version": 1}
                ).status_code
                == 200
            )
        assert calls == [rid] * 8
        assert (
            c.put(
                second + "/reversal", params=scope, json={**DECIDE, "expected_version": 1}
            ).status_code
            == 200
        )
        assert (
            c.put(
                url + "/reversal", params=scope, json={**DECIDE, "expected_version": 1}
            ).status_code
            == 200
        )
        with Session(database) as db:
            actual = book(db, "alice", aid)
            assert actual["debt"] == 0 and actual["positions"][0]["available"] == 0
        original = actual["trades"][0]
        assert original["external_id"] == "buy-a" and original["trade_ref"]
        replacement = dict(
            **scope,
            record_date="2026-01-06",
            replaces_trade=original["trade_ref"],
            cash_balance="97795",
            available_cash="97795",
            broker=dict(baseline=draft.json()["id"], debt=0, credit=0, sellable={}),
            entries=[
                {
                    **trade,
                    "traded_at": "2026-01-06T10:00:00+08:00",
                    "quantity": "200",
                    "price": "11",
                }
            ],
        )
        fix = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "correct"}, json=replacement
        ).json()
        assert fix["status"] == "review", fix
        current = "/external-facts/" + fix["id"]
        assert (
            c.put(current + "/withdraw", params=scope, json={"expected_version": 0}).status_code
            == 200
        )
        assert c.put(current + "/confirmation", params=scope, json=DECIDE).status_code == 409
        with Session(database) as db:
            assert not book(db, "alice", aid)["pending_report"]
        updated = c.post(
            "/external-facts/manual", headers={"Idempotency-Key": "correct-again"}, json=replacement
        ).json()
        assert updated["id"] == fix["id"] and updated["review_version"] == 2
        assert updated["status"] == "review"
        assert (
            c.put(
                current + "/confirmation", params=scope, json={**DECIDE, "expected_version": 2}
            ).status_code
            == 200
        )
        with Session(database) as db:
            changed = book(db, "alice", aid)
            assert list(changed["trades_by_day"]) == ["2026-01-06"]
            assert changed["trades"][0]["corrected"] and changed["positions"][0]["qty"] == 200
            assert changed["cash"] == 97795 and changed["positions"][0]["bought"] == "2026-01-06"
        assert (
            c.put(
                current + "/reversal", params=scope, json={**DECIDE, "expected_version": 3}
            ).status_code
            == 200
        )
        with Session(database) as db:
            assert book(db, "alice", aid)["trades"] == [original]
        undone = c.put(path + "/reversal", params=scope, json={**DECIDE, "expected_version": 1})
        assert undone.status_code == 200, undone.text
        with Session(database) as db:
            assert not book(db, "alice", aid)["positions"]


def test_冻结七策略逐日复核与任意区间(monkeypatch):
    use_historical_catalog(monkeypatch)
    from app.infrastructure.wealth_quant.series.resonance.history import FILE, FIRST, LAST, _decode
    from app.services.strategy_runtime.research import overview, replay, window

    data = _decode(FILE.read_bytes())
    full = overview(data, FIRST, LAST, 100000, "F极")
    buys = [f for f in full["run"]["fills"] if f["side"] == "买入"]
    assert {f["funding"] for f in buys} == {"现金买入", "融资买入"}
    assert len(full["runs"]) == len(codes_for(Family.RESONANCE))
    for item in full["runs"]:
        assert len(item["series"]) == 1563
        original = replay(data, item["strategy"], 100000, 0, len(data["dates"]), frozen=True)
        if item["strategy"].startswith("N"):
            assert [point[1] for point in item["series"]] == [d["equity"] for d in original["days"]]
        assert (
            max(
                abs(a["equity"] - b)
                for a, b in zip(original["days"], data["ledger"][item["strategy"]], strict=True)
            )
            < 0.06
        )
    short = overview(data, "2026-12-05", "2026-12-11", 50000, "F极")
    assert short["start"] == "2026-12-07"
    assert short["run"]["days"][0]["equity"] == 50000
    assert all(d["historical"] and d["replayed"] for d in short["run"]["days"])
    assert all(f["day"] > "2026-12-07" for f in short["run"]["fills"])
    for bounds in [(LAST, FIRST), ("2019-01-01", LAST), ("2026-12-05", "2026-12-06")]:
        with pytest.raises(FeedError):
            window(data, *bounds)
    with pytest.raises(FeedError):
        _decode(b"bad")


def test_回放禁用来源时拒绝读取(monkeypatch):
    from app.infrastructure.wealth_quant.series.resonance import history as history

    monkeypatch.setattr(history, "enabled_tushare_source", lambda: None)
    with pytest.raises(FeedError, match="未授权"):
        history.history_version()


def test_运行中调整与重算不改写原信号或成交():
    from app.domain.resonance_controls import Intervention, adjust, effective

    item = run()
    item.mode = "live"
    actual = dict(cash=100000, positions=[])
    feed = Feed()
    item.state = process(item, feed, feed.days[0], actual)
    signal = item.state["signals"][0]
    command = dict(version=1, reason="测试", symbol=signal["symbol"], due=signal["due"])
    cmd = Intervention(**command, action="adjust", qty=100, limit=10)
    item.state["changes"] = {signal["symbol"]: adjust(item.state, cmd)}
    assert effective(item.state)[0]["qty"] == 100
    assert item.state["days"][0]["signals"][0]["qty"] == 9500
    assert process(item, feed, feed.days[0], actual)["changes"] == item.state["changes"]
    for qty, limit in [(10500, 10), (33, 9), (100, 11), (100, 9.111)]:
        with pytest.raises(ValueError):
            adjust(item.state, Intervention(**command, action="adjust", qty=qty, limit=limit))
    changed = process(item, feed, feed.days[0], dict(actual, cash=90000))
    assert changed["review_changes"] and not effective(changed)
    item.state = dict(changed, rebuild=True, rules={"budget": 50})
    item.state = process(item, feed, feed.days[0], actual)
    assert effective(item.state)[0]["qty"] == 4700
    assert len(item.state["days"]) == 1 and len(item.state["revisions"]) == 2
    item.state.update(rebuild=True, rules={"budget": 0})
    item.state = process(item, feed, feed.days[0], actual)
    assert not item.state["signals"] and "暂停开仓" in item.state["reason"]
    actual["positions"] = [dict(stock, cost=11, bought="2026-12-10", qty=500)]
    item.state = process(item, feed, feed.days[0], actual)
    assert item.state["signals"][0]["side"] == "卖出"
    item.state.update(rebuild=True, rules={"budget": 0, "loss": 12, "days": 2})
    item.state = process(item, feed, feed.days[0], actual)
    assert not item.state["signals"]
    item.state["changes"] = {
        signal["symbol"]: adjust(item.state, Intervention(**command, action="exit", qty=200))
    }
    assert effective(item.state)[0]["qty"] == 200
    item.state = process(item, feed, feed.days[1], actual)
    assert "changes" not in item.state and item.state["signals"][0]["reason"] == "持仓到期"
    assert item.state["fills"] == []


def test_实盘人工干预权限冲突与可恢复性(database, monkeypatch):
    use_historical_catalog(monkeypatch)
    app = FastAPI()
    app.include_router(resonance.router)
    app.include_router(portfolios)
    who = User(id="alice", roles=[Role(code="trader")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    refresh = []
    monkeypatch.setattr(resonance, "advance", refresh.append)
    monkeypatch.setattr(resonance, "now_china", lambda: datetime(2026, 12, 10, 19))
    with TestClient(app) as c:

        def account(name):
            return c.post(
                "/portfolios/actual",
                json=dict(name=name, base_currency="CNY", account=dict(name=name, currency="CNY")),
            ).json()["account"]["id"]

        a, b, d = account("专用一"), account("专用二"), account("专用三")
        url = "/resonance"
        rid = c.post(url, json=dict(strategy="N4", mode="live", account_id=a)).json()["id"]
        c.post(url, json=dict(strategy="F中", mode="live", account_id=b))
        with Session(database) as db, db.begin():
            row = db.get(ResonanceRun, rid)
            row.state = process(row, Feed(), Feed.days[0], dict(cash=100000, positions=[]))
            from app.models import Account

            db.get(Account, a).available_cash = 100000
            db.get(Account, a).cash_balance = 100000

        def get():
            return c.get(url + "?mode=live&identity=" + rid).json()["run"]

        path = f"{url}/{rid}/intervene"
        version = get()["version"]

        def update(action, status=200, **extra):
            nonlocal version
            result = c.post(
                path, json={"action": action, "version": version, "reason": "人工核对", **extra}
            )
            assert result.status_code == status, result.text
            if status == 200:
                version = result.json()["version"]

        sig = dict(symbol="600000.SH", due="2026-12-11")
        update("adjust", qty=100, limit=9, **sig)
        assert get()["signals"][0]["qty"] == 100
        adjusted = get()
        assert adjusted["days"][-1]["execution"][0]["qty"] == 100
        assert adjusted["days"][-1]["signals"][0]["qty"] == 9500
        with Session(database) as db:
            saved_run = db.get(ResonanceRun, rid)
            tomorrow = process(saved_run, Feed(), Feed.days[1], resonance.book(db, who.id, a))
            assert tomorrow["days"][0]["execution"][0]["limit"] == 9 and not tomorrow.get("changes")
        update("skip", 409, version=version - 1, **sig)
        update("skip", **sig)
        assert not get()["signals"] and get()["original"]
        assert get()["days"][-1]["execution"] == []
        update("restore", **sig)
        assert get()["signals"][0]["qty"] == 9500
        assert get()["days"][-1]["execution"] == get()["original"]
        update("pause", 422, reason=" ")
        update("pause")
        assert get()["paused"] and not get()["signals"]
        assert c.post(f"{url}/{rid}/refresh").status_code == 409
        before_count = len(refresh)
        other = c.post(url + "/refresh-active?mode=live").json()
        assert len(other) == 1 and rid not in other and refresh[before_count:] == other
        assert c.post(url + "/refresh-active?mode=paper").status_code == 422
        after_sync = len(refresh)
        update("skip", 409, **sig)
        opts = dict(strategy="F极", account_id=d, rules=dict(loss=4, take=2, budget=0, days=5))
        update("configure", 409, **dict(opts, account_id=b))
        update("configure", 409, **dict(opts, strategy="F中"))
        update("configure", 422, **dict(opts, account_id="wrong"))
        update("configure", 422, **dict(opts, rules=dict(budget=200)))
        update("configure", **opts)
        saved = get()
        assert saved["actual"]["account"] == "专用三" and saved["strategy"] == "F极"
        assert not saved["signals"] and saved["days"][0]["signals"][0]["qty"] == 9500
        assert saved["interventions"][-1]["before"]["account_id"] == a
        assert len(refresh) == after_sync
        update("resume")
        assert refresh[-1] == rid and get()["rebuild"]
        assert len(get()["interventions"]) == 6
        who.id = "bob"
        update("pause", 404)
        who.id = "alice"
        who.roles = []
        update("pause", 403)
        who.roles = [Role(code="admin")]
        assert c.post(f"{url}/{rid}/stop?version={version - 1}").status_code == 409
        assert c.post(f"{url}/{rid}/stop?version={version}").status_code == 200
        update("resume", 404)
        archived = get()
        assert not archived["active"]
        new = c.post(
            path,
            json=dict(
                version=archived["version"], reason="误操作后重新启动", action="restart", **opts
            ),
        )
        assert new.status_code == 200, new.text
        assert new.json()["id"] != rid and get() == archived
        started = c.get(url + "?mode=live&identity=" + new.json()["id"]).json()["run"]
        assert started["rules"]["loss"] == 4 and not started["days"] and not started["signals"]


def test_实盘现金与融资上限和同日可卖变化():
    item = run()
    item.mode = "live"
    actual = dict(
        cash=2000, balance=100000, debt=10000, credit=3500, positions=[], broker={"current": True}
    )
    item.state = process(item, Feed(), Feed.days[0], actual)
    assert item.state["equity"] == 90000 and item.state["signals"][0]["qty"] == 100
    item.strategy = "F中"
    item.state = initial(100000)
    actual["broker"] = None
    item.state = process(item, Feed(), Feed.days[0], actual)
    assert not item.state["signals"] and "核对" in item.state["reason"]
    actual["broker"] = {"current": True}
    item.state = process(item, Feed(), Feed.days[0], actual)
    assert item.state["signals"][0]["qty"] == 400
    assert item.state["signals"][0]["funding"] == "分笔买入"
    actual["debt"] = 40000
    item.state = process(item, Feed(), Feed.days[0], actual)
    assert item.state["equity"] == 60000 and item.state["signals"][0]["qty"] == 100
    actual["positions"] = [dict(stock, cost=11, qty=500, available=0, bought="2026-12-10")]
    item.state = process(item, Feed(), Feed.days[0], actual)
    assert not item.state["signals"]
    actual["positions"][0]["available"] = 200
    item.state = process(item, Feed(), Feed.days[0], actual)
    assert item.state["signals"][0]["qty"] == 200


def test_补录按成交日计龄从确认时重算不伪造成交(monkeypatch):
    now = [datetime(2026, 12, 10, 18)]
    monkeypatch.setattr("app.services.strategy_runtime.tracking.now_china", lambda: now[0])
    item = run()
    item.mode = "live"
    item.account_id = "a"
    feed = Feed()
    item.state = process(item, feed, feed.days[0], dict(positions=[], cash=100000))
    now[0] = datetime(2026, 12, 14, 18)
    item.state = process(item, feed, feed.days[2], dict(positions=[], cash=100000))
    prior = item.state["days"][-1]
    now[0] = datetime(2026, 12, 15, 11)
    actual = dict(
        cash=98400,
        positions=[dict(stock, qty=100, cost=11, bought="2026-12-11", available=100)],
        posting="p",
        confirmed_at="2026-12-14T17:00:00+08:00",
        trade_day="2026-12-11",
        trades_by_day={"2026-12-11": []},
    )
    item.state = process(item, feed, feed.days[2], actual)
    assert (
        item.state["revisions"][-1] == prior
        and item.state["days"][0]["signals"][0]["side"] == "买入"
    )
    assert item.state["positions"][0]["age"] == 2 and not item.state["fills"]
    assert (
        item.state["signals"][0]["due"] == "2026-12-15"
        and item.state["signals"][0]["side"] == "卖出"
    )
    assert item.state["sync_basis"]["posting"] == "p"
    assert process(item, feed, feed.days[2], actual) == item.state
    sold = {**actual, "positions": [], "posting": "p2", "cash": 99400}
    result = process(item, feed, feed.days[2], sold)
    assert result["days"][-1]["issued_at"] == prior["recorded"]
    assert result["days"][-1]["issued"] == prior["signals"]
    assert not result["positions"] and not result["signals"] and not result["pending_exits"]


def test_本金调整与融资限额沿用和冲销(database, monkeypatch):
    use_historical_catalog(monkeypatch)
    from app.api.v1.external_facts import router
    from app.services.strategy_runtime.tracking import book
    from tests.test_external_facts import DECIDE, OPENING

    app = FastAPI()
    app.include_router(router)
    app.include_router(portfolios)
    app.dependency_overrides[get_current_user] = lambda: User(
        id="alice", roles=[Role(code="admin")]
    )

    def session():
        with Session(database, autoflush=False) as db:
            yield db

    app.dependency_overrides[get_db] = session
    with TestClient(app) as c:
        created = c.post(
            "/portfolios/actual",
            json=dict(
                name="资金测试", base_currency="CNY", account=dict(name="资金户", currency="CNY")
            ),
        ).json()
        pid, aid = created["portfolio"]["id"], created["account"]["id"]
        scope = dict(portfolio_id=pid, account_id=aid)
        assert (
            c.post(
                f"/portfolios/{pid}/actual-accounts/{aid}/opening-facts",
                headers={"Idempotency-Key": "opening"},
                json={**OPENING, "holdings": []},
            ).status_code
            == 201
        )

        def account():
            with Session(database) as db:
                return book(db, "alice", aid)

        def post(key, day, amount, balance, **options):
            prior = account()
            date = f"2026-01-{day:02d}"
            entries = (
                [
                    dict(
                        kind="cash_flow",
                        cash_flow_type="deposit" if amount > 0 else "withdrawal",
                        external_id=key,
                        occurred_at=date + "T08:30:00+08:00",
                        amount=abs(amount),
                    )
                ]
                if amount
                else []
            )
            draft = c.post(
                "/external-facts/manual",
                headers={"Idempotency-Key": key},
                json={
                    **scope,
                    "record_date": date,
                    "cash_balance": balance,
                    "available_cash": balance,
                    "entries": entries,
                    "broker": {
                        "baseline": prior["batch"],
                        "debt": 0,
                        "credit": 30000,
                        "sellable": {},
                        **options,
                    },
                },
            ).json()
            assert draft["status"] == "review", draft
            assert account() == {**prior, "pending_report": True, "pending_id": draft["id"]}
            path = "/external-facts/" + draft["id"]
            assert c.put(path + "/confirmation", params=scope, json=DECIDE).status_code == 200
            return path

        post("cap", 5, 0, 100000, financing_limit=30000)
        from app.services.strategy_runtime import tracking as service

        class January(Feed):
            days = [date(2026, 1, i) for i in (5, 6, 7, 8, 9)]

            def select(self, code, day):
                return [dict(stock, weight=1)], "筛选"

        item = run()
        item.account_id = aid
        now = datetime(2026, 1, 5, 19)
        item.created_at = now
        monkeypatch.setattr(service, "CloseFeed", lambda *_: January())
        monkeypatch.setattr(service, "now_china", lambda: now)

        def sync(cut):
            with Session(database) as db:
                item.state, _ = service.sync_confirmed(db, item, date(2026, 1, cut), account())

        sync(5)
        qty = item.state["signals"][0]["qty"]
        now = datetime(2026, 1, 6, 8, 40)
        post("deposit", 6, 20000, 120000)
        assert account()["net_flow"] == 20000 and account()["financing_limit"] == 30000
        sync(5)
        assert item.state["signals"][0]["qty"] > qty
        assert item.state["days"][-1]["equity"] == 100000
        now = datetime(2026, 1, 6, 19)
        sync(6)
        assert item.state["days"][-1]["equity"] == 120000
        before = item.state["signals"]
        now = datetime(2026, 1, 7, 11)
        post("withdraw", 7, -5000, 115000)
        sync(6)
        assert (
            item.state["signals"] == before and item.state["awaiting_close"]["day"] == "2026-01-07"
        )
        now = datetime(2026, 1, 7, 19)
        sync(7)
        assert item.state["signals"][0]["qty"] < before[0]["qty"]
        assert item.state["days"][-1]["equity"] == 115000
        post("loan", 8, 0, 125000, borrowed=10000, debt=10000)
        assert account()["net_flow"] == 15000 and account()["credit"] == 20000
        lowered = post("lower", 8, 0, 125000, debt=10000, credit=0, financing_limit=5000)
        assert account()["credit"] == 0 and account()["debt"] == 10000
        assert [entry["limit"] for entry in account()["limits"]] == [5000, 30000]
        assert (
            c.put(
                lowered + "/reversal", params=scope, json={**DECIDE, "expected_version": 1}
            ).status_code
            == 200
        )
        assert account()["credit"] == 20000 and account()["financing_limit"] == 30000
        assert account()["balance"] == 125000
        assert account()["broker"]["credit"] == 30000
        assert [entry["limit"] for entry in account()["limits"]] == [30000]
        post("late", 6, 1000, 126000, debt=10000)
        assert account()["net_flow"] == 16000 and account()["as_of"] == "2026-01-08"
        now = datetime(2026, 1, 8, 19)
        sync(8)
        assert [r["equity"] for r in item.state["days"]] == [100000, 121000, 116000, 116000]
        assert item.state["signal_replay"]["start"] == "2026-01-06"
        assert "2026-01-06" not in account()["report_days"]
        assert "2026-01-07" not in account()["report_days"]
        from app.services.strategy_runtime.journal import daily_books

        dates = [date(2026, 1, d) for d in (5, 6, 7, 8)]
        with Session(database) as db:
            timeline = daily_books(db, aid, account(), dates)
        assert [(v["balance"], v["net_flow"], v["debt"]) for v in timeline.values()] == [
            (100000, 0, 0),
            (121000, 21000, 0),
            (116000, 16000, 0),
            (126000, 16000, 10000),
        ]


def test_实盘只借上限扣除已有负债后的金额():
    item = run()
    item.mode = "live"
    item.strategy = "F中"
    actual = dict(
        balance=100000,
        cash=2000,
        debt=10000,
        credit=70000,
        financing_limit=13000,
        positions=[],
        broker={"current": True},
    )
    state = process(item, Feed(), Feed.days[0], actual)
    assert state["signals"][0]["qty"] == 300
    assert state["signals"][0]["parts"] == [
        dict(qty=100, funding="现金买入"),
        dict(qty=200, funding="融资买入"),
    ]
    actual["financing_limit"] = 0
    item.state = state
    assert process(item, Feed(), Feed.days[0], actual)["signals"][0]["qty"] == 100


def test_融资上限按权益及券商额度取低值():
    from app.domain.strategy_kernel import financing_room

    assert financing_room(100000, 10000, 80000, None) == 40000
    assert financing_room(100000, 10000, 80000, 25000) == 15000
    assert financing_room(100000, 10000, 8000, 25000) == 8000
    assert financing_room(100000, 10000, 80000, 0) == 0
    assert financing_room(100000, 10000, 80000, 5000) == 0


def test_旧计划不能用现金和借款凑一笔买入():
    state = initial(100000)
    state["cash"] = 60000
    state["signals"] = [dict(stock, qty=8000, side="买入", due="2026-12-11", limit=11)]
    match(state, "2026-12-11", {stock["symbol"]: dict(open=10, upper=11, lower=9)}, True)
    assert state["cash"] == 60000 and state["debt"] == 0 and not state["positions"]
    assert state["fills"][0]["status"] == "整笔融资额度不足"


def test_同股两笔买入合并成本且仅计算融资单的负债():
    from app.domain.resonance import fund_orders
    from app.domain.resonance_controls import Intervention, adjust

    state = initial(10000)
    order = dict(stock, qty=1300, side="买入", limit=10.5, due="2026-12-11")
    state.update(signals=fund_orders([order], 10000, 5000), due=order["due"])
    assert len(state["signals"]) == 1
    plan = state["signals"][0]
    assert plan["parts"] == [dict(qty=900, funding="现金买入"), dict(qty=400, funding="融资买入")]
    cmd = Intervention(
        action="adjust", version=1, due=order["due"], symbol=order["symbol"], qty=800, reason="调整"
    )
    smaller = adjust(state, cmd)
    assert smaller["funding"] == "现金买入" and "parts" not in smaller
    match(state, order["due"], {order["symbol"]: dict(open=10, upper=11, lower=9)}, True)
    assert len(state["positions"]) == 1 and len(state["fills"]) == 2
    lot = state["positions"][0]
    fees = sum(f["fee"] for f in state["fills"])
    assert lot["qty"] == 1300 and lot["cost"] == pytest.approx((13013 + fees) / 1300)
    assert state["cash"] == pytest.approx(10000 - 9009 - fees) and state["debt"] == 4004
    assert not fund_orders([dict(order, symbol="688001.SH")], 1500, 1500)


def test_实盘直接建账与启动共同提交并隔离冲突(database, monkeypatch):
    use_historical_catalog(monkeypatch)
    from sqlalchemy import update

    from app.models import Instrument
    from app.models.portfolio_opening import PortfolioOpeningFact
    from tests.test_external_facts import seed_instruments

    with Session(database) as db, db.begin():
        seed_instruments(db)
        db.execute(
            update(Instrument)
            .where(Instrument.symbol == "SAMPLE-CN-STOCK")
            .values(symbol="600000.SH")
        )
    app = FastAPI()
    app.include_router(resonance.router)
    who = User(id="alice", roles=[Role(code="trader")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with Session(database, autoflush=False) as db:
            yield db

    app.dependency_overrides[get_db] = session
    jobs = []
    monkeypatch.setattr(resonance, "advance", jobs.append)
    with TestClient(app) as client:
        seed = dict(cash="123456.78", confirmed=True)
        req = dict(mode="live", strategy="N4", opening=seed)

        def start(**changes):
            return client.post("/resonance", json={**req, **changes})

        def data():
            return client.get("/resonance?mode=live").json()

        assert start(mode="paper").status_code == 422
        assert start(account_id="other").status_code == 422
        assert start(opening={**seed, "confirmed": False}).status_code == 422
        assert start(opening={**seed, "available": "140000"}).status_code == 422
        assert not data()["accounts"]
        assert start(opening={**seed, "start_on": "9999-01-01"}).status_code == 422
        result = start(opening={**seed, "start_on": "2026-01-10"})
        assert result.status_code == 200, result.text
        item = data()["run"]
        assert item["start_on"] == "2026-01-10" and item["opening_flow"] == 0
        with Session(database) as db:
            fact = db.query(PortfolioOpeningFact).filter_by(account_id=item["account_id"]).one()
            assert fact.effective_on == date(2026, 1, 9)
        assert item["actual"]["cash"] == 123456.78 and item["capital"] == 123456.78
        assert start().status_code == 409
        assert len(data()["accounts"]) == 1
        second = start(strategy="F中", opening={**seed, "credit": "20000", "debt": "1000"})
        assert second.status_code == 200, second.text
        actual = client.get("/resonance?mode=live&identity=" + second.json()["id"]).json()["run"][
            "actual"
        ]
        assert actual["credit"] == 20000 and actual["debt"] == 1000 and actual["broker"]["current"]
        assert len(jobs) == len(data()["accounts"]) == 2
        position = dict(
            symbol="600000", bought="2026-01-05", qty=100, cost="10.23", price="10.25", available=80
        )
        prior = dict(**seed, stocks=[position], start_on=position["bought"])
        assert start(strategy="N中", opening=prior).status_code == 422
        third = start(strategy="N中", opening={**seed, "stocks": [position]})
        assert third.status_code == 200, third.text
        holding = client.get("/resonance?mode=live&identity=" + third.json()["id"]).json()["run"][
            "actual"
        ]["positions"][0]
        assert (holding["symbol"], holding["qty"], holding["cost"], holding["available"]) == (
            "600000.SH",
            100,
            10.23,
            80,
        )
        who.roles = []
        assert start(strategy="N稳").status_code == 403
        assert len(data()["accounts"]) == 3


def test_回放按交易日补齐且冻结研究账本不外推(database, monkeypatch):
    use_historical_catalog(monkeypatch)
    from types import SimpleNamespace

    from app.infrastructure.wealth_quant.series.resonance.history import FILE, _decode
    from app.services.strategy_runtime.research import overview
    from app.services.strategy_runtime.resonance import publication as updates

    base = _decode(FILE.read_bytes())
    source = SimpleNamespace(key="source-1")
    monkeypatch.setattr(updates, "history_version", lambda: base)
    monkeypatch.setattr(updates, "enabled_tushare_source", lambda: source)

    class Daily(Feed):
        days = [date(2026, 12, i) for i in (11, 14, 15, 16)]
        missing = True

        def __init__(self, start, end):
            self.source = source
            self.proof = sha256()

        def rows(self, key, **params):
            if self.missing and params["end_date"] == "20261215":
                return []
            return [dict(trade_date=params["end_date"], close=4000)]

        def panel(self, d):
            return {stock["symbol"]: stock}

        def suspended(self, d):
            return set()

        def select(self, code, d):
            return ([dict(stock, weight=1)] if d.day == 14 else []), "筛选"

    monkeypatch.setattr(updates, "CloseFeed", Daily)
    monkeypatch.setattr(updates, "market_data_cutoff", lambda: date(2026, 12, 13))
    with Session(database) as db:
        assert updates.update_history_days(db) == 0
        monkeypatch.setattr(updates, "market_data_cutoff", lambda: date(2026, 12, 15))
        with pytest.raises(FeedError, match="上证指数"):
            updates.update_history_days(db)
        assert updates.current_history(db)["dates"][-1] == "2026-12-14"
        Daily.missing = False
        assert updates.update_history_days(db) == 1
        assert updates.update_history_days(db) == 0
        data = updates.current_history(db)
        assert base["dates"][-1] == "2026-12-11"
        result = overview(data, "2026-12-14", "2026-12-15", 100000, "N4")
        assert len(result["runs"]) == len(codes_for(Family.RESONANCE)) and not result["original"]
        assert len(result["benchmark"]) == 2
        assert result["run"]["days"][0]["signals"][0]["qty"] == 9500
        assert [f["day"] for f in result["run"]["fills"]] == ["2026-12-15"]
        assert result["run"]["due"] == "2026-12-16"
        source.key = "source-2"
        assert updates.current_history(db)["dates"] == base["dates"]
        monkeypatch.setattr(updates, "enabled_tushare_source", lambda: None)
        with pytest.raises(FeedError):
            updates.current_history(db)


def test_全部策略可以独立空仓建账不依赖首份信号(database, monkeypatch):
    from app.domain.dividend_manual import uses_margin

    app = FastAPI()
    app.include_router(resonance.router)
    who = User(id="alice", roles=[Role(code="trader")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with Session(database, autoflush=False) as db:
            yield db

    app.dependency_overrides[get_db] = session
    jobs = []
    monkeypatch.setattr(resonance, "enabled_tushare_source", lambda: None)
    monkeypatch.setattr(resonance, "advance", jobs.append)
    codes = strategy_core.published_codes()
    with TestClient(app) as c:
        for i, code in enumerate(codes):
            cash = (
                "50000"
                if code in dividend_rules.G4_VARIANTS
                else ["0.01", "123456.78", "8888.1234"][i % 3]
            )
            payload = dict(
                mode="live",
                strategy=code,
                opening=dict(cash=cash, confirmed=True, start_on="2026-01-03"),
            )
            response = c.post("/resonance", json=payload)
            assert response.status_code == 200, (code, response.text)
            run = c.get("/resonance?mode=live&identity=" + response.json()["id"]).json()["run"]
            assert run["start_on"] == "2026-01-03"
            assert run["capital"] == run["actual"]["cash"] == float(cash)
            assert not run["actual"]["positions"] and not run["days"] and not run["signals"]
            assert run["actual"]["credit"] == run["actual"]["debt"] == 0
            if uses_margin(code):
                assert run["actual"]["broker"]["current"]
        assert len(set(jobs)) == len(codes)


@pytest.mark.parametrize(
    "code", [code for code, family in HISTORICAL.items() if family is not Family.DIVIDEND]
)
@pytest.mark.parametrize("moment", ["12T12:00", "14T09:24", "14T09:25", "14T14:00", "14T18:00"])
def test_首次计划统一等待未过期的开盘(code, moment, monkeypatch):
    now = datetime.fromisoformat("2026-12-" + moment + "+08:00")
    item, feed = _cash_run(code, now, monkeypatch)
    actual = dict(cash=100000, positions=[], balance=100000)
    cut = date(2026, 12, 14 if now.hour >= 17 else 11)
    state = process(item, feed, cut, actual)
    if "14T09:25" <= moment < "14T17:00":
        assert not state["days"] and not state["signals"] and not state.get("first_day")
    else:
        assert len(state["days"]) == 1
        assert state["due"] == ("2026-12-15" if now.hour >= 17 else "2026-12-14")


def test_首日成交更正重取买入日复权基准():
    from types import SimpleNamespace

    from app.infrastructure.wealth_quant.series.ddr.original import restore_entries

    symbol = "600000.SH"

    def rows(key, trade_date):
        assert (key, trade_date) == ("adj_factor", "20260105")
        return [{"ts_code": symbol, "adj_factor": 1.5}]

    frame = dict(day="2026-01-08")
    state = dict(days=[], positions=[dict(symbol=symbol, bought="2026-01-05")])
    actual = dict(
        trades_by_day={
            "2026-01-05": [
                dict(symbol="600000", side="买入", qty=q, price=p)
                for q, p in [(100, 10), (200, 13)]
            ]
        }
    )
    restore_entries(SimpleNamespace(rows=rows), state, frame, actual)
    assert frame["restored_entries"][symbol] == (12, 18)


def test_更正只更新对应红利持仓的成本():
    from app.services.strategy_runtime.dividend.reference import decision, trade_basis

    symbol = "600000.SH"
    trade = dict(symbol=symbol, side="买入", qty=100, price=10, fee=5)
    actual = dict(trades_by_day={"2026-01-05": [trade]})
    day = "2026-01-06"
    prior = dict(
        day=day,
        selection={"rebalance": "1"},
        trade_basis=trade_basis(actual, day),
        stock_costs={symbol: 1005, "600001.SH": 900},
    )
    trade["price"] = 11
    state = dict(
        days=[prior],
        positions=[
            dict(symbol=symbol, qty=100, cost=11.05),
            dict(symbol="600001.SH", qty=100, cost=10),
        ],
    )
    _, costs = decision("DIV-G4-C", state, {"rebalance": "1"}, {}, actual, "2026-01-07")
    assert costs == {symbol: 1105, "600001.SH": 900}


@pytest.mark.parametrize(
    "code,now,expected,kind",
    [
        ("N4", "2026-12-11T08:30", "2026-12-11T17:10", "close"),
        ("F攻", "2026-12-11T18:10", "2026-12-11T19:10", "close"),
        ("N稳", "2026-12-11T21:10", "2026-12-14T17:10", "close"),
        ("DIV-G4-J40", "2026-12-12T20:30", "2026-12-14T08:40", "auction"),
        ("DIV-P12-M", "2026-12-14T09:05", "2026-12-14T09:10", "auction"),
        ("DIV-G4-HF", "2026-12-14T09:12", "2026-12-14T09:14", "auction"),
        ("DDR-M-R1", "2026-12-14T00:40+00:00", "2026-12-14T08:50", "auction"),
        ("DDR-M-A1", "2026-12-14T08:50", "2026-12-14T09:00", "auction"),
        ("DIV-G4-C", "2026-12-14T09:00", "2026-12-14T09:02", "auction"),
        ("DDR-M-A1", "2026-12-14T09:15", "2026-12-14T09:16", "auction"),
    ],
)
def test_实盘信号时间按策略和北京时间选择下个调度点(monkeypatch, code, now, expected, kind):
    use_historical_catalog(monkeypatch)
    monkeypatch.setattr(resonance, "now_china", lambda: datetime.fromisoformat(now))
    recorded = "2026-12-10T18:10:12+08:00"
    run = ResonanceRun(
        mode="live",
        strategy=code,
        account_id="a",
        active_key="active",
        state=dict(days=[dict(recorded=recorded)], checked=now, error="本次检查失败"),
    )
    timing = resonance.summary(run)["signal_timing"]
    assert timing["updated_at"] == recorded
    assert timing["next_at"] == expected + ":00+08:00"
    assert timing["next_kind"] == kind
    run.state["paused"] = True
    assert resonance.signal_timing(run)["next_at"] is None
    run.state = dict(days=[])
    run.active_key = None
    assert resonance.signal_timing(run)["next_at"] is None
    assert resonance.signal_timing(run)["updated_at"] is None


def test_逐日补算保留原计划并按成交日重算后续卖出(database, monkeypatch):
    from app.services.strategy_runtime.tracking import reconcile_days

    live = run()
    live.account_id = "a"
    first, second, third, _ = Feed.days
    empty = dict(cash=100000, positions=[], trades_by_day={}, report_days=[])
    live.state = process(live, Feed(), first, empty)
    monkeypatch.setattr(
        "app.services.strategy_runtime.tracking.now_china", lambda: datetime(2026, 12, 14, 19)
    )
    with Session(database) as db:
        live.state = reconcile_days(db, live, Feed(), third, empty)
        assert [r["day"] for r in live.state["days"]] == list(map(str, Feed.days[:3]))
        assert live.state["days"][1]["backfilled"]
        assert not live.state["signals"]
        bought = dict(
            cash=98995,
            positions=[dict(stock, qty=100, available=100, cost=10.05, bought=str(second))],
        )
        monkeypatch.setattr(
            "app.services.strategy_runtime.journal.daily_books", lambda *_: {second: bought}
        )
        live.state["changes"] = {stock["symbol"]: None}
        live.state["days"][-1]["execution"] = []
        changed = reconcile_days(db, live, Feed(), third, bought, second)
        assert not changed.get("changes") and not changed.get("review_changes")
        assert all("execution" not in r for r in changed["days"][1:])
        assert changed["days"][0] == live.state["days"][0]
        assert changed["days"][1]["issued"] == []
        for row in changed["days"][1:]:
            assert row["signals"][0]["side"] == "卖出"
            assert row["signals"][0]["qty"] == 100
        assert not live.state["signals"]
        live.state = changed
        monkeypatch.setattr(
            "app.services.strategy_runtime.journal.daily_books", lambda *_: {second: empty}
        )
        restored = reconcile_days(db, live, Feed(), third, empty, second)
        assert all(not r["signals"] for r in restored["days"][1:])
        assert restored["days"][1]["backfilled"]
        assert restored["signal_replay"]["count"] == 2


def test_逐日补算中断不发布部分结果(database, monkeypatch):
    from copy import deepcopy

    from app.services.strategy_runtime.tracking import reconcile_days

    live = run()
    live.account_id = "a"
    first, _, third, _ = Feed.days
    empty = dict(cash=100000, positions=[], trades_by_day={}, report_days=[])
    live.state = process(live, Feed(), first, empty)
    before = deepcopy(live.state)
    feed = Feed()

    def select(code, day):
        if day == third:
            raise FeedError("缺少收盘行情")
        return [], "无候选"

    monkeypatch.setattr(feed, "select", select)
    with Session(database) as db, pytest.raises(FeedError, match="2026-12-14 重算中断"):
        reconcile_days(db, live, feed, third, empty, first)
    assert live.state == before


@pytest.mark.parametrize("code", BENCHMARKS)
@pytest.mark.parametrize("intraday", [False, True])
def test_补录后保留后续清仓再买与部分卖出并可再次更正(database, monkeypatch, intraday, code):
    from app.services.strategy_runtime.journal import affected_day
    from app.services.strategy_runtime.tracking import book, reconcile_days, sync_confirmed
    from tests.test_external_facts import DECIDE

    class January(Feed):
        days = [date(2026, 1, i) for i in (5, 6, 7, 8, 9)]

    item = run()
    item.strategy = code
    item.created_at = datetime(2026, 1, 5)
    monkeypatch.setattr("app.services.strategy_runtime.tracking.CloseFeed", lambda *_: January())
    now = [datetime(2026, 1, 5, 19)]
    monkeypatch.setattr("app.services.strategy_runtime.tracking.now_china", lambda: now[0])
    with cash_account(database) as (client, scope, symbol):
        item.account_id = scope["account_id"]
        baseline = None

        def record(day, side, qty, price, cash, held, key, ref=None, affected=None):
            nonlocal baseline
            time = "09:40" if key in ("late", "fix", "move") else "10:00"
            entry = dict(
                kind="trade",
                market="CN",
                symbol=symbol,
                side=side,
                quantity=str(qty),
                price=str(price),
                external_id="late" if ref else key,
                traded_at=f"2026-01-0{day}T{time}:00+08:00",
            )
            draft = client.post(
                "/external-facts/manual",
                headers={"Idempotency-Key": key},
                json={
                    **scope,
                    "record_date": f"2026-01-0{day}",
                    "entries": [entry],
                    "cash_balance": str(cash),
                    "available_cash": str(cash),
                    "replaces_trade": ref,
                    "broker": dict(baseline=baseline, debt="0", credit="0", sellable={}),
                },
            ).json()
            assert draft["status"] == "review", draft
            baseline = draft["id"]
            result = client.put(
                f"/external-facts/{baseline}/confirmation", params=scope, json=DECIDE
            )
            assert result.status_code == 200, result.text
            with Session(database) as db:
                actual = book(db, "alice", item.account_id)
                assert sum(p["qty"] for p in actual["positions"]) == held
                if held:
                    assert actual["positions"][0]["next_available"] == held
                    assert actual["positions"][0]["available"] == (0 if day == now[0].day else held)
                changed = affected_day(
                    db, item.account_id, item.state.get("basis", {}).get("posting")
                )
                assert changed == date(2026, 1, affected or day)
                cut = date(2026, 1, 7) if now[0].hour < 17 else now[0].date()
                item.state, _ = sync_confirmed(db, item, cut, actual)
            return actual

        for day, side, cash, held in [
            (5, "buy", 98970, 100),
            (6, "sell", 100000, 0),
            (7, "buy", 98970, 100),
            (8, "sell", 100000, 0),
        ]:
            now[0] = datetime(2026, 1, day, 11 if intraday and day == 8 else 19)
            record(day, side, 100, "10.30", cash, held, str(day))
        assert all(not r["signals"] for r in item.state["days"])
        assert not item.state.get("revisions")
        from unittest.mock import patch

        from app.services.strategy_runtime import journal as resonance_journal

        with patch.object(
            resonance_journal, "daily_books", wraps=resonance_journal.daily_books
        ) as rebuild:
            late = record(5, "buy", 200, 9, 98200, 200, "late")
        assert rebuild.call_count == 1
        assert rebuild.call_args.args[-1] == January.days[: 3 if intraday else 4]
        if intraday:
            assert item.state["signal_replay"]["end"] == "2026-01-07"
            assert item.state["positions"][0]["qty"] == 300
            assert late["positions"][0]["qty"] == 200
            with Session(database) as db:
                repeated, feed = sync_confirmed(db, item, date(2026, 1, 7), late)
                assert feed is None and repeated == item.state
                now[0] = datetime(2026, 1, 8, 19)
                item.state, _ = sync_confirmed(db, item, now[0].date(), late)
                assert "awaiting_close" not in item.state
        days = item.state["days"]
        assert [r["cash"] for r in days] == [97170, 98200, 97170, 98200]
        assert [r["positions"][0]["qty"] for r in days] == [300, 200, 300, 200]
        assert [r["equity"] for r in days] == [100260] * 4
        assert [r["positions"][0]["cost"] for r in days] == pytest.approx(
            [9.4333, 9.65, 9.8667, 10.3], abs=0.001
        )
        assert [r["basis"]["balance"] for r in days] == [r["cash"] for r in days]
        assert [r["signals"][0]["qty"] for r in days[:3]] == [300, 200, 300]
        assert all(r["issued"] == [] for r in days[:3])
        assert not days[-1]["signals"] and days[-1]["positions"][0]["cost"] == 10.3
        assert sum(map(len, late["trades_by_day"].values())) == 5
        ref = late["trades_by_day"]["2026-01-05"][0]["trade_ref"]
        fixed = record(5, "buy", 200, "10.30", 97940, 200, "fix", ref)
        assert sum(map(len, fixed["trades_by_day"].values())) == 5
        assert all(not r["signals"] and r["equity"] == 100000 for r in item.state["days"])
        assert not item.state["fills"]
        ref = fixed["trades_by_day"]["2026-01-05"][0]["trade_ref"]
        moved = record(7, "buy", 200, 9, 98200, 200, "move", ref, affected=5)
        days = item.state["days"]
        assert [sum(p["qty"] for p in r["positions"]) for r in days] == [100, 0, 300, 200]
        assert [r["cash"] for r in days] == [98970, 100000, 97170, 98200]
        assert [len(v) for _, v in sorted(moved["trades_by_day"].items())] == [1, 1, 2, 1]
        assert days[-1]["signals"][0]["qty"] == 200
        assert days[-1]["signals"][0]["due"] == "2026-01-09"
        with Session(database) as db:
            again = reconcile_days(db, item, January(), now[0].date(), moved, January.days[0])
        assert again["signals"] == item.state["signals"]
        assert again["positions"] == item.state["positions"]
        assert [r["equity"] for r in again["days"]] == [r["equity"] for r in days]


def test_单日转移只使用截至当天的实账与必要状态():
    from copy import deepcopy

    from app.services.strategy_runtime.tracking import transition_day

    first, second, third, _ = Feed.days
    settings = initial(100000)
    empty = dict(positions=[], cash=100000)

    def step(d, book, history, config=settings):
        return transition_day("N4", "a", Feed(), d, book, history=history, settings=config)

    start = step(first, empty, [])
    assert start["signals"][0]["side"] == "买入"
    # 上日有计划但未成交时，库存和可用资金均不变。
    missed = step(second, empty, start["days"])
    assert not missed["positions"] and missed["equity"] == 100000
    bought = dict(
        cash=96995,
        positions=[dict(stock, bought=str(second), qty=300, available=300, cost=10.0167)],
    )
    partial = dict(
        cash=98015,
        positions=[dict(stock, bought=str(second), qty=200, available=100, cost=10.0167)],
    )
    prior = step(second, bought, start["days"])
    saved = deepcopy((prior, partial))
    next_day = step(third, partial, prior["days"])
    assert next_day["signals"][0]["qty"] == 100
    assert next_day["positions"][0]["qty"] == 200
    assert next_day["equity"] == 100075
    assert next_day["due"] == "2026-12-15"
    # 末日快照或旧推演中残留的字段不得进入该日决策。
    dirty = dict(
        settings,
        signals=[{"side": "卖出"}],
        cash=0,
        debt=45000,
        positions=[],
        pending_exits=[{"side": "卖出"}],
        accrued=123,
        first_day="2099-01-01",
        rebalance="2099-01-01",
        reduced=["600000.SH"],
        days=next_day["days"],
    )
    assert step(third, partial, prior["days"], dirty) == next_day
    assert (prior, partial) == saved
    assert not step(third, empty, prior["days"])["signals"]
    with pytest.raises(FeedError, match="收盘日之后"):
        step(second, dict(empty, trades_by_day={str(third): [{}]}), start["days"])
    with pytest.raises(FeedError, match="此前的收盘"):
        step(second, empty, prior["days"])


def test_已截止的最新计划也只返回重算信号(monkeypatch):
    use_historical_catalog(monkeypatch)
    monkeypatch.setattr(resonance, "now_china", lambda: datetime(2026, 12, 11, 11))
    item = run()
    item.state = process(item, Feed(), Feed.days[0], dict(positions=[], cash=100000))
    row = item.state["days"][-1]
    row.update(issued=[], execution=[], recalculated=True)
    result = resonance.snapshot(None, User(id="alice"), item)
    assert result["expired"] and result["signals"] == row["signals"] and result["signals"]
    row["issued"] = row["signals"]
    item.state["signals"] = row["signals"] = []
    del row["execution"]
    assert resonance.snapshot(None, User(id="alice"), item)["signals"] == []


def _cash_run(code, now, monkeypatch):
    from types import SimpleNamespace

    from app.services.strategy_runtime import tracking as service
    from tests.test_ddr_auction import frame

    monkeypatch.setattr(service, "now_china", lambda: now)
    feed = Feed()
    feed.source = SimpleNamespace(key="test")
    monkeypatch.setattr(service.ddr_live, "market", lambda f, d, s: frame(d))
    monkeypatch.setattr(
        service.ddr_original,
        "market",
        lambda f, d, s, **kw: dict(
            frame(d),
            version="DDR-R1",
            previous_day=next((str(x) for x in reversed(feed.days) if x < d), None),
            dividends={},
            **(
                dict(overlay_profile=code[:-3], overlay_pool=[])
                if kw["strategy"].removesuffix("-R1") in service.ddr_original.ddr_overlay.PROFILES
                else {}
            ),
        ),
    )
    item = run()
    item.strategy = code
    item.created_at = now
    if code.startswith("DDR-"):
        item.state["auction_version"] = "DDR-" + code[-2:]
    return item, feed


@pytest.mark.parametrize(
    "code", [code for code, family in HISTORICAL.items() if family is not Family.DIVIDEND]
)
def test_各策略全部转出后重新入金保持运行(code, monkeypatch):
    now = datetime(2026, 12, 10, 19)
    item, feed = _cash_run(code, now, monkeypatch)
    item.account_id = "a"
    for day, amount in [(10, 100000), (11, 0), (14, 200000)]:
        today = date(2026, 12, day)
        actual = dict(
            cash=amount,
            balance=amount,
            net_flow=amount - 100000,
            positions=[],
            broker=dict(current=True),
            report_days=[str(today)],
            trades_by_day={},
        )
        item.state = process(item, feed, today, actual)
        assert item.state["equity"] == amount
        assert item.state["capital"] == 100000
        assert item.state["days"][-1]["basis"]["net_flow"] == amount - 100000
        if not amount:
            assert not item.state["signals"]
        assert item.state["days"][-1].get("reserved_cash", 0) <= amount


@pytest.mark.parametrize("code", BENCHMARKS)
def test_漏买不会自动追单且新的信号使用当时可用资金(code):
    from app.services.strategy_runtime.production import transition_day

    class Market(Feed):
        def select(self, code, day):
            return ([dict(stock, weight=1)] if day.day in (10, 14) else []), "测试"

    def close(day, cash, history):
        return transition_day(
            code,
            "a",
            Market(),
            day,
            dict(
                positions=[],
                balance=cash,
                cash=cash,
                broker={"current": True},
                net_flow=cash - 100000,
                trades_by_day={},
                report_days=[str(day)],
            ),
            history=history,
            settings=initial(100000),
        )

    first, second, third, _ = Feed.days
    planned = close(first, 100000, [])
    missed = close(second, 70000, planned["days"])
    assert not missed["signals"] and not missed["positions"]
    fresh = close(third, 75000, missed["days"])
    assert fresh["signals"][0]["day"] == str(third)
    assert 0 < fresh["signals"][0]["qty"] < planned["signals"][0]["qty"]
    assert fresh["equity"] == 75000


def test_账户切换保留历史但不继承旧止盈和建仓起点():
    from app.services.strategy_runtime.production import transition_day

    first, second, *_ = Feed.days
    holding = dict(stock, cost=10.3, bought=str(first), qty=300, available=200)
    stale = dict(
        day=str(first),
        strategy="N4",
        account_id="b",
        first_day="2000-01-01",
        pending_exits=[dict(holding, side="卖出", reason="收盘止盈")],
    )
    step = transition_day(
        "N4",
        "a",
        Feed(),
        second,
        dict(cash=0, positions=[holding]),
        history=[stale],
        settings=initial(100000),
    )
    assert step["days"][0] == stale and not step["signals"]
    assert step.get("first_day") != "2000-01-01"


@pytest.mark.parametrize("bad", ["重复", "旧委托", "超卖", "拆单不平", "无效价格"])
def test_实盘适配拒绝异常委托(bad, monkeypatch):
    from app.services.strategy_runtime import production as live

    first, second, *_ = Feed.days
    order = dict(stock, side="买入", day=str(first), due=str(second), limit=10, qty=300)
    if bad == "旧委托":
        order["due"] = str(first)
    elif bad == "超卖":
        order["side"] = "卖出"
    elif bad == "拆单不平":
        order.update(
            funding="分笔买入",
            parts=[dict(qty=100, funding="现金买入"), dict(qty=100, funding="融资买入")],
        )
    elif bad == "无效价格":
        order["limit"] = float("nan")

    def faulty(state, context):
        state.update(due=context.due, signals=[order] * (2 if bad == "重复" else 1))
        state["days"].append(dict(day=str(first)))

    monkeypatch.setattr(live, "ADAPTERS", {**live.ADAPTERS, live.Family.RESONANCE: faulty})
    history = []
    with pytest.raises(FeedError):
        live.transition_day(
            "N4",
            "a",
            Feed(),
            first,
            dict(cash=100000, positions=[]),
            history=history,
            settings=initial(100000),
        )
    assert not history


def test_实盘项目摘要只投影当前计划与同日已确认成交():
    order = dict(symbol="600000.SH", name="浦发银行", side="买入", qty=300, limit=10.3)
    view = dict(
        due="2026-12-18",
        opening_flow=1000,
        days=[
            dict(day="2026-12-16", equity=10100, basis=dict(net_flow=1000)),
            dict(day="2026-12-17", equity=12100, basis=dict(net_flow=3000)),
        ],
        auction_budget=dict(checked=True),
        signals=[order],
        original=[dict(order, qty=900)],
        actual=dict(
            cash=8000,
            debt=300,
            positions=[dict(symbol="600000.SH", name="浦发银行", qty=100, cost=10.2)],
            trades_by_day={
                "2026-12-17": [dict(order, qty=50)],
                "2026-12-18": [dict(order, qty=100, external_id="私有流水号")],
            },
        ),
    )
    result = resonance.live_overview(view)
    assert result["closes"] == [("2026-12-16", 10100, 1000), ("2026-12-17", 12100, 3000)]
    assert result["opening_flow"] == 1000 and result["checked"]
    assert result["signals"] == [order]
    assert result["trades"] == [dict(symbol="600000.SH", side="买入", qty=100)]
    assert result["positions"] == [dict(symbol="600000.SH", name="浦发银行", qty=100)]
    assert result["cash"] == 8000 and result["debt"] == 300
    for state in (dict(paused=True), dict(error="待重算")):
        blocked = resonance.live_overview({**view, **state})
        assert not blocked["signals"] and not blocked["trades"]
        assert blocked["positions"] == result["positions"]
    del view["actual"]
    assert resonance.live_overview(view)["positions"] is None
