"""红利实盘跟踪仅使用已确认持仓，回放不得产生委托或实盘流水。"""

from datetime import date, datetime
from hashlib import sha256
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.api.v1 import resonance
from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_core import published_codes
from app.domain.strategy_kernel import FeedError, dividend_credit, initial
from app.infrastructure.wealth_quant.series.dividend import etf as dividend_etf
from app.infrastructure.wealth_quant.series.dividend import historical
from app.infrastructure.wealth_quant.series.dividend import manual as div
from app.infrastructure.wealth_quant.series.dividend import warning as dividend_warning
from app.models import ResonanceRun, Role, User
from app.services.strategy_runtime import preopen
from app.services.strategy_runtime.tracking import process

pytest_plugins = ["tests.test_program_run_execution"]


LIVE_CODES = tuple(code for code in published_codes() if code in dividend_rules.PRIMARY)


class Feed:
    source = None
    proof = sha256()
    days = [date(2026, 12, i) for i in (4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21)]

    def dividend_events(self, day):
        return []

    def bars(self, d, syms):
        return {s: {"close": 10} for s in syms}

    def rows(self, key, **params):
        assert key == "fund_daily" and params["ts_code"] == dividend_rules.BOND
        return [{"close": 101.123, "vol": 100000}]


@pytest.mark.parametrize("code", list(dividend_rules.NAMES))
@pytest.mark.parametrize("phase", [1, 2, 3])
def test_历史账户和实盘重算独立(code, phase, monkeypatch):
    monkeypatch.setattr(
        "app.services.strategy_runtime.tracking.now_china", lambda: datetime(2026, 12, 16, 18)
    )
    monkeypatch.setattr(div, "enabled_tushare_source", lambda: True)
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: True)
    monkeypatch.setattr(div, "read_market_listings", lambda source: [])
    for b in [10, 20, 50]:
        row = historical.history(code, phase, b)
        assert row["daily"][0][1] == b * 10000 and len(row["daily"]) == 3148
        assert all(d < due for d, due, *_ in row["orders"])
    run = ResonanceRun(
        strategy=code,
        state={**initial(200000), "phase": phase},
        created_at=datetime(2026, 12, 14),
        account_id="test",
    )
    actual = {"positions": [], "cash": 200000, "balance": 200000}
    now = date(2026, 12, 16)
    run.state = process(run, Feed(), now, actual)
    plans = run.state["signals"]
    assert len(plans) >= 8 and len({s["symbol"] for s in plans}) == len(plans)
    assert sum(s["qty"] * s["limit"] for s in plans) < 200000
    assert all(s["qty"] % 100 == 0 and s["due"] == "2026-12-17" for s in plans)
    assert not run.state["fills"] and not actual["positions"]
    assert process(run, Feed(), now, actual) == run.state
    version = run.state["days"][-1].pop("plan_version")
    run.state = process(run, Feed(), now, actual)
    assert run.state["days"][-1]["plan_version"] == version
    assert "plan_version" not in run.state["revisions"][-1]
    assert run.state["signals"] == plans
    actual.update(
        cash=0,
        balance=0,
        posting="changed",
        positions=[
            dict(symbol=dividend_rules.BOND, available=100, qty=2000, bought="2026-12-14", cost=100)
        ],
    )
    updated = process(run, Feed(), now, actual)
    assert len(updated["signals"]) == 1 and updated["signals"][0]["qty"] == 100
    assert updated["signals"][0]["side"] == "卖出"
    with pytest.raises(FeedError, match="等待最新周度"):
        process(run, Feed(), date(2026, 12, 18), actual)


def test_拒绝停用与篡改(monkeypatch):
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: None)
    with pytest.raises(FeedError, match="未启用"):
        historical.bundle()
    with pytest.raises(FeedError, match="校验失败"):
        historical.decode(b"bad")


