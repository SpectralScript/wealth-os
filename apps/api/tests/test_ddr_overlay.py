"""合并名单、成交现金、跨版本和时点边界。"""

from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest

from app.domain.strategy_kernel import FeedError, ddr_dynamic, ddr_overlay, ddr_recovery, initial
from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.ddr import sector44 as ddr44
from tests.test_ddr_auction import S, frame


@pytest.mark.parametrize("profile", ddr_overlay.PROFILES)
def test_行业递补与现金预占(profile):
    code = profile + "-R1"
    a = dict(frame("2026-12-11"), version="DDR-R1", overlay_profile=profile)
    names = [f"60000{i}.SH" for i in range(1, 6)]
    for s, sec in zip(names, "甲甲乙丙丁", strict=True):
        a["bars"][s] = dict(a["bars"][S], sector=sec)
    a["overlay_pool"] = [S, *names]
    state = dict(initial(500000), balance=500000, auction_version="DDR-R1")
    ddr_original.plan(state, code, a, "2026-12-14", {}, 0)
    meta = state["days"][-1]["ddr"]
    assert meta["overlay_picks"] == [names[i] for i in (0, 2, 3)]
    assert meta["engine_version"] == (
        "DDR-83.1"
        if profile in ddr_dynamic.UNLIMITED
        else "DDR-59.1"
        if profile in ddr_recovery.RECOVERY
        else "DDR-50.1"
        if profile in {"DDR-QB25", "DDR-VXR"}
        else "DDR-44.1"
    )
    assert sum(o.get("reserved", 0) for o in state["signals"]) <= 500000
    with pytest.raises(FeedError, match="账户策略"):
        ddr_original.plan(state, "DDR-CL-R1", a, "2026-12-15", {}, 1)
    for pool in [None, [S, S], ["不存在"]]:
        with pytest.raises(FeedError, match="合并名单"):
            ddr_original.plan(state, code, dict(a, overlay_pool=pool), "2026-12-15", {}, 1)


def test_拒绝未授权和错误版本(monkeypatch):
    monkeypatch.setattr(ddr23_history.ddr_history, "enabled_tushare_source", lambda: None)
    with pytest.raises(FeedError, match="未授权"):
        ddr23_history.replay("DDR-Q20", 500000, 0, None, None, 0, None)
    with pytest.raises(FeedError, match="校验失败"):
        ddr44.decode(b"invalid")
    with pytest.raises(FeedError, match="来源"):
        ddr44.online(
            SimpleNamespace(source=SimpleNamespace(key="错误")), date(2026, 12, 11), "DDR-V16"
        )


def test_同日披露及未来截面均不可见():
    with pytest.raises(ValueError, match="披露"):
        ddr_overlay.features(
            np.ones((121, 1)),
            np.ones(1),
            np.ones(1, bool),
            np.zeros(1),
            [S],
            [dict(symbol=S, published="2026-12-11", growth=1)],
            "2026-12-11",
        )
    z = ddr44.bundle()
    d = dict(overlay_dates=z["updates"], overlay_version=ddr44.VERSION)
    i = z["updates"][-1]
    for p in ddr_overlay.PROFILES:
        assert ddr44.as_of(d, p, i - 1) == ddr44.as_of(d, p, z["updates"][-2])
        assert ddr44.as_of(d, p, i - 1) != ddr44.as_of(d, p, i)


def test_跨榜去重和不完整行业输入():
    from app.infrastructure.wealth_quant.series.ddr.r1_replay import R1Replay

    assert ddr_overlay.cross([1, 2, 3, 4], [1, 5, 6]) == [1, 2, 3, 5, 4, 6]
    assert ddr_overlay.cross([1, 2, 3], [4, 5]) == [1, 2, 4, 3, 5]
    with pytest.raises(ValueError, match="行业截面"):
        R1Replay({}, "DDR-VXR-R1", 500000)


@pytest.mark.parametrize("profile", ["DDR-VXR", "DDR-QB25"])
def test_同业目标已满时的增强名额(profile):
    a = dict(frame("2026-12-11"), version="DDR-R1", overlay_profile=profile)
    names = [f"60000{i}.SH" for i in range(1, 6)]
    for s, sec in zip(names, ["行业", "行业", "乙", "丙", "丁"], strict=True):
        a["bars"][s] = dict(a["bars"][S], sector=sec)
    a["targets"] = {S: 0.5, names[0]: 0.5}
    a["overlay_pool"] = names[1:]
    state = dict(initial(500000), balance=500000, auction_version="DDR-R1")
    ddr_original.plan(state, profile + "-R1", a, "2026-12-14", {}, 0)
    assert state["days"][-1]["ddr"]["overlay_picks"] == (
        names[2:] if profile == "DDR-VXR" else names[1:4]
    )
    assert (
        sum(o.get("reserved", 0) for o in state["signals"] if o["symbol"] in [S, *names[:2]])
        <= 125000
    )
