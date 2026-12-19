"""验证动态预算只随实际成交和已确认权益变动。"""

import pytest

from app.domain.strategy_kernel import FeedError, ddr_dynamic, initial
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from tests.test_ddr_auction import S, frame


@pytest.mark.parametrize("profile", ddr_dynamic.DYNAMIC)
def test_取消日成交额比例上限但不预支卖款(profile):
    a = dict(frame("2026-12-11"), version="DDR-R1", overlay_profile=profile, overlay_pool=[])
    a["bars"][S]["amount"] = 10000
    state = dict(initial(500000), balance=500000, auction_version="DDR-R1")
    ddr_original.plan(state, profile + "-R1", a, "2026-12-14", {}, 0)
    assert any(o["symbol"] == S and o["qty"] >= 100 for o in state["signals"])
    assert state["days"][-1]["reserved_cash"] <= 500000
    assert state["days"][-1]["ddr"]["dynamic"]["series"] == [0.0]
    with pytest.raises(FeedError, match="中间交易日"):
        ddr_original.plan(state, profile + "-R1", dict(a, day="2026-12-15"), "2026-12-16", {}, 1)


def test_亏损减半并在恢复后复原():
    risk = dict(count=62, series=[0.0] * 62, value=1000.0)
    old = dict(core=True, bought="2025-01-01", leg="趋势", qty=100)
    prev = dict(day="2026-12-10", ddr=dict(meta={S: old}, dynamic=risk))
    a = dict(day="2026-12-11", dividends={S: 0.1})
    actual = dict(
        trades_by_day={a["day"]: [dict(symbol=S, side="卖出", qty=100, price=9.9, fee=5)]}
    )
    loss = ddr_dynamic.advance(prev, {}, {}, a, actual)
    assert loss["pnl"] == -5 and loss["scale"] == 0.5
    new = dict(day=a["day"], ddr=dict(meta={}, dynamic=loss, targets={S: 0.4}))
    day = "2026-12-14"
    gain = ddr_dynamic.advance(
        new,
        {S: dict(qty=100, close=11)},
        {S: dict(leg="趋势", bought=day)},
        dict(day=day, dividends={}),
        dict(trades_by_day={day: [dict(symbol=S, side="买入", qty=100, price=10, fee=5)]}),
    )
    assert gain["pnl"] == 95 and gain["scale"] == 1 and len(gain["series"]) == 63