def test_本人确认后才建账并固定版本(database, monkeypatch):
    app = FastAPI()
    app.include_router(resonance.router)
    who = User(id="alice", is_active=True, roles=[Role(code="admin")])
    app.dependency_overrides[get_current_user] = lambda: who

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    monkeypatch.setattr(resonance, "advance", lambda key: None)
    monkeypatch.setattr(div, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(resonance, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: SimpleNamespace(key="test"))
    with TestClient(app) as c:
        url = "/resonance"
        codes = [
            b["code"]
            for b in c.get(url + "?include_dividend=true").json()["benchmarks"]
            if b["code"].startswith("DIV-")
        ]
        assert codes == [
            "DIV-P16-M",
            "DIV-P12-M",
            "DIV-G4-C",
            "DIV-G4-HF",
            "DIV-G4-J40",
        ]
        assert (
            c.get(url + "/dividend-history?strategy=DIV-P12-M").json()["daily"][-1][0]
            == "2026-12-17"
        )
        route = url + "/dividend-history"
        for code in codes:
            assert c.get(route, params=dict(strategy=code, financing_pct=50)).status_code == 422
            assert (
                c.post(url, json=dict(mode="live", strategy=code, financing_pct=50)).status_code
                == 422
            )
        params = dict(
            strategy="DIV-P16-M", phase=2, start="2026-10-10", end="2026-11-04", capital=123456.78
        )
        result = c.get(route, params=params).json()
        assert result["daily"][0][:4] == ["2026-10-12", 123456.78, 0, 0]
        assert result["daily"][-1][0] == "2026-11-04"
        for invalid in [
            dict(capital=0),
            dict(capital=0.001),
            dict(capital=-1),
            dict(start="2013-01-01"),
            dict(start="2026-11-05"),
            dict(end="2026-10-11"),
            dict(amount=10),
        ]:
            assert c.get(route, params={**params, **invalid}).status_code == 422
        body = dict(
            mode="live", strategy="DIV-P12-M", phase=2, opening=dict(confirmed=True, cash="200000")
        )
        for removed in ("DIV-P08-M", "DIV-G4-A", "DIV-G4-B8", "DIV-G4-BD"):
            assert c.get(route, params={"strategy": removed}).status_code == 422
            assert c.post(url, json={**body, "strategy": removed}).status_code == 422
        for code in codes:
            for n in (1, 2, 3):
                response = c.get(route, params={**params, "strategy": code, "phase": n})
                assert response.status_code == 200, response.text
                data = response.json()
                assert data["orders"] and len(data["positions"]) == len(data["daily"])
                assert data["daily"][0][1] == 123456.78 and data["positions"][0] == []
                assert (
                    c.get(
                        route, params={**params, "strategy": code, "phase": n, "compact": True}
                    ).json()["daily"]
                    == data["daily"]
                )
        for base in ("DIV-P08", "DIV-P12", "DIV-P16"):
            for suffix in ("F30", "F50"):
                removed = f"{base}-{suffix}"
                assert c.get(route, params={"strategy": removed}).status_code == 422
                assert c.post(url, json={**body, "strategy": removed}).status_code == 422
        assert c.post(url, json={**body, "phase": 4}).status_code == 422
        response = c.post(url, json=body)
        assert response.status_code == 200, response.text
        item = response.json()
        assert item["phase"] == 2
        assert c.post(url, json=body).status_code == 409
        endpoint = url + "/" + item["id"] + "/intervene"
        cmd = dict(version=1, reason="测试暂停", action="pause")
        assert c.post(endpoint, json=cmd).status_code == 200
        who.id = "bob"
        assert c.get(url + "?identity=" + item["id"]).status_code == 404


@pytest.mark.parametrize("code", list(dividend_rules.NAMES))
def test_同场卖出不可垫资(code, monkeypatch):
    monkeypatch.setattr(div, "enabled_tushare_source", lambda: True)
    monkeypatch.setattr(div, "read_market_listings", lambda source: [])
    for symbol in (dividend_rules.BOND, "600000.SH"):
        for cash in (0, 5000, 25000):
            run = ResonanceRun(
                strategy=code,
                state=dict(initial(200000), phase=1),
                created_at=datetime(2026, 12, 14),
            )
            result = process(
                run,
                Feed(),
                date(2026, 12, 14),
                dict(
                    balance=50000,
                    cash=cash,
                    positions=[
                        dict(
                            symbol=symbol, qty=20000, available=20000, cost=10, bought="2026-12-04"
                        )
                    ],
                ),
            )
            assert any(s["side"] == "卖出" for s in result["signals"])
            assert (
                sum(s["qty"] * s["limit"] for s in result["signals"] if s["side"] == "买入")
                <= result["days"][-1]["reserved_cash"]
                <= cash
            )
            if not cash:
                assert all(s["side"] == "卖出" for s in result["signals"])


@pytest.mark.parametrize(
    "code,phase,sell_first,small,pct,broker_loan,journal",
    [
        (k, n, sell, False, 0, False, False)
        for k in LIVE_CODES
        if k not in dividend_rules.HF_VERSIONS
        for n in (1, 2, 3)
        for sell in (True, False)
    ]
    + [
        (k, n, False, small, 100, loan, False)
        for k in dividend_rules.HF_VERSIONS
        for small in (False, True)
        for n in (1, 2, 3)
        for loan in (True, False)
    ]
    + [
        (k, n, False, True, 0, False, False)
        for k in LIVE_CODES
        if k in dividend_rules.G4_VARIANTS and k not in dividend_rules.HF_VERSIONS
        for n in (1, 2, 3)
    ]
    + [
        pytest.param(
            k,
            1,
            False,
            False,
            100 if k in dividend_rules.HF_VERSIONS else 0,
            None,
            False,
            id=f"monday-{k}",
        )
        for k in LIVE_CODES
    ]
    + [
        pytest.param(
            k,
            1,
            False,
            False,
            100 if k in dividend_rules.HF_VERSIONS else 0,
            False,
            True,
            id=f"journal-{k}",
        )
        for k in LIVE_CODES
    ],
)
def test_实盘启动竞价调整部分回填与盘后调度(
    database, monkeypatch, code, phase, sell_first, small, pct, broker_loan, journal
):
    _run_live(database, monkeypatch, code, phase, sell_first, small, pct, broker_loan, journal)


@pytest.mark.parametrize("code", LIVE_CODES)
@pytest.mark.parametrize("sell", [False, True], ids=["buy", "sell"])
def test_国债委托核验缩单成交确认及持仓重算(database, monkeypatch, code, sell):
    _run_live(
        database,
        monkeypatch,
        code,
        1,
        sell,
        False,
        100 if code in dividend_rules.HF_VERSIONS else 0,
        False,
        False,
        bond_case=True,
    )


@pytest.mark.parametrize("code", LIVE_CODES)
def test_创建后禁止切换实盘账户类型(
    database: Engine, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    _run_live(
        database,
        monkeypatch,
        code,
        1,
        False,
        False,
        100 if code in dividend_rules.HF_VERSIONS else 0,
        None,
        False,
        check_fixed_account=True,
    )


@pytest.mark.parametrize("code", LIVE_CODES)
def test_资金确认后自动更新盘前委托和盘中余额(
    database: Engine, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    _run_live(
        database,
        monkeypatch,
        code,
        1,
        False,
        False,
        100 if code in dividend_rules.HF_VERSIONS else 0,
        None,
        False,
        flow_case=True,
    )


@pytest.mark.parametrize("code", LIVE_CODES)
def test_盘前提前核验后按当日风险名单复核(database, monkeypatch, code):
    _run_live(
        database,
        monkeypatch,
        code,
        1,
        False,
        False,
        100 if code in dividend_rules.HF_VERSIONS else 0,
        None,
        False,
        early_case=True,
    )


@pytest.mark.parametrize("code", LIVE_CODES)
def test_周目标已就绪但通知丢失时恢复实盘(database, monkeypatch, code):
    _run_live(
        database,
        monkeypatch,
        code,
        1,
        False,
        False,
        100 if code in dividend_rules.HF_VERSIONS else 0,
        False,
        False,
        recovery_case=True,
    )


def _run_live(
    database: Engine,
    monkeypatch: pytest.MonkeyPatch,
    code: str,
    phase: int,
    sell_first: bool,
    small: bool,
    pct: int,
    broker_loan: bool | None,
    journal: bool,
    bond_case: bool = False,
    check_fixed_account: bool = False,
    flow_case: bool = False,
    early_case: bool = False,
    recovery_case: bool = False,
) -> None:
    from types import SimpleNamespace

    from sqlalchemy import func, select
    from sqlalchemy.orm import sessionmaker

    from app.api.v1 import external_facts
    from app.application import resonance_start
    from app.db import session
    from app.models import Order
    from app.services.strategy_runtime import instruments as ids
    from app.services.strategy_runtime import tracking as service
    from app.workers.market_monitor_tasks import update_resonance
    from tests.managed_data_fixtures import seed_managed_source
    from tests.test_external_facts import DECIDE, PATH, assert_live_reversal

    factory = sessionmaker(database, expire_on_commit=False)
    with factory.begin() as db:
        seed_managed_source(db, "broker_statement_file")
        owner = db.get(User, "alice")
        owner.roles.append(Role(code="admin", name="管理员"))
    if bond_case and not sell_first:
        # 只改变防御输入，沿用各基准真实委托计算和资金检查。
        current_week = service.weeks.current

        def defensive(*args, **kwargs):
            return dict(current_week(*args, **kwargs), equity=0.2)

        monkeypatch.setattr(service.weeks, "current", defensive)
    monday = broker_loan is None
    clock = [14, 8, 40] if monday else [14, 19, 0]

    def now():
        return datetime(2026, 12, *clock)

    def etf_quote(feed, day):
        return dict(
            symbol=dividend_rules.BOND,
            trade_date=str(day),
            quote_date=str(day),
            observed_at=now().isoformat(),
            known_at=now().isoformat(),
            down_limit=91.011,
            up_limit=111.235,
            pre_close=101.123,
            last=101.123,
            suspension=False,
            sec_status="NORMAL",
        )

    monkeypatch.setattr(dividend_etf, "observe", etf_quote)
    monkeypatch.setattr(dividend_etf, "current", lambda proof: True)
    for mod in (service, resonance, resonance_start):
        monkeypatch.setattr(mod, "now_china", now)
    for mod in (session, service):
        monkeypatch.setattr(mod, "SessionLocal", factory)
    monkeypatch.setattr(
        service,
        "market_data_cutoff",
        lambda: (
            date(2026, 12, 11)
            if monday
            else now().date()
            if clock[1] >= 17
            else date(2026, 12, clock[0] - 1)
        ),
    )

    monkeypatch.setattr(
        "app.infrastructure.wealth_quant.series.statements.read", lambda *args, **kw: []
    )

    monkeypatch.setattr(div, "reference_open", lambda *_: 101.123)

    class AuctionFeed(Feed):
        def bars(self, d, syms):
            return {s: dict(open=10, close=10, upper=11, lower=9) for s in syms}

        def suspended(self, day):
            return set()

        def rows(self, key, **params):
            if key == "stk_limit":
                return [
                    dict(ts_code=s, up_limit=10.20, down_limit=9.00)
                    for s in div.weekly_target(code, phase)["weights"]
                ] + [dict(ts_code=f"test-{i}") for i in range(3500)]
            if key == "stock_st":
                return [{"ts_code": "test-1"}]
            return super().rows(key, **params)

    if early_case:
        from app.infrastructure.managed_data import DataReadAdmission

        clock[:] = [14, 9, 2]
        original_rows = AuctionFeed.rows

        def early_rows(self, key, **params):
            if key == "stock_st" and params["trade_date"] == "20261211":
                return [dict(ts_code="920090.BJ", trade_date="20261211")]
            if key == "stock_st" and clock[2] < 20:
                return []
            if key == "margin_secs":
                return [
                    dict(
                        ts_code=s,
                        name="测试证券",
                        trade_date="20261214",
                        exchange="SSE" if s.endswith("SH") else "SZSE",
                    )
                    for s in div.weekly_target(code, phase)["weights"]
                ]
            return original_rows(self, key, **params)

        monkeypatch.setattr(
            AuctionFeed, "source", SimpleNamespace(source_id="test", source_revision=1)
        )
        monkeypatch.setattr(AuctionFeed, "rows", early_rows)
        monkeypatch.setattr(dividend_warning, "now_china", now)
        monkeypatch.setattr(
            dividend_warning,
            "standard_data_admission",
            lambda key: DataReadAdmission(key, "v1", "test", 1),
        )

    monkeypatch.setattr(service, "CloseFeed", lambda *_: AuctionFeed())
    monkeypatch.setattr(resonance, "enabled_tushare_source", lambda: True)
    for mod in (div, ids):
        monkeypatch.setattr(mod, "enabled_tushare_source", lambda: True)
        monkeypatch.setattr(
            mod,
            "read_market_listings",
            lambda source: [
                SimpleNamespace(symbol=s, name=s, listed_on=date(2010, 1, 1), delisted_on=None)
                for s in sorted(
                    {
                        sym
                        for version in dividend_rules.PRIMARY
                        for sym in div.weekly_target(version, phase)["weights"]
                    }
                )
            ],
        )
    monkeypatch.setattr(
        ids,
        "search_market_instruments",
        lambda *_: SimpleNamespace(
            items=[SimpleNamespace(symbol=dividend_rules.BOND, kind="fund", name="国债基金")]
        ),
    )
    app = FastAPI()
    for router in (resonance.router, external_facts.router):
        app.include_router(router, prefix="/api/v1")

    def connection():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = connection
    app.dependency_overrides[get_current_user] = lambda: User(
        id="alice", is_active=True, roles=[Role(code="admin")]
    )
    with TestClient(app) as c:
        url = "/api/v1/resonance"
        opening = dict(confirmed=True, cash="30000" if small else "200000")
        if sell_first:
            opening = dict(
                confirmed=True,
                cash="0",
                stocks=[
                    dict(symbol="511010", qty=2000, bought="2026-12-04", price="100", cost="100")
                ],
            )
        if pct:
            opening.update(credit="200000", debt="0")
        if check_fixed_account and pct:
            for rejected in (
                c.post(
                    url,
                    json=dict(mode="live", strategy=code, opening=opening, fee_account="ordinary"),
                ),
                c.get(
                    url + "/dividend-history", params=dict(strategy=code, fee_account="ordinary")
                ),
            ):
                assert rejected.status_code == 422, rejected.text
                assert rejected.json()["detail"] == "融资策略仅支持信用账户"
        account = "ordinary" if not pct and (phase == 2 or check_fixed_account) else "credit"
        res = c.post(
            url,
            json=dict(
                mode="live",
                strategy=code,
                phase=phase,
                opening=opening,
                **({"fee_account": account} if account == "ordinary" else {}),
            ),
        )
        assert res.status_code == 200, res.text

        def current() -> dict[str, Any]:
            data: dict[str, Any] = c.get(
                url, params=dict(identity=res.json()["id"], include_dividend=True)
            ).json()["run"]
            return data

        item = current()
        assert not item.get("error"), item.get("error")
        assert item["fee_account"] == item["days"][-1]["fee_account"] == account
        if recovery_case:
            from unittest.mock import patch

            from app.services import signal_recovery as recovery
            from app.workers import market_monitor_tasks as tasks

            monkeypatch.setattr(tasks, "now_china", now)
            monkeypatch.setattr(recovery, "market_data_cutoff", service.market_data_cutoff)
            monkeypatch.setattr(
                recovery,
                "CloseFeed",
                lambda *_: SimpleNamespace(days=Feed.days, source=SimpleNamespace(key=None)),
            )
            with patch.object(
                service.weeks, "current", side_effect=FeedError("等待最新周度五基准目标，暂停出单")
            ):
                service.advance(item["id"])
            blocked = current()
            assert blocked["error"] and not blocked["signals"]
            assert blocked["signal_status"]["kind"] == "waiting"
            assert blocked["signal_timing"]["next_at"]
            with patch("app.api.v1.resonance.started_at", return_value=now().isoformat()):
                workspace = c.get(
                    url, params=dict(identity=item["id"], include_dividend=True)
                ).json()
                running = workspace["run"]["signal_status"]
                assert running["kind"] == "calculating"
                project = next(r for r in workspace["runs"] if r["id"] == item["id"])
                assert project["signal_status"] == running
                assert not workspace["run"]["signals"]
            with patch.object(tasks.update_resonance, "apply_async") as send:
                tasks.recover_resonance.run()
                send.assert_called_once_with(
                    kwargs={"identity": item["id"], "recovery_version": blocked["version"]},
                    expires=120,
                )
                kwargs = send.call_args.kwargs["kwargs"]
                tasks.update_resonance.run(**kwargs)
                refreshed = current()
                assert not refreshed.get("error")
                assert refreshed["signal_status"] is None
                for key in ("signals", "days", "basis", "actual", "due"):
                    assert refreshed[key] == item[key]
                tasks.update_resonance.run(**kwargs)
                tasks.recover_resonance.run()
                assert send.call_count == 1
                assert current()["version"] == refreshed["version"]
            return
        if flow_case:
            scope = dict(portfolio_id=item["actual"]["portfolio"], account_id=item["account_id"])

            def record(
                key: str, movement: int, balance: int, day: int = 14, frozen: int = 0
            ) -> dict[str, Any]:
                before = current()
                when = f"2026-12-{day}"
                payload = dict(
                    **scope,
                    record_date=when,
                    cash_balance=str(balance),
                    available_cash=str(balance - frozen),
                    broker=dict(
                        baseline=before["actual"]["batch"],
                        debt="0",
                        credit=str(200000 if pct else 0),
                        sellable={},
                    ),
                    entries=[
                        dict(
                            kind="cash_flow",
                            cash_flow_type="deposit" if movement > 0 else "withdrawal",
                            occurred_at=when + "T08:25:00+08:00"
                            if clock[1] < 9 or day != 14
                            else when + "T10:00:00+08:00",
                            amount=str(abs(movement)),
                            external_id=key,
                        )
                    ]
                    if movement
                    else [],
                )
                draft = c.post(
                    PATH + "/manual", headers={"Idempotency-Key": key}, json=payload
                ).json()
                assert draft.get("status") == "review", draft
                saved = c.put(PATH + "/" + draft["id"] + "/confirmation", params=scope, json=DECIDE)
                assert saved.status_code == 200, saved.text
                updated = current()
                assert not updated.get("error"), updated.get("error")
                assert updated["actual"]["balance"] == balance
                return updated

            added = record("added", 100000, 300000)
            assert added["signals"] != item["signals"]
            assert added["equity"] == 300000
            reduced = record("reduced", -200000, 100000, frozen=45000)
            assert reduced["signals"] != added["signals"]
            assert reduced["auction_budget"]["checked"]
            assert reduced["auction_budget"]["cash"] <= 55000
            assert reduced["days"][-1]["equity"] == 200000
            assert reduced["days"][-1]["basis"]["net_flow"] == 0
            assert reduced["days"][-1]["plan_basis"]["net_flow"] == -100000
            assert reduced["days"][-1]["plan_basis"]["cash"] == 55000
            clock[:] = [14, 10, 30]
            pending = record("intraday", 25000, 125000)
            assert pending["days"] == reduced["days"]
            assert pending["awaiting_close"]["day"] == "2026-12-14"
            clock[:] = [14, 19, 0]
            monkeypatch.setattr(service, "market_data_cutoff", lambda: now().date())
            closed = record("report", 0, 125000)
            assert closed["due"] == "2026-12-15"
            assert closed["equity"] == 125000
            assert closed["basis"]["net_flow"] == -75000
            assert closed["days"][-1]["allocation"]["flows"] == -75000
            assert closed["auction_budget"]["cash"] <= 125000
            later = record("after", -25000, 100000)
            assert later["signals"] != closed["signals"]
            assert later["days"][-1]["equity"] == 100000
            assert later["basis"]["net_flow"] == -100000
            assert later["actual"]["trades_by_day"] == {}
            # 回到上次累计净入金为零的状态，也要按新的资金起点触发调整。
            clock[:] = [15, 19, 0]
            record("report-15", 0, 100000, day=15)
            restored = record("restored", 100000, 200000, day=15)
            assert restored["basis"]["net_flow"] == 0
            assert restored["days"][-1]["allocation"]["risk_day"] == "2026-12-15"
            replay = c.post(
                url + "/" + item["id"] + "/refresh",
                params=dict(version=restored["version"], from_day=item["days"][0]["day"]),
            )
            assert replay.status_code == 200
            rebuilt = current()
            assert not rebuilt.get("error"), rebuilt.get("error")
            assert rebuilt["days"][0]["plan_basis"]["cash"] == 55000
            assert rebuilt["days"][0]["basis"]["net_flow"] == 0
            assert rebuilt["days"][0]["equity"] == 200000
            assert rebuilt["days"][0]["issued"] == reduced["signals"]
            assert rebuilt["signals"] == restored["signals"]
            return
        if check_fixed_account:
            endpoint = url + "/" + item["id"] + "/intervene"
            for action in ("fee_account", "pause"):
                response = c.post(
                    endpoint,
                    json=dict(
                        version=item["version"],
                        reason="尝试变更账户",
                        action=action,
                        fee_account="ordinary" if account == "credit" else "credit",
                    ),
                )
                assert response.status_code == 422
            updated = current()
            for key in ("version", "account_id", "fee_account", "actual", "days", "auction_budget"):
                assert updated[key] == item[key]
            return
        if early_case:
            assert item["auction_budget"]["checked"] and item["signals"]
            assert item["days"][-1]["early_warning_check"]["names"]
            assert item["signal_timing"]["next_at"].startswith("2026-12-14T09:20"), item["days"][
                -1
            ]["blocked"]
            clock[:] = [14, 9, 12]
            update_resonance(dividend_only=True)
            assert current()["version"] == item["version"]
            clock[:] = [14, 9, 20]
            update_resonance(dividend_only=True)
            verified = current()

            def orders(plan):
                return [{k: v for k, v in s.items() if k != "reason"} for s in plan["signals"]]

            assert orders(verified) == orders(item)
            assert verified["auction_budget"] == item["auction_budget"]
            assert verified["signal_timing"]["next_at"].startswith("2026-12-14T17:10")
            return
        assert item["auction_budget"]["checked"] == monday
        if monday:
            assert item["due"] == "2026-12-14" and item["signals"]
            assert item["days"][-1]["auction_day"] == item["due"]
            if pct:
                assert item["actual"]["as_of"] == "2026-12-13"
            assert item["signal_timing"]["updated_at"].startswith("2026-12-14T08:40")
            assert item["signal_timing"]["next_at"].startswith("2026-12-14T17:10")
            clock[:] = [14, 8, 50]
            update_resonance(dividend_only=True)
            assert current()["signals"] == item["signals"]
            assert current()["version"] == item["version"]
            # 主动同步仍允许在关键状态变化时重新核验。
            service.advance(item["id"])
            assert current()["signal_timing"]["updated_at"].startswith("2026-12-14T08:50")
            clock[:] = [14, 9, 23]
            original_check = preopen.auction_check

            def late_check(*args):
                checked = original_check(*args)
                clock[:] = [14, 9, 25]
                return checked

            monkeypatch.setattr(preopen, "auction_check", late_check)
            service.advance(item["id"])
            late = current()
            assert late["expired"] and "已过集合竞价" in late["error"]
            assert late["signal_timing"]["updated_at"].startswith("2026-12-14T08:50")
            with factory() as db:
                assert db.scalar(select(func.count()).select_from(Order)) == 0
            return
        if bond_case:
            order = next(o for o in item["signals"] if o["symbol"] == dividend_rules.BOND)
            assert order["qty"] >= 200 and order["qty"] % 100 == 0
            assert order["side"] == ("卖出" if sell_first else "买入")
            assert order["limit"] == (100.112 if sell_first else 102.134)
            if not sell_first:
                assert order["funding"] == "现金买入"
        elif sell_first:
            assert len(item["signals"]) == 1
            order = item["signals"][0]
            assert order["side"] == "卖出" and order["symbol"] == dividend_rules.BOND
        else:
            if code in dividend_rules.G4_VARIANTS:
                assert len(item["signals"]) >= (
                    3 if code in dividend_rules.HF_VERSIONS else 5
                ) and all(o["fixed"] for o in item["signals"])
            else:
                assert len(item["signals"]) > (0 if pct else 8)
            order = next(
                s for s in item["signals"] if s["symbol"] != dividend_rules.BOND and s["qty"] >= 300
            )
        if pct and not bond_case:
            principal = 30000 if small else 200000
            assert item["financing"]["target"] == principal * 2
            assert item["actual"]["credit"] == 200000
            assert item["days"][-1]["reserved_cash"] <= principal
            assert item["financing"]["planned"] <= 200000
            financed = [
                o for o in item["signals"] if o.get("funding") == "融资买入" and o["qty"] >= 200
            ]
            if financed:
                order = financed[0]
            assert all(
                o.get("funding") == "现金买入"
                for o in item["signals"]
                if o["symbol"] == dividend_rules.BOND and o["side"] == "买入"
            )
        cmd = dict(
            reason="降低竞价数量",
            version=item["version"],
            action="adjust",
            qty=200,
            symbol=order["symbol"],
            due=order["due"],
        )
        endpoint = url + "/" + item["id"] + "/intervene"
        assert c.post(endpoint, json=cmd).status_code == 200
        assert c.post(endpoint, json=cmd).status_code == 409
        retry = code == "DIV-G4-C" and phase == 1 and not sell_first
        if retry:
            clock[:] = [15, 8, 40]
            with monkeypatch.context() as unavailable:
                unavailable.setattr(AuctionFeed, "rows", lambda *_args, **_kwargs: [])
                update_resonance(dividend_only=True)
            failed = current()
            assert failed["error"] and not failed["signals"]
            assert failed["signal_timing"]["next_at"].startswith("2026-12-15T08:50")
            clock[:] = [15, 8, 50]
        else:
            clock[:] = [15, 9, 15]
            assert not current()["signals"] and "竞价核验" in current()["error"]
        if bond_case and not retry:
            with monkeypatch.context() as stale:
                stale.setattr(
                    dividend_etf, "observe", lambda *a: dict(etf_quote(*a), suspension=True)
                )
                update_resonance(dividend_only=True)
                pending = current()
                assert not any(o["symbol"] == dividend_rules.BOND for o in pending["signals"])
                assert "停牌" in pending["reason"]
                assert pending["signal_timing"]["next_at"].startswith("2026-12-15T09:16")
        update_resonance(dividend_only=True)
        update_resonance(dividend_only=True)
        checked = current()
        assert not checked.get("error"), checked.get("error")
        changed = next(r for r in checked["signals"] if r["symbol"] == order["symbol"])
        assert changed["qty"] == 200
        assert checked["auction_budget"]["checked"]
        assert checked["auction_budget"]["cash"] == checked["days"][-1]["auction_reserved"]
        assert checked["auction_budget"]["loan"] <= item["auction_budget"]["loan"]
        assert checked["auction_budget"]["cash"] <= item["auction_budget"]["cash"]
        if bond_case:
            assert changed["limit"] == order["limit"]
            assert "国债 ETF 报价" not in checked["reason"]
            assert "国债 ETF 已自动核验" in changed["reason"]
            assert changed["auction_floor"] == 91.011
            assert checked["days"][-1]["bond_market"]["up_limit"] == 111.235
            with monkeypatch.context() as disabled:
                disabled.setattr(dividend_etf, "current", lambda proof: False)
                assert not current()["signals"] and "来源已变更" in current()["error"]
        elif not sell_first:
            assert changed["limit"] == 10.20
        assert checked["days"][-1]["auction_day"] == "2026-12-15"
        assert checked["signal_timing"]["updated_kind"] == "auction"
        assert checked["signal_timing"]["updated_at"].startswith(
            "2026-12-15T08:50" if retry else "2026-12-15T09:15"
        )
        assert checked["signal_timing"]["next_at"] == "2026-12-15T17:10:00+08:00"
        if journal:
            clock[:] = [15, 11, 0]
        else:
            clock[:] = [15, 19, 0]
            update_resonance()
        assert current()["signal_timing"]["updated_at"] == checked["signal_timing"]["updated_at"]
        if not journal:
            assert "回报尚未确认" in current()["error"] and not current()["signals"]
        scope = dict(portfolio_id=item["actual"]["portfolio"], account_id=item["account_id"])
        data = dict(
            **scope,
            record_date="2026-12-15",
            cash_balance="9995" if sell_first else "28995" if small else "198995",
            available_cash="9995" if sell_first else "28995" if small else "198995",
            entries=[
                dict(
                    kind="trade",
                    market="CN",
                    symbol=order["symbol"],
                    external_id="fill1",
                    traded_at="2026-12-15T09:25:00+08:00",
                    side="sell" if sell_first else "buy",
                    quantity="100",
                    price="100" if sell_first else "10",
                    commission="5",
                )
            ],
        )
        if bond_case:
            balance = "10107.30" if sell_first else "189882.70"
            data.update(cash_balance=balance, available_cash=balance)
            data["entries"][0]["price"] = "101.123"
            if pct:
                data["broker"] = dict(
                    baseline=item["actual"]["batch"],
                    debt="0",
                    credit="200000",
                    sellable={},
                )
        elif pct and not journal:
            # 刻意回填券商端改为融资的偏差成交，验证真实负债优先于原现金计划。
            loan = 1000 if broker_loan or changed.get("funding") == "融资买入" else 0
            data.update(
                cash_balance=str(principal - 1005 + loan),
                available_cash=str(principal - 1005 + loan),
                broker=dict(
                    baseline=item["actual"]["batch"],
                    debt=str(loan),
                    credit=str(200000 - loan),
                    contracts=[
                        dict(
                            contract_id="L1",
                            symbol=order["symbol"],
                            opened="2026-12-15",
                            maturity="2026-12-25",
                            principal="1000",
                            status="pending",
                        )
                    ]
                    if loan
                    else [],
                    borrowed=str(loan),
                    sellable={},
                ),
            )
            data["entries"][0]["financing_amount"] = str(loan)
        if journal:
            data["broker"] = dict(
                baseline=item["actual"]["batch"], debt=0, credit=200000 if pct else 0, sellable={}
            )
        response = c.post(PATH + "/manual", headers={"Idempotency-Key": "first"}, json=data)
        batch = response.json()
        assert batch.get("status") == "review", batch
        pending_view = current()
        assert "待确认" in pending_view["error"] and not pending_view["signals"]
        if journal:
            assert pending_view["reference_signals"] == checked["signals"]
            listing = c.get(url, params=dict(identity=item["id"], include_dividend=True)).json()
            summary = next(r for r in listing["runs"] if r["id"] == item["id"])
            assert summary["overview"]["reference_signals"]
            assert not summary["overview"]["signals"] and not summary["count"]
        assert (
            c.post(PATH + "/manual", headers={"Idempotency-Key": "retry"}, json=data).json()["id"]
            == batch["id"]
        )
        confirmed = c.put(PATH + "/" + batch["id"] + "/confirmation", params=scope, json=DECIDE)
        assert confirmed.status_code == 200, confirmed.text
        updated = current()
        assert not updated.get("error"), updated.get("error")
        position = updated["actual"]["positions"][0]
        assert position["available"] == (1900 if sell_first else 100 if bond_case else 0)
        assert position["next_available"] == position["qty"]
        if bond_case:
            assert updated["actual"]["cash"] == pytest.approx(float(balance))
            assert updated["actual"].get("debt", 0) == 0
            assert updated["positions"][0]["symbol"] == dividend_rules.BOND
            assert updated["positions"][0]["qty"] == (1900 if sell_first else 100)
            assert updated["due"] == "2026-12-16"
            return
        if journal:
            assert updated["awaiting_close"]["day"] == "2026-12-15"
            assert updated["days"] == checked["days"]
            assert updated["signals"] == checked["signals"]
            assert updated["expired"]
            clock[:] = [15, 19, 0]
            update_resonance()
            first = current()
            assert not first["error"] and not first.get("signal_replay")
            assert first["due"] != checked["due"] and not first.get("reference_signals")
            clock[:] = [16, 11, 0]

            def fill(day, key, cash, price="10"):
                entry = dict(
                    data["entries"][0],
                    external_id=key,
                    price=price,
                    traded_at=f"2026-12-{day}T10:00:00+08:00",
                )
                broker = dict(data["broker"], baseline=current()["actual"]["batch"])
                payload = dict(
                    data,
                    entries=[entry],
                    broker=broker,
                    record_date=f"2026-12-{day}",
                    cash_balance=str(cash),
                    available_cash=str(cash),
                )
                draft = c.post(
                    PATH + "/manual", headers={"Idempotency-Key": key}, json=payload
                ).json()
                assert draft["status"] == "review", draft.get("findings")
                result = c.put(
                    PATH + "/" + draft["id"] + "/confirmation", params=scope, json=DECIDE
                )
                assert result.status_code == 200, result.text
                state = current()
                assert not state["error"], state["error"]
                return state

            pending = fill(16, "next", 197990)
            assert pending["awaiting_close"]["day"] == "2026-12-16"
            mixed = fill(15, "intraday", 197035, "9.50")
            assert mixed["signal_replay"]["end"] == "2026-12-15"
            assert mixed["positions"][0]["qty"] == 200
            assert mixed["actual"]["positions"][0]["qty"] == 300
            assert mixed["positions"][0]["cost"] == pytest.approx(9.80)
            assert mixed["actual"]["positions"][0]["cost"] == pytest.approx(2965 / 300, abs=0.0001)
            assert mixed["cash"] == 198040 and mixed["actual"]["cash"] == 197035
            assert (
                mixed["actual"]["trades_by_day"]["2026-12-16"]
                == pending["actual"]["trades_by_day"]["2026-12-16"]
            )
            assert_live_reversal(c, PATH, scope, current, pending, mixed)
            clock[:] = [16, 19, 0]
            update_resonance()
            before = current()
            assert not before["error"], before["error"]
            after = fill(15, "late", 196985)
            assert after["signal_replay"]["count"] == 2
            assert after["days"][0] == before["days"][0]
            assert after["days"][1]["issued"] == before["days"][1]["signals"]
            assert [r["positions"][0]["qty"] for r in after["days"][1:]] == [200, 300]
            assert [r["cash"] for r in after["days"][1:]] == [197990, 196985]
            assert [r["equity"] for r in after["days"][1:]] == [199990, 199985]
            assert after["actual"]["positions"][0]["qty"] == 300
            assert_live_reversal(c, PATH, scope, current, before, after)
            before_flow = current()
            entry_flow = dict(
                kind="cash_flow",
                cash_flow_type="deposit",
                external_id="backfill-flow",
                occurred_at="2026-12-15T14:00:00+08:00",
                amount="50000",
            )
            payload = dict(
                data,
                entries=[entry_flow],
                record_date="2026-12-15",
                cash_balance="247990",
                available_cash="247990",
                broker=dict(data["broker"], baseline=before_flow["actual"]["batch"]),
            )
            draft = c.post(
                PATH + "/manual", headers={"Idempotency-Key": "backfill-flow"}, json=payload
            ).json()
            assert draft.get("status") == "review", draft
            saved = c.put(PATH + "/" + draft["id"] + "/confirmation", params=scope, json=DECIDE)
            assert saved.status_code == 200, saved.text
            after_flow = current()
            assert not after_flow.get("error"), after_flow.get("error")
            assert after_flow["days"][0] == before_flow["days"][0]
            assert after_flow["actual"]["trades_by_day"] == before_flow["actual"]["trades_by_day"]
            for earlier, rebuilt in zip(
                before_flow["days"][1:], after_flow["days"][1:], strict=True
            ):
                assert rebuilt["cash"] == earlier["cash"] + 50000
                assert rebuilt["positions"] == earlier["positions"]
                assert rebuilt["basis"]["net_flow"] == 50000
                assert rebuilt["equity"] == earlier["equity"] + 50000
                assert rebuilt["allocation"]["risk_day"] == "2026-12-15"
            assert after_flow["signals"] != before_flow["signals"]
            assert_live_reversal(c, PATH, scope, current, before_flow, after_flow)
            assert after["due"] == "2026-12-17"
            return
        assert updated["due"] == "2026-12-16"
        if pct:
            if small:
                assert updated["days"][0]["shadow_active"]
                assert updated["days"][-1]["shadow_book"]["positions"]
            assert updated["debt"] == loan
            assert updated["equity"] == pytest.approx(principal - 5)

            def change(value):
                return c.post(
                    endpoint,
                    json=dict(
                        version=current()["version"],
                        reason="调整融资预算",
                        action="financing",
                        financing_pct=value,
                    ),
                )

            for invalid in [-1, 101, 0.5, True]:
                assert change(invalid).status_code == 422
            for value in (37, 1, 0, 100):
                assert change(value).status_code == 422
            latest = current()
            assert latest["debt"] == loan
            assert latest["financing_pct"] == 100
            if loan:
                assert latest["financing"]["repay_due"] == 1000
                assert all(v["side"] != "买入" for v in latest["signals"])
                cash_return = dict(
                    **scope,
                    record_date="2026-12-15",
                    cash_balance=str(principal - 1005),
                    available_cash=str(principal - 1005),
                    broker=dict(
                        baseline=latest["actual"]["batch"],
                        debt="0",
                        credit="200000",
                        repaid="1000",
                        sellable={},
                    ),
                    entries=[],
                )
                repayment = c.post(
                    PATH + "/manual", headers={"Idempotency-Key": "repayment"}, json=cash_return
                ).json()
                assert repayment.get("status") == "review", repayment
                posted = c.put(
                    PATH + "/" + repayment["id"] + "/confirmation", params=scope, json=DECIDE
                )
                assert posted.status_code == 200, posted.text
                assert current()["actual"]["debt"] == 0
                assert current()["equity"] == pytest.approx(principal - 5)
            locked = current()
            clock[:] = [16, 9, 16]
            assert change(29).status_code == 422
            assert not current().get("financing_locked_until")
            assert current()["original"] == locked["original"]
            return
        if sell_first:
            assert updated["actual"]["cash"] == 9995
            assert updated["positions"][0]["qty"] == 1900
            assert 0 < updated["days"][-1]["reserved_cash"] <= 9995
            assert updated["days"][0]["reserved_cash"] == 0
        else:
            assert updated["actual"]["cash"] == (28995 if small else 198995)
            assert updated["actual"]["debt"] == 0
            assert updated["positions"][0]["qty"] == 100
            remaining = next(
                (r["qty"] for r in updated["signals"] if r["symbol"] == order["symbol"]), 0
            )
            if code in dividend_rules.G4_VARIANTS:
                from app.services.strategy_runtime.dividend.publication import initial_frames

                frame = initial_frames()[phase - 1]
                raw = frame["J5" if code == "DIV-G4-A" else "J2"]
                core = sorted(raw, key=lambda k: (-raw[k], k))[
                    : len(updated["days"][0]["selection"]["core"])
                ]
                assert updated["days"][0]["selection"]["core"] == core
                fraction = 0.8 if code in ("DIV-G4-A", "DIV-G4-C") else 0.9
                weight = fraction * raw[order["symbol"]] / sum(raw[k] for k in core)
                assert updated["days"][0]["selection"] == updated["days"][-1]["selection"]
                base = updated["days"][-1]["allocation"]["stock_base"]
                from app.domain.strategy_kernel import dividend_fees

                expected = dividend_fees.affordable_qty(
                    0.98 * base * weight - 1000, 10.30, 100, "2026-12-16"
                )
                room = min(updated["equity"] * 0.22, updated["equity"] * 0.25) - 1000
                if small:
                    assert updated["days"][0]["shadow_active"]
                    assert updated["days"][-1]["shadow_book"]["positions"]
                    assert updated["days"][-1]["shadow_book"]["first_day"] == "2026-12-14"
                    assert updated["days"][-1]["reserved_cash"] <= 28995
                else:
                    assert remaining == min(expected, int(room / 10.30 / 100) * 100)
            else:
                assert remaining < order["qty"]
        if not sell_first or code in dividend_rules.G4_VARIANTS:
            others = [k for k in LIVE_CODES if k != code and k not in dividend_rules.HF_VERSIONS]
            other = (
                next((k for k in others if k in dividend_rules.G4_VARIANTS), others[0])
                if small
                else others[(phase - 1 + 2 * int(sell_first)) % len(others)]
            )
            switch = dict(
                version=updated["version"], action="switch", strategy=other, reason="更换核心数量"
            )
            assert c.post(endpoint, json=switch).status_code == 409
            pause = c.post(
                endpoint, json=dict(version=updated["version"], action="pause", reason="核对回填")
            )
            assert pause.status_code == 200
            switch["version"] = pause.json()["version"]
            if account == "ordinary":
                for margin in dividend_rules.HF_VERSIONS:
                    rejected = c.post(endpoint, json={**switch, "strategy": margin})
                    assert rejected.status_code == 422
                    assert rejected.json()["detail"] == "融资策略仅支持信用账户"
            assert c.post(endpoint, json={**switch, "strategy": code}).status_code == 422
            assert c.post(endpoint, json={**switch, "strategy": "DIV-G4-B6"}).status_code == 410
            for retired in dividend_rules.RETIRED:
                assert c.post(endpoint, json={**switch, "strategy": retired}).status_code == 422
            assert current()["active"] and current()["paused"]
            outcome = c.post(endpoint, json=switch)
            assert outcome.status_code == 200, outcome.text
            assert outcome.json()["account_id"] == scope["account_id"]
            assert not current()["active"]
            new = c.get(
                url, params=dict(identity=outcome.json()["id"], include_dividend=True)
            ).json()["run"]
            assert new["strategy"] == other and new["phase"] == phase and not new.get("error")
            assert new["positions"] == updated["positions"] and new["cash"] == updated["cash"]
            assert len(new["days"]) == 1 and not new.get("changes")
            if small and other in dividend_rules.G4_VARIANTS:
                assert new["days"][0]["shadow_book"]["first_day"] == "2026-12-15"
                assert not new["days"][0]["shadow_book"]["positions"]
            clock[0] = 16
            update_resonance()
            no_fill = {
                **data,
                "entries": [],
                "record_date": "2026-12-16",
                "broker": dict(
                    baseline=batch["id"],
                    debt=0,
                    credit=0,
                    sellable={order["symbol"]: 1900 if sell_first else 100},
                ),
            }
            receipt = c.post(
                PATH + "/manual", headers={"Idempotency-Key": "no-fill"}, json=no_fill
            ).json()
            assert receipt["status"] == "review", receipt.get("findings")
            confirmed = c.put(
                PATH + "/" + receipt["id"] + "/confirmation", params=scope, json=DECIDE
            )
            assert confirmed.status_code == 200, confirmed.text
            after = c.get(url, params=dict(identity=new["id"], include_dividend=True)).json()["run"]
            assert not after["error"] and after["due"] == "2026-12-17"
            assert (
                after["cash"] == new["cash"]
                and after["positions"][0]["qty"] == new["positions"][0]["qty"]
            )
            assert after["positions"][0]["available"] == after["positions"][0]["qty"]
            with factory() as db:
                assert db.scalar(select(func.count()).select_from(Order)) == 0
            return
        clock[0] = 16
        update_resonance()
        update_resonance()
        final = current()
        assert "回报尚未确认" in final["error"] and not final["signals"]
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(Order)) == 0


def test_开盘复核拒绝越界报价停牌及风险警示():
    from app.domain.resonance_controls import Intervention, adjust, effective
    from app.workers.celery_app import celery_app

    due = date(2026, 12, 16)

    class Morning(Feed):
        def rows(self, key, **params):
            assert params["trade_date"] == "20261216"
            if key == "stock_st":
                return [{"ts_code": "600002.SH"}]
            assert key == "stk_limit"
            return [
                dict(ts_code=f"{600000 + i}.SH", up_limit=11, down_limit=9) for i in range(3600)
            ]

        def suspended(self, day):
            return {"600003.SH"}

    symbols = [f"{600000 + i}.SH" for i in range(5)]
    orders = [
        dict(
            symbol=s,
            side="卖出" if i == 0 else "买入",
            qty=200,
            limit=[None, 12, 10, 10, 8][i],
            reason="测试",
            due=str(due),
        )
        for i, s in enumerate(symbols)
    ]
    state = dict(
        days=[dict(opening_cash=5000)],
        cash=5000,
        balance=5000,
        signals=orders,
        reason="测试",
        due=str(due),
        changes={symbols[2]: dict(orders[2], qty=100)},
    )
    for _ in range(2):
        preopen.auction_check(Morning(), due, state)
        assert [(s["symbol"], s["limit"]) for s in effective(state)] == [
            (symbols[0], 9),
            (symbols[1], 11),
        ]
        assert len(state["days"][-1]["proposed"]) == 5
        assert len(state["days"][-1]["blocked"]) == 3
    with pytest.raises(ValueError, match="下限"):
        adjust(
            state,
            Intervention(
                version=1,
                action="adjust",
                symbol=symbols[1],
                qty=100,
                limit=8,
                reason="调整",
                due=str(due),
            ),
        )
    assert celery_app.conf.beat_schedule["dividend-auction-check"]["kwargs"]["dividend_only"]


def test_盘前行情不完整不发布():
    class Partial(Feed):
        def rows(self, key, **params):
            return [{"ts_code": "600000.SH"}]

    with pytest.raises(FeedError, match="缺失或重复"):
        preopen.auction_check(
            Partial(),
            date(2026, 12, 16),
            dict(due="2026-12-16", days=[{}], signals=[dict(symbol="600000.SH")]),
        )


def test_持仓除权日禁止执行旧价委托():
    class Morning(Feed):
        def rows(self, key, **params):
            if key == "stock_st":
                return []
            return [
                dict(ts_code=f"{600000 + i}.SH", up_limit=11, down_limit=9) for i in range(3500)
            ]

        def suspended(self, day):
            return set()

        def dividend_events(self, day):
            return [
                dict(
                    ts_code="600000.SH",
                    div_proc="实施",
                    imp_ann_date="20241104",
                    ex_date="20241108",
                )
            ]

    state = dict(
        days=[dict(opening_cash=10000)],
        cash=10000,
        balance=10000,
        positions=[dict(symbol="600000.SH")],
        signals=[dict(symbol="600000.SH", side="买入", limit=10, qty=100, reason="补仓")],
        due="2024-11-08",
        reason="测试",
    )
    preopen.auction_check(Morning(), date(2024, 11, 8), state)
    assert not state["signals"] and "除权除息" in state["days"][-1]["blocked"]["600000.SH"]


@pytest.mark.parametrize("code", list(dividend_rules.ALL_NAMES))
@pytest.mark.parametrize("phase", [1, 2, 3])
@pytest.mark.parametrize(
    "moment",
    [
        "2026-12-11T19:00",
        "2026-12-12T15:00",
        "2026-12-13T23:59",
        "2026-12-14T09:12",
        "2026-12-14T09:24",
        "2026-12-14T09:25",
        "2026-12-14T15:30",
    ],
)
def test_首次绑定只启动未过期竞价(code, phase, moment, monkeypatch):
    from app.services.strategy_runtime import tracking as service

    now = datetime.fromisoformat(moment)
    monkeypatch.setattr(service, "now_china", lambda: now)
    monkeypatch.setattr(div, "enabled_tushare_source", lambda: True)
    monkeypatch.setattr(div, "read_market_listings", lambda _: [])
    run = ResonanceRun(
        mode="live", strategy=code, created_at=now, state={**initial(100000), "phase": phase}
    )
    actual = {"cash": 100000, "balance": 100000, "positions": []}
    if code in dividend_rules.HF_VERSIONS:
        actual.update(broker=dict(current=True), credit=100000)
    run.state = process(run, Feed(), date(2026, 12, 11), actual)
    if moment >= "2026-12-14T09:25":
        assert not run.state["signals"] and not run.state["days"] and "first_day" not in run.state
        now = datetime(2026, 12, 14, 19)
        run.state = process(run, Feed(), now.date(), actual)
        assert run.state["due"] == "2026-12-15" and run.state["first_day"] == "2026-12-14"
    else:
        assert run.state["due"] == "2026-12-14" and run.state["first_day"] == "2026-12-11"
    assert run.state["signals"] and run.state["target_day"] == "2026-12-11"
    assert run.state["rebalance"] == div.weekly_target(code, phase)["rebalance"]


def test_信用与普通账户费用整手边界及免佣国债():
    from app.domain.dividend_manual import auction_budget
    from app.domain.strategy_kernel import dividend_fees

    for day in ("2014-01-03", "2026-12-16"):
        assert dividend_fees.trade_fee(25080, False, day) == 7.41
        assert dividend_fees.trade_fee(49980, False, day) == 14.76
        assert dividend_fees.trade_fee(48210, True, day) == 38.35
        assert dividend_fees.trade_fee(10000, True, day) == 10.10
        assert dividend_fees.trade_fee(100000, False, day, "ordinary") == 12.54
        assert dividend_fees.affordable_qty(100029.54, 100, 100, day) == 1000
        assert dividend_fees.affordable_qty(100029.53, 100, 100, day) == 900
        assert dividend_fees.affordable_qty(100012.54, 100, 100, day, "ordinary") == 1000
        orders = [dict(symbol=dividend_rules.BOND, qty=100, limit=100.123, side="买入")]
        assert auction_budget(orders, dividend_rules.BOND, day).cash == 10012.30


def test_红利账户即使有授信也拒绝带债运行():
    from app.domain.dividend_manual import plan

    s = "600000.SH"
    day = "2026-12-15"
    state = dict(
        days=[],
        positions=[dict(symbol=s, qty=15000, available=400, bought="2026-12-01", cost=10)],
        balance=0,
        cash=0,
        debt=50000,
        credit=80000,
        basis={},
        first_day="2026-12-01",
    )
    target = dict(
        day=day, rebalance="2026-12-01", weights={s: 1}, weak=[], equity=0.8, sectors={s: "银行"}
    )
    with pytest.raises(ValueError, match="独立现金账户"):
        plan(
            state,
            target,
            {s: dict(close=10), dividend_rules.BOND: dict(close=100, volume=10000)},
            {},
            day,
            "2026-12-16",
            "test",
            bond=dividend_rules.BOND,
            weekly=False,
            sessions=[day],
        )
    assert not state["days"]


@pytest.mark.parametrize("code", list(dividend_rules.PRIMARY))
def test_红利非调仓日空仓重算与区间独立(code, monkeypatch):
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: True)
    start = date(2026, 10, 13)
    end = date(2026, 11, 4)

    def run(capital, until, compact=False):
        return historical.recalculate(code, 3, capital, start, until, compact)

    if code in dividend_rules.G4_VARIANTS:
        with pytest.raises(ValueError):
            run(29999, start)
    single = run(30000 if code in dividend_rules.G4_VARIANTS else 0.01, start)
    assert single["annual"] is None and single["orders"] == [] and single["positions"] == [[]]
    result = run(123456.78, end)
    assert result["capital"] == 123456.78
    assert result["daily"][0][1:4] == [123456.78, 0, 0]
    assert result["daily"][0][6:] == [0, 0, 0, 0, 0]
    assert result["positions"][0] == [] and result["positions"][1]
    assert all(str(start) <= signal < day <= str(end) for signal, day, *_ in result["orders"])
    assert result["orders"] != run(200000, end)["orders"]
    shorter = run(123456.78, date(2026, 10, 23), True)
    assert shorter["daily"] == result["daily"][: len(shorter["daily"])]
    assert shorter["orders"] == shorter["positions"] == []
    assert result["coverage"] == {"start": "2014-01-03", "end": "2026-12-17"}
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: False)
    with pytest.raises(FeedError):
        run(123456.78, end)
    with pytest.raises(FeedError):
        historical.replay_inputs(b"invalid")


