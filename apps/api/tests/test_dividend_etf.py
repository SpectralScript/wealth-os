"""固定竞价时钟和行情响应，走真实契约校验与委托计算。"""

from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
from wealth_quant.providers.futu_openapi import FutuOpenAPIError

from app.core.time import CHINA_TZ
from app.domain.dividend_manual import BOND
from app.domain.resonance_controls import effective
from app.infrastructure import managed_futu
from app.infrastructure.managed_data import DataReadAdmission
from app.infrastructure.wealth_quant.series.dividend import etf as etf
from app.services.strategy_runtime.preopen import auction_check

NOW = datetime(2026, 12, 18, 9, 16, tzinfo=CHINA_TZ)
DAY = NOW.date()


@pytest.fixture
def market(monkeypatch):
    bounds = [
        dict(
            ts_code=BOND, trade_date="20261218", pre_close=100, down_limit=90.111, up_limit=110.222
        )
    ]
    snapshot = dict(
        code="SH.511010",
        data_date=str(DAY),
        update_time=int(NOW.timestamp() * 1000),
        last_price=100.125,
        suspension=False,
        sec_status="NORMAL",
    )
    sources = {
        key: DataReadAdmission(key, "v1", key, 1)
        for key in ("etf_auction_limits", "futu_etf_auction")
    }
    calls = []

    def fetch(endpoint, **kw):
        assert endpoint == "etf_limit" and kw["ts_code"] == BOND and kw["trade_date"] == "20261218"
        calls.append(endpoint)
        return SimpleNamespace(batches=[SimpleNamespace(to_pylist=lambda: bounds)])

    @contextmanager
    def signed(item):
        assert item == "futu_etf_auction"

        def response(method, path, *, body):
            assert method == "POST" and body == {"code_list": ["SH.511010"]}
            calls.append("snapshot")
            if not sources.get(item):
                raise FutuOpenAPIError("permission", "无权限")
            return dict(ret_code=0, data=dict(snapshot_list=[snapshot]))

        yield response, sources.get(item)

    monkeypatch.setattr(managed_futu, "_admitted_transport", signed)
    monkeypatch.setattr(etf, "standard_data_admission", sources.get)
    monkeypatch.setattr(etf, "now_china", lambda: NOW)
    source = SimpleNamespace(
        source_id="etf_auction_limits",
        source_revision=1,
        provider=lambda **kw: SimpleNamespace(fetch_native=fetch),
    )
    feed = SimpleNamespace(source=source, proof=sha256())
    order = dict(
        symbol=BOND, qty=200, side="买入", close=100, limit=111, reason="防御", due=str(DAY)
    )
    state = dict(
        days=[dict(opening_cash=50000)],
        cash=50000,
        balance=50000,
        reason="计划",
        due=str(DAY),
        signals=[order],
    )
    return feed, state, bounds, snapshot, sources, calls


@pytest.mark.parametrize(
    ("side", "limit", "expected"),
    [("买入", 111, 110.222), ("卖出", 90, 90.111), ("买入", 89, None), ("卖出", 112, None)],
)
def test_按方向收紧三位限价且保留来源(market, side, limit, expected):
    feed, state, _, quote, _, calls = market
    quote["sec_status"] = "TO_BE_OPEN"
    state["signals"][0].update(side=side, limit=limit)
    auction_check(feed, DAY, state)
    assert calls == ["etf_limit", "snapshot"]
    log = state["days"][-1]
    assert etf.current(log["bond_market"]) and log["auction_proof"] == feed.proof.hexdigest()
    if expected:
        assert effective(state)[0]["limit"] == expected
        assert "快照价 100.125 元" in effective(state)[0]["reason"]
    else:
        assert not effective(state) and BOND in log["blocked"]


@pytest.mark.parametrize(
    "failure",
    [
        "停牌",
        "未知",
        "错日",
        "错码",
        "过期",
        "未来",
        "重复",
        "错界",
        "精度",
        "无价",
        "无状态",
        "除息",
        "禁用",
        "越权",
        "修订",
        "盘后",
    ],
)
def test_拒绝异常国债并保留缩单等待自动恢复(market, failure):
    feed, state, bounds, q, sources, _ = market
    original = q.copy(), bounds[0].copy(), sources.copy()
    state["changes"] = {BOND: dict(state["signals"][0], qty=100, manual=True)}
    if failure == "停牌":
        q["suspension"] = True
    if failure == "未知":
        q["sec_status"] = "NONE"
    if failure == "错日":
        bounds[0]["trade_date"] = "20261217"
    if failure == "错码":
        q["code"] = "SH.510300"
    if failure == "过期":
        q["update_time"] -= 121000
    if failure == "未来":
        q["update_time"] += 1000
    if failure == "重复":
        bounds.append(bounds[0])
    if failure == "错界":
        bounds[0]["down_limit"] = 101
    if failure == "精度":
        bounds[0]["up_limit"] = 111.0001
    if failure == "无价":
        q.pop("last_price")
    if failure == "无状态":
        q.pop("suspension")
    if failure == "除息":
        bounds[0]["pre_close"] = 99
    if failure == "禁用":
        sources.clear()
    if failure == "越权":
        sources.pop("futu_etf_auction")
    if failure == "修订":
        feed.source.source_revision = 2
    if failure == "盘后":
        q["sec_status"] = "AFTER_COMBINATION"
    auction_check(feed, DAY, state)
    assert not effective(state) and state["days"][-1]["bond_pending"]
    q.update(original[0])
    bounds[:] = [original[1]]
    sources.update(original[2])
    feed.source.source_revision = 1
    auction_check(feed, DAY, state)
    assert effective(state)[0]["qty"] == 100
    assert not state["days"][-1].get("bond_pending")


def test_股票计划不依赖国债授权且混合计划只拦截国债(market):
    feed, state, _, _, sources, calls = market
    sources.clear()
    feed.rows = lambda key, **kw: (
        [dict(ts_code=f"{600000 + i}.SH", up_limit=11, down_limit=9) for i in range(3500)]
        if key == "stk_limit"
        else [dict(ts_code="600001.SH", trade_date="20261218")]
    )
    feed.suspended = lambda day: set()
    state["signals"].append(dict(state["signals"][0], symbol="600000.SH", limit=10))
    auction_check(feed, DAY, state)
    assert [o["symbol"] for o in effective(state)] == ["600000.SH"]
    assert calls == []
    state["days"] = [dict(opening_cash=50000)]
    state["reason"] = "股票"
    auction_check(feed, DAY, state)
    assert "国债" not in state["reason"] and "bond_pending" not in state["days"][-1]
