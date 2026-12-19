"""验证 R1 回放只向实盘计划入口提供当日信息。"""

from copy import deepcopy

import numpy as np
import pytest

from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44
from app.infrastructure.wealth_quant.series.ddr.r1_replay import R1Replay


def market():
    dates = ["2025-01-06", "2025-01-07", "2025-01-08", "2025-01-09"]
    bars = np.zeros((4, 12))
    bars[:, :6] = [10.0, 10.0, 1, 1, 1, 100000000]
    funds = np.zeros((3, 4, 7))
    funds[:, :, :3] = [100.0, 100.0, 5000000.0]
    return dict(
        overlay_offset=np.zeros(5, int),
        overlay_dates=[],
        sector_version=ddr44.SECTOR_VERSION,
        overlay_version=ddr44.VERSION,
        dates=dates,
        names=["600001.SH"],
        bars=bars,
        sector=[1] * 4,
        funds=funds,
        signal=[False] * 4,
        order=[[] for _ in dates],
        goal=[[(0, 0.4)] for _ in dates],
        offset=np.arange(5),
        symbols=np.zeros(4, int),
        version="测试",
        source="测试",
    )


@pytest.mark.parametrize("code", ddr_original.ORIGINAL)
def test_计划与未来报价隔离且仅回填真实成交(monkeypatch, code):
    snapshots = []
    original = ddr_original.plan

    def capture(state, strategy, frame, due, actual, since):
        assert frame["day"] < due
        assert set(actual["trades_by_day"]) == {frame["day"]}
        original(state, strategy, frame, due, actual, since)
        assert sum(o.get("reserved", 0) for o in state["signals"]) <= state["cash"]
        snapshots.append(deepcopy((frame, state["signals"])))

    monkeypatch.setattr(ddr_original, "plan", capture)

    def run(d, missed=None):
        replay = R1Replay(d, code, 500000)
        result = replay.run(d["dates"][0], d["dates"][-1], 0, missed)
        assert result["code"] == code and result["limit"] == 0
        return result

    data = market()
    base = run(data)
    assert base["daily"][1]["stocks"] > 0
    assert len(snapshots) == 3
    changed = market()
    changed["bars"][2:, :2] = 80
    changed["goal"][2] = []
    run(changed)
    assert snapshots[:2] == snapshots[3:5]
    skipped = run(data, data["dates"][1])
    assert skipped["daily"][1]["cash"] == 500000
    assert skipped["daily"][1]["stocks"] == 0
    assert skipped["daily"][2]["stocks"] > 0


def test_竞价重选不得冒用原版():
    with pytest.raises(ValueError, match="R1"):
        R1Replay(market(), "DDR-M-A1", 500000)


def test_送股不得扩大已提交卖量且剩余股次日退出():
    from app.domain.strategy_kernel import ddr

    data = market()
    data["bars"][1, 7] = 0.5
    a = ddr.Account(data, "DDR-F", 10000, 0)
    a.stock[0] = ddr.Position(0, qty=400, entry=10, last=10, due=1, normal=40)
    a.pending = [ddr.Order(0, 0, -400)]
    a.indices = a.market_indices(1)
    a.execute(1)
    assert a.orders[-1]["quantity"] == -400
    assert a.stock[0].qty == 200
    assert a.plan(1, 1)[0].qty == -200


def test_漏单后浮盈回落仍然整仓退出():
    data = market()
    data["signal"][0] = True
    data["order"][0] = [0]
    data["goal"] = [[] for _ in range(4)]
    data["bars"][1, 1] = 12.5
    data["bars"][2, 1] = 11.5
    a = R1Replay(data, "DDR-CL-R1", 500000)
    a.run(data["dates"][0], data["dates"][-1], 0, data["dates"][2])
    buy, skip, retry = [x for x in a.orders if x["symbol"] == data["names"][0]]
    assert skip["quantity"] == 0
    assert retry["quantity"] == skip["planned"] == -buy["quantity"]
    assert not a.stock