@pytest.mark.parametrize(
    ("code", "phase", "amount"),
    [("DIV-P12-M", 1, 10), ("DIV-P08-M", 2, 10), ("DIV-P16-M", 3, 50)],
)
def test_红利重算逐日及逐笔对照冻结研究(code, phase, amount, monkeypatch):
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: True)
    original = historical.history(code, phase, amount)
    from app.infrastructure.wealth_quant.series.replay import dividend_replay

    result = dividend_replay.audit_frozen(
        historical.replay_inputs(historical.FILE.with_name("dividend_replay.json.gz").read_bytes()),
        code,
        phase,
        amount * 10000,
        None,
        "2026-12-15",
    )
    for row, expected in zip(result["daily"], original["daily"], strict=True):
        assert row[0] == expected[0]
        assert row[1 : len(expected)] == pytest.approx(expected[1:], abs=0.000051)
    for order, expected in zip(result["orders"], original["orders"], strict=True):
        assert order[:5] == expected[:5] and order[6] == expected[6]
        assert round(order[5] * 10000) / 10000 == expected[5]


@pytest.mark.parametrize(
    "code,phase,count,nav",
    [
        ("DIV-P16-M", 1, 2061, 755618.47),
        ("DIV-P12-M", 1, 2104, 915079.20),
        ("DIV-G4-C", 1, 2260, 2960470.97),
        ("DIV-G4-B6", 1, 2194, 2835168.67),
        ("DIV-G4-HF", 1, 1831, 22715969.53),
        ("DIV-G4-J40", 1, 1590, 20967318.31),
        ("DIV-P16-M", 2, 2116, 746000.36),
        ("DIV-P12-M", 2, 2131, 918564.35),
        ("DIV-G4-C", 2, 2384, 2579885.21),
        ("DIV-G4-B6", 2, 2296, 2540373.22),
        ("DIV-G4-HF", 2, 1839, 17834637.96),
        ("DIV-G4-J40", 2, 1547, 15645980.81),
        ("DIV-P16-M", 3, 2101, 798247.81),
        ("DIV-P12-M", 3, 2169, 967808.33),
        ("DIV-G4-C", 3, 2364, 2853550.97),
        ("DIV-G4-B6", 3, 2304, 3182068.25),
        ("DIV-G4-HF", 3, 1852, 25942099.67),
        ("DIV-G4-J40", 3, 1559, 13205027.12),
    ],
)
def test_长青红利十万元全期回放(code, phase, count, nav, monkeypatch):
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: True)
    result = historical.recalculate(code, phase, 100000, None, None)
    assert len(result["orders"]) == count
    assert len(result["positions"]) == len(result["daily"]) == 3150
    assert round(result["daily"][-1][1], 2) == nav
    if code in dividend_rules.HF_VERSIONS:
        rows = dividend_credit.execution_rows(result)["orders"]
        original = result["orders"]
        assert len(rows) == len(original) + sum(bool(r[12]) for r in original)
        assert all(r[11] in ("现金买入", "融资买入") for r in rows if r[7] > 0)
        assert [r for r in rows if r[7] < 0] == [r for r in original if r[7] < 0]
        for index in (3, 5, 7):
            assert sum(r[index] for r in rows) == pytest.approx(sum(r[index] for r in original))
        assert result["version"] == dividend_rules.HF_VERSIONS[code]
        assert result["financing_pct"] == 100
        assert all(1 + d[1] / d[8] >= 1.4 for d in result["daily"] if d[8])
    assert all(row[4] + row[5] >= -0.005 for row in result["daily"])
    assert all(
        d < execution and (not filled or filled == requested)
        for d, execution, _, filled, _, _, _, requested, *_ in result["orders"]
        if code in dividend_rules.G4_VARIANTS
    )


