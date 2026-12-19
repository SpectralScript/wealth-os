import json
from datetime import date, timedelta

import pytest

from app.infrastructure.wealth_quant.series.ddr import active as active
from app.infrastructure.wealth_quant.series.ddr.refresh import warm_observers


def test_risk_survives_short_recovery():
    opening = warm_observers()
    assert opening["next"] == "2026-12-11" and opening["risk"]["off"]
    state = {}
    for n in range(15):
        d = date(2020, 1, 1) + timedelta(days=n)
        row = dict(day=str(d), dip=-0.11, breadth=0.25, r20=-0.03, trend=0.1)
        if n >= 10:
            row.update(dip=0, r20=0.03, breadth=0.52, trend=0.6)
        state = active.regime(state, row)
        assert state["off"] == (n >= 9)
    row.update(day="2020-01-16", breadth=0.53)
    state = active.regime(state, row)
    assert state["released"] and not state["off"]
    with pytest.raises(ValueError, match="未前进"):
        active.regime(state, row)


def test_account_intents_after_release():
    d = "2020-05-08"
    state = dict(
        week_end=d,
        prices=[100] * 140,
        risk=dict(day=d),
        pools={"原": ["A", "B"], "龙头": ["B"], "中军替代": ["C"]},
    )
    accounts = {k: dict(held=None, cool={}) for k in ("H1", "L5", "CENTRE")}
    accounts["H1"]["cool"]["A"] = 7
    assert active.intents(state, d, accounts, 6) == {"B": 0.5, "C": 0.1}
    accounts["CENTRE"]["held"] = ["D", True, "2020-04-30"]
    accounts["L5"]["held"] = ["D", False, "2020-04-30"]
    assert active.intents(state, d, accounts, 7) == {"A": 0.4, "D": 0.4}
    state["prices"] = [50] * 80 + [100] * 59 + [90]
    assert active.intents(state, d, accounts, 7) == {"D": 0.4}
    accounts["L5"]["held"][2] = d
    with pytest.raises(ValueError, match="持仓"):
        active.intents(state, d, accounts, 7)


def test_no_future_or_skipped_date():
    prev = warm_observers()
    original = json.dumps(prev)
    row = dict(
        day=prev["next"],
        price=1,
        next="2026-12-14",
        dip=0,
        r20=0,
        trend=0.1,
        breadth=0.2,
        sales=[],
        rows=[],
    )
    with pytest.raises(ValueError, match="日期中断"):
        active.step(prev, dict(row, day="2026-12-12"))
    with pytest.raises(ValueError, match="未披露"):
        active.step(prev, dict(row, rows=[dict(symbol="A", published=row["day"])]))
    with pytest.raises(ValueError, match="模型截面"):
        active.step(prev, dict(row, scores={}, score_day=row["next"]))
    assert json.dumps(prev) == original
