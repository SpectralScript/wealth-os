"""首笔建仓的补差须可重放、可过期，不得绕开手动调整。"""

from copy import deepcopy

import pytest

from app.domain.strategy_kernel import ddr_recovery, initial
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from tests.test_ddr_auction import S, frame


@pytest.mark.parametrize("profile", ddr_recovery.RECOVERY)
@pytest.mark.parametrize("revised", [False, True])
def test_按实际分笔成交和调整后的委托补差并在第三次后过期(profile, revised):
    code = profile + "-R1"
    state = dict(initial(500000), balance=500000, auction_version="DDR-R1")

    def close(day, due, orders):
        a = dict(
            frame(day),
            version="DDR-R1",
            overlay_profile=profile,
            overlay_pool=[],
            previous_day=state["days"][-1]["day"] if state["days"] else None,
            dividends={},
            targets={},
            gate=True,
            order=[S],
        )
        ddr_original.plan(
            state, code, a, due, dict(trades_by_day={day: orders}), len(state["days"])
        )

    close("2026-12-09", "2026-12-10", [])
    prior = state["days"][-1]
    assert prior["signals"][0]["qty"] >= 500
    if revised:
        # 已重算的旧版记录同时带有当时委托，不能把旧数量和趋势归属带入下一天。
        obsolete = dict(prior["signals"][0], qty=900, leg="趋势")
        prior.update(issued=[obsolete], execution=[obsolete], recalculated=True)
        prior["signals"] = [dict(prior["signals"][0], qty=500)]
    else:
        prior["execution"] = [dict(prior["signals"][0], qty=500)]
    fills = [dict(symbol=S, side="买入", qty=100.0, price=price, fee=5.0) for price in (9.8, 10.0)]
    state.update(
        cash=498010,
        balance=498010,
        positions=[dict(symbol=S, cost=9.95, bought="2026-12-10", qty=200, available=0, age=1)],
    )
    close("2026-12-10", "2026-12-11", fills)
    item = state["days"][-1]["ddr"]["meta"][S]
    assert item["leg"] == "反弹"
    assert item["pending"] == 300 and item["original"] == pytest.approx(9.9)
    ticket = next(o for o in state["signals"] if o["symbol"] == S)
    assert ticket["qty"] == 300 and ticket["reason"] == "反弹补差"
    assert ticket["limit"] == (10.30 if profile.endswith("-B") else 10.19)
    for i, (day, due) in enumerate([("11", "14"), ("14", "15"), ("15", "16")], 2):
        state["positions"] = [dict(state["positions"][0], age=i)]
        close("2026-12-" + day, "2026-12-" + due, [])
        assert any(o["symbol"] == S for o in state["signals"]) == (i <= 3)


def test_撤单不补且联合风控仅按有效未完成卖出触发():
    profile = "DDR-VXR-HT-J"
    day = "2026-12-10"
    order = dict(symbol=S, side="卖出", qty=300, leg="趋势", due=day)
    prior = dict(signals=[order], execution=[], ddr=dict(peak=100, underwater=119))
    before = deepcopy(prior)
    assert not ddr_recovery.reconcile(profile, prior, {}, {}, {}, day, 99)["tight"]
    assert prior == before
    prior["execution"] = [order]
    actual = dict(trades_by_day={day: [dict(symbol=S, side="卖出", qty=100)]})
    result = ddr_recovery.reconcile(profile, prior, {}, {}, actual, day, 99)
    assert result["tight"] and result["bound"] == 0.20


@pytest.mark.parametrize(
    "change",
    [dict(qty=0), dict(qty=0.5), dict(available=101), dict(age=0), dict(bought="2026-12-11")],
)
def test_异常库存不得出单(change):
    from app.domain import ddr_auction

    day = "2026-12-10"
    state = dict(
        initial(500000),
        balance=500000,
        positions=[dict(dict(symbol=S, qty=100, available=0, age=1, bought=day), **change)],
    )
    with pytest.raises(ValueError, match="持仓日期"):
        ddr_auction.plan(
            state, "DDR-F-A1", dict(frame(day), version="DDR-A1", targets={}), "2026-12-11", {}, 0
        )


@pytest.mark.parametrize("profile", ddr_recovery.RECOVERY)
def test_跨日迟报仅在原成交日重放并连续撤单(profile):
    day = "2026-12-10"
    order = dict(symbol=S, side="买入", qty=500, leg="反弹", due=day)
    prior = dict(signals=[order])
    actual = dict(trades_by_day={day: [dict(symbol=S, side="买入", qty=200, price=10)]})
    held = {S: dict(bought=day, qty=200, age=1, close=10)}
    meta = {S: dict(qty=200)}
    ddr_recovery.reconcile(profile, prior, held, meta, actual, "2026-12-11", 500000)
    assert "pending" not in meta[S]
    ddr_recovery.reconcile(profile, prior, held, meta, actual, day, 500000)
    assert meta[S]["pending"] == 300
    for age, dt in enumerate(["2026-12-11", "2026-12-14", "2026-12-15"], 2):
        prior = dict(
            signals=[dict(order, due=dt, qty=300)], execution=[], ddr=dict(meta=deepcopy(meta))
        )
        held[S]["age"] = age
        ddr_recovery.reconcile(profile, prior, held, meta, actual, dt, 500000)
        assert meta[S]["pending"] == (300 if age <= 3 else 0)


@pytest.mark.parametrize(
    "bad", [dict(price=float("nan")), dict(price=0), dict(side="未知"), dict(qty=True)]
)
def test_错误回报阻断补差(bad):
    trade = dict(dict(symbol=S, side="买入", qty=100, price=10), **bad)
    with pytest.raises(ValueError, match="成交"):
        ddr_recovery.reconcile(
            "DDR-VXR-HT-J", {}, {}, {}, {"trades_by_day": {"D": [trade]}}, "D", 500000
        )


@pytest.mark.parametrize("profile", ["DDR-VXR-HT-U", "DDR-QB25-X-U"])
def test_统一版连续受阻进入防御且恢复计数可以中断(profile):
    import json

    prev = {}
    for day, fail, expected in [
        ("01", True, False),
        ("02", True, True),
        ("03", False, True),
        ("04", True, True),
        ("05", False, True),
        ("06", False, True),
        ("07", False, True),
        ("08", False, True),
        ("09", False, False),
    ]:
        order = dict(symbol=S, side="卖出", qty=200, leg="趋势", due=day)
        prior = dict(signals=[order], ddr=json.loads(json.dumps(prev)))
        actual = dict(trades_by_day={day: [dict(symbol=S, side="卖出", qty=100 if fail else 200)]})
        prev = ddr_recovery.reconcile(profile, prior, {}, {}, actual, day, 100)
        assert prev["joint"] == prev["guarded"] == expected
        assert prev["tight"] == (expected and fail)


@pytest.mark.parametrize("profile", ddr_recovery.RECOVERY)
def test_出入金不触发回撤或掩盖亏损(profile):
    previous = dict(equity=100000, basis=dict(net_flow=0), ddr=dict(peak=100000))
    for nav, flow, value in [
        (20000, -80000, 100000),
        (18000, -80000, 90000),
        (118000, 20000, 90000),
        (0, -98000, 90000),
        (30000, -68000, 90000),
    ]:
        actual = dict(net_flow=flow)
        result = ddr_recovery.reconcile(profile, previous, {}, {}, actual, "2026-12-10", nav)
        assert result["risk_value"] == pytest.approx(value)
        assert result["peak"] == 100000
        previous = dict(equity=nav, basis=actual, ddr=result)