def test_增强进取输入损坏拒绝回放():
    with pytest.raises(FeedError, match="校验失败"):
        historical.g4_inputs(b"bad")


def test_长青红利增量篡改拒绝加载(monkeypatch):
    from app.infrastructure.wealth_quant.series.dividend import extension as inc

    monkeypatch.setattr(inc, "DIGEST", "0" * 64)
    with pytest.raises(FeedError, match="增量校验失败"):
        inc.extend({}, True)


def test_长青红利按登记库存计提到分():
    rows = {"2014-06-04": {"positions": [{"symbol": "A", "qty": 100}]}}
    event = div._right(rows, "20140604", "A", "cash_div_tax", "20140609", 0.13335)
    assert event["value"] == round(100 * 0.13335, 2)


@pytest.mark.parametrize(
    "code,phase,capital,old,new",
    [
        ("DIV-P16-M", 3, 145000, "2025-09-26", "2025-09-29"),
        ("DIV-P12-M", 1, 255000, "2026-06-30", "2026-07-01"),
    ],
)
def test_国债分红到账日不预支(code, phase, capital, old, new, monkeypatch):
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: True)
    result = historical.recalculate(code, phase, capital, None, date.fromisoformat(new))
    before, paid, filled = result["daily"][-3:]
    assert before[10] > 0 and paid[10] == 0
    assert paid[5] == pytest.approx(before[5] + before[10])
    assert before[5] < paid[5] - filled[5] <= paid[5]
    assert [
        (r[0], r[1], r[3]) for r in result["orders"] if r[2] == dividend_rules.BOND and r[1] >= old
    ] == [(old, new, 100)]


