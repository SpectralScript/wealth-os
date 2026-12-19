import json

import pytest

from app.infrastructure.wealth_quant.series.ddr.five import advance, execute, seed


def frame(day="2014-01-02", due="2014-01-03"):
    return dict(
        day=day,
        next=due,
        price=100,
        breadth=0.5,
        r20=0,
        trend=0.4,
        dip=0,
        bars={"A": [10, 10, 1, 11, 9, True, True, True, False]},
        events=[],
    )


def test_拒绝归档替代及日期越界():
    x = frame()
    for k in ("targets", "held", "sales", "books", "scores", "positions", "pools"):
        with pytest.raises(ValueError, match="禁止"):
            advance({}, dict(x, **{k: {}}))
    with pytest.raises(ValueError, match="越界"):
        advance({}, dict(x, nine=[dict(published=x["day"], month_end=x["day"])]))
    a = advance({}, x)
    with pytest.raises(ValueError, match="连续"):
        advance(a, frame("2014-01-06", "2014-01-07"))
    a["active"]["strength"] = {"2014-01-03": {}}
    with pytest.raises(ValueError, match="未来"):
        advance(a, frame("2014-01-03", "2014-01-06"))


def test_成交送转及卖出失败重启():
    a = advance({}, frame())
    k = "03-H1"
    a["books"][k]["pending"] = [
        dict(symbol="A", budget=100000, signal="2014-01-02", l1="X", l2="Y", kind="次浪")
    ]
    raw = json.dumps(a, sort_keys=True)
    x = frame("2014-01-03", "2014-01-06")
    x["events"] = [
        dict(
            symbol="A",
            ex_date=x["next"],
            cash_per_share=0.1,
            shares_per_share=0.1,
            payment_date=None,
            listing_date=None,
        )
    ]
    b = advance(json.loads(raw), x)
    assert b == advance(a, x) and json.dumps(a, sort_keys=True) == raw
    assert b["targets"] == {"A": 0.4}
    lot = b["books"][k]["lots"]["A"]
    assert lot["qty"] == 9000
    lot["out"] = True
    x = frame("2014-01-06", "2014-01-07")
    x["bars"]["A"][7] = False
    c = advance(b, x)
    assert c["books"][k]["lots"]["A"]["qty"] == 9900
    assert not c["targets"]
    d = advance(json.loads(json.dumps(c)), frame("2014-01-07", "2014-01-08"))
    assert not d["books"][k]["lots"] and d["books"][k]["orders"] == [["A", -1, 9900]]


def test_不能以预计卖款填补开盘预算():
    b = seed()["01-parent"]
    b.update(cash=0, lots={"A": dict(out=True)}, pending=[dict(budget=1)])
    with pytest.raises(ValueError, match="未成交卖款"):
        execute(b, frame())


def test_三路独立竞价及合计限额():
    a = advance({}, frame())
    for k in ("03-H1", "04-L5", "05-CENTRE"):
        b = a["books"][k]
        b["pending"] = [
            dict(symbol="A", budget=b["cash"], signal="2014-01-02", l1="X", l2="Y", kind="次浪")
        ]
    x = frame("2014-01-03", "2014-01-06")
    blocked = frame("2014-01-03", "2014-01-06")
    blocked["bars"]["A"][0] = 11
    assert not advance(a, blocked, online=True)["targets"]
    b = advance(a, x, online=True)
    assert b["targets"] == {"A": 0.5}
    assert b["books"]["05-CENTRE"]["lots"]["A"]["qty"] == 4500
    assert b["books"]["03-H1"]["lots"]["A"]["qty"] == 9000
    with pytest.raises(ValueError, match="缺少持仓"):
        advance(b, dict(frame("2014-01-06", "2014-01-07"), bars={}), online=True)


def test_禁止社区跳周和未来输入():
    import numpy as np

    from app.infrastructure.wealth_quant.series.ddr.network import opening, update

    state = opening()
    for d, n in ((state["day"], state["n"] + 1), ("2026-12-11", state["n"] + 2)):
        with pytest.raises(ValueError, match="日期断开"):
            update(state, d, n, [], np.empty((27, 0)))


def test_退出顺序优先锁盈():
    from app.infrastructure.wealth_quant.series.ddr.five import mark

    lot = dict(
        symbol="A",
        out=False,
        entry=10,
        peak=20,
        monthly=20,
        weak=0,
        tide=0,
        l2="Y",
        kind="次浪",
        bought="2013-11-01",
    )
    x = dict(frame(), rows=[], paths={"A": [20] * 10 + [10]}, industry={}, tide={"Y": [0.6, 0.1]})
    assert mark(lot, 2, x, False, "退潮", {}, [], False, False) == "回吐三成"


def test_在线除权先于当日开盘成交():
    a = advance({}, frame())
    k = "03-H1"
    a["books"][k]["pending"] = [
        dict(symbol="A", budget=100000, signal="2014-01-02", l1="X", l2="Y", kind="次浪")
    ]
    b = advance(a, frame("2014-01-03", "2014-01-06"))
    b["books"][k]["lots"]["A"]["out"] = True
    x = frame("2014-01-06", "2014-01-07")
    x.update(
        record_day="2014-01-03",
        ex_events=[
            dict(
                symbol="A",
                ex_date=x["day"],
                payment_date=None,
                listing_date=None,
                cash_per_share=0.1,
                shares_per_share=0.1,
            )
        ],
    )
    assert advance(b, x, online=True)["books"][k]["orders"] == [["A", -1, 9900]]