@pytest.mark.parametrize("code", dividend_rules.PRIMARY)
def test_等效本金参数和任意日回放(code, monkeypatch):
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: True)
    if code in dividend_rules.HF_VERSIONS:
        with pytest.raises(ValueError, match="已固定"):
            historical.recalculate(code, 2, 30000, None, None, False, 37)
        a = historical.recalculate(code, 2, 30000, date(2024, 2, 7), date(2025, 3, 14))
        assert a["financing_pct"] == 100 and a["orders"]
        return
    for pct in (1, 37, 100):
        a = historical.recalculate(code, 2, 30000, date(2024, 2, 7), date(2025, 3, 14), False, pct)
        assert a["financing_pct"] == pct
        assert a["daily"][0][1] == 30000
        assert a["daily"][0][8:10] == [0, 0]
        assert all(
            r[4] >= -0.005 and abs(sum(r[2:6]) - r[8] + r[10] - r[1]) < 0.005 for r in a["daily"]
        )
        assert all(
            not r[12] and r[11] != "融资买入" for r in a["orders"] if r[2] == dividend_rules.BOND
        )
        assert all(sum(p["qty"] for p in r[12]) == r[7] for r in a["orders"] if r[12])
    for pct in (True, -1, 101, 1.5):
        with pytest.raises(ValueError):
            historical.recalculate(code, 2, 100000, None, None, False, pct)


def test_融资预算受三重限制且按自然日单利计息():
    from app.services.strategy_runtime.dividend.reference import accrue

    state = dict(
        financing_pct=37,
        credit=30000,
        financing_limit=25000,
        debt=10000,
        days=[{"day": "2026-12-11"}],
        interest=0,
    )
    assert dividend_credit.budget(state, 100000)["room"] == 15000
    assert dividend_credit.budget(state | dict(credit=2000), 100000)["room"] == 2000
    assert dividend_credit.budget(state | dict(financing_limit=None), 100000)["room"] == 27000
    accrue(state, "2026-12-14")
    state["days"][-1]["day"] = "2026-12-14"
    accrue(state, "2026-12-15")
    assert state["interest"] == pytest.approx(10000 * 0.04 * 4 / 365)
    assert dividend_credit.budget(state | dict(financing_pct=0), 100000)["excess"] == state["debt"]


@pytest.mark.parametrize("code", dividend_rules.PRIMARY)
def test_休市余额不能放行未收盘交易或未来账单(code, monkeypatch):
    from app.services.strategy_runtime import tracking as service

    now = datetime(2026, 12, 14, 9, 12)
    monkeypatch.setattr(service, "now_china", lambda: now)
    run = ResonanceRun(
        mode="live", strategy=code, created_at=now, state=dict(initial(100000), phase=1)
    )
    base = dict(cash=100000, balance=100000, positions=[], broker=dict(current=True))
    for update in [
        dict(as_of="2026-12-14"),
        dict(as_of="2026-12-15"),
        dict(as_of="2026-12-13", trades_by_day={"2026-12-14": []}),
    ]:
        with pytest.raises(FeedError, match="账本晚于|今日成交"):
            process(run, Feed(), date(2026, 12, 11), base | update)
    assert not run.state["days"] and not run.state["signals"]


@pytest.mark.parametrize("filled", [True, False])
def test_dividend_execution_rows(filled):
    """现金和融资分单列示，成交费用守恒，未成交保留委托量，卖出不拆。"""
    day = "2026-11-03"
    parts = [dict(qty=200, funding="现金买入"), dict(qty=100, funding="融资买入")]
    fee = dividend_credit.parts_cost({"parts": parts}, 10, day)[2] if filled else 0
    buy = [
        "2026-11-02",
        day,
        "600000.SH",
        300 if filled else 0,
        10 if filled else None,
        fee,
        "成交" if filled else "未成交",
        300,
        11,
        None,
        10,
        "分笔买入",
        parts,
    ]
    sell = ["2026-11-02", day, "600001.SH", -300, 10, 6, "成交", -300, None, 9, 10, None, None]
    result = {"financing_pct": 100, "orders": [buy, sell]}
    cash, margin, sale = dividend_credit.execution_rows(result)["orders"]
    assert [cash[11], margin[11]] == ["现金买入", "融资买入"]
    assert [cash[7], margin[7]] == [200, 100]
    assert [cash[3], margin[3]] == ([200, 100] if filled else [0, 0])
    assert cash[5] + margin[5] == pytest.approx(fee)
    assert sale == sell and buy[7] == 300 and buy[12] == parts


@pytest.mark.parametrize("code", dividend_rules.PRIMARY)
def test_红利盘前入金与空仓全部转出后再入金(code, monkeypatch):
    now = datetime(2026, 12, 11, 19)
    monkeypatch.setattr("app.services.strategy_runtime.tracking.now_china", lambda: now)
    monkeypatch.setattr(div, "enabled_tushare_source", lambda: True)
    monkeypatch.setattr(div, "read_market_listings", lambda _: [])
    pct = 100 if code in dividend_rules.HF_VERSIONS else 0
    run = ResonanceRun(
        mode="live",
        strategy=code,
        created_at=now,
        state=dict(initial(100000), phase=1, financing_pct=pct),
    )
    actual = dict(
        cash=100000, balance=100000, positions=[], broker=dict(current=True), credit=100000
    )
    cut = now.date()
    run.state = process(run, Feed(), cut, actual)
    now = datetime(2026, 12, 14, 8, 30)
    actual.update(
        cash=150000,
        balance=150000,
        net_flow=50000,
        as_of=str(now.date()),
        flow_day=str(now.date()),
        non_flow_day="",
        closing_basis=run.state["basis"],
    )
    run.state = process(run, Feed(), cut, actual)
    assert run.state["equity"] == 150000 and run.state["days"][-1]["equity"] == 100000
    assert run.state["days"][-1]["basis"]["net_flow"] == 0
    assert process(run, Feed(), cut, actual) == run.state
    for day, amount in [(14, 0), (15, 0), (16, 120000)]:
        now = datetime(2026, 12, day, 19)
        actual.update(cash=amount, balance=amount, net_flow=amount - 100000, as_of=str(now.date()))
        run.state = process(run, Feed(), now.date(), actual)
        assert run.state["equity"] == amount
        assert bool(run.state["signals"]) == bool(amount)
        assert run.state["days"][-1]["reserved_cash"] <= amount


@pytest.mark.parametrize("code", ["DIV-P16-M", "DIV-P12-M"])
def test_国债低开不得穿透卖出限价(code):
    from app.infrastructure.wealth_quant.series.replay import dividend_replay

    data = historical.replay_inputs(
        historical.FILE.with_name("dividend_replay.json.gz").read_bytes()
    )
    end = "2016-01-01"
    baseline = dividend_replay.replay(data, code, 1, 100000, None, end)
    sale = next(o for o in baseline["orders"] if o[2] == dividend_rules.BOND and o[3] < 0)
    rows = list(data["rows"])
    i = next(i for i, row in enumerate(rows) if row[0] == sale[1])
    rows[i] = list(rows[i])
    rows[i][1] = sale[8] - 0.001
    result = dividend_replay.replay(dict(data, rows=rows), code, 1, 100000, None, sale[1])
    blocked = next(o for o in result["orders"] if o[1] == sale[1] and o[2] == dividend_rules.BOND)
    assert blocked[3:9] == [0, None, 0, "低于卖出限价", sale[7], sale[8]]
    assert result["daily"][-1][3] == pytest.approx(baseline["daily"][i][3] - sale[7] * rows[i][2])
