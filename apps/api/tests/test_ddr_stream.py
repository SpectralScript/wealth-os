from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest

from app.domain.strategy_kernel import FeedError, ddr_observers, ddr_stream
from app.infrastructure.wealth_quant.series.ddr import flows as ddr_flows
from app.infrastructure.wealth_quant.series.ddr import rebound as rb


def test_cursor():
    symbols = [str(i) for i in range(97)]
    first, used = ddr_stream.rank(symbols, 0)
    second, end = ddr_stream.rank(symbols, used)
    rng = np.random.default_rng(80)
    for got in (first, second):
        assert got == [sorted(symbols)[i] for i in rng.random(97).argsort()[:60]]
    assert end == 194
    with pytest.raises(ValueError):
        ddr_stream.rank(["A", "A"], 0)
    with pytest.raises(ValueError):
        ddr_stream.screen(np.zeros((1, 999)), np.zeros((1, 100)), np.ones(1, bool))


def test_watch():
    raw = [dict(l2="X", symbol="A")]
    peers = raw + [dict(l2="X", symbol="B"), dict(l2="Y", symbol="C")]
    _, watch = ddr_observers.select_week(1, [], raw, peers, False, lambda k, x: x)
    for week, off, expected in [(6, False, peers[1:2]), (6, True, []), (7, False, [])]:
        result, _ = ddr_observers.select_week(week, watch, [], peers, off, lambda k, x: x)
        assert result == {"原": [], "龙头": expected, "中军替代": expected}
    with pytest.raises(ValueError):
        ddr_observers.select_week(1, watch, [], [], False, lambda k, x: x)


def test_position():
    d = "2024-01-05"
    p = dict(symbol="A", month_end="2023-12-31", published="2024-01-04")
    with pytest.raises(ValueError):
        ddr_observers.advance_leg(d, {}, dict(p, published=d), None)
    start = ddr_observers.advance_leg(d, {}, p, None)
    nxt = "2024-01-08"
    hold = ddr_observers.advance_leg(nxt, start, None, ("A", False, d))
    exit_leg = ddr_observers.advance_leg(nxt, start, None, ("A", True, d))
    assert ddr_observers.allocation(nxt, dict(H1=hold, L5=hold, CENTRE=exit_leg)) == {"A": 0.5}
    with pytest.raises(ValueError):
        ddr_observers.advance_leg(nxt, {}, None, ("A", False, d))
    with pytest.raises(ValueError):
        ddr_observers.allocation(nxt, dict(H1=hold))


def test_catch_up(monkeypatch):
    days = [date(2026, 9, i) for i in (4, 7, 8)]
    feed = SimpleNamespace(days=days, source=SimpleNamespace(key="x"))
    monkeypatch.setattr(rb, "ANCHOR", days[0])
    monkeypatch.setattr(rb.history, "certificate", lambda: dict(days=[str(days[0])]))
    monkeypatch.setattr(rb, "cached_projection", lambda k, v, s, fn, **kw: fn())

    def scan(feed, d):
        return dict(day=str(d), gate=True, source="x", proof="p", base=5, shape=2, picks=["A", "B"])

    monkeypatch.setattr(rb, "scan", scan)
    assert rb.advance(feed, days[-1])["consumed"] == rb.DRAWS + 6
    monkeypatch.setattr(rb, "scan", lambda feed, d: scan(feed, days[0]))
    with pytest.raises(FeedError):
        rb.advance(feed, days[-1])


def test_flow_cut(monkeypatch):
    from datetime import timedelta

    days = [date(2023, 1, 1) + timedelta(days=i) for i in range(332)]
    monkeypatch.setattr(ddr_flows, "cached_projection", lambda k, v, s, fn, **kw: fn())

    def rows(key, ts_code, start_date, end_date):
        return [
            dict(
                ts_code=ts_code, trade_date=end_date, close=1, amount=1, total_share=1, total_size=1
            )
        ]

    feed = SimpleNamespace(days=days, source=SimpleNamespace(key="x"), rows=rows)
    data = ddr_flows.snapshot(feed, days[-1])
    assert len(data["panels"]) == 147
    assert data["cut"] == rb.stamp(days[-3])
    feed.rows = lambda key, **kw: rows(key, **kw) * 2
    with pytest.raises(FeedError):
        ddr_flows.snapshot(feed, days[-1])


def test_frozen_models():
    from app.infrastructure.wealth_quant.series.ddr import models as ddr_models

    models = ddr_models.registry()
    assert len(models) == 127
    for key, (name, cols, *_) in models.items():
        year = int(name.rsplit("-", 1)[1])
        values = np.full((1, len(cols)), np.nan)
        assert np.isfinite(ddr_models.predict(key, year, cols, values)).all()
        with pytest.raises(ValueError):
            ddr_models.predict(key, year - 1, cols, values)
        with pytest.raises(ValueError):
            ddr_models.predict(key, year, [], values)


def test_original_does_not_infer_empty(monkeypatch):
    from app.infrastructure.wealth_quant.series.ddr import refresh as ddr_refresh

    days = [date(2026, 12, i) for i in (11, 14, 15, 16, 17, 18, 21)]
    feed = SimpleNamespace(days=days, source=SimpleNamespace(key="test"))
    proof = ddr_refresh.continuation.certificate()
    original = dict(proof["week"]["regime"], day=str(days[0]))
    proof["week"].update(regime=original, week=str(days[0]))
    monkeypatch.setattr(ddr_refresh.continuation, "certificate", lambda: proof)
    monkeypatch.setattr(
        ddr_refresh,
        "weekly",
        lambda feed, day: dict(
            source="test",
            regime=original if day == days[0] else dict(day=str(day), off_confirmed=False),
        ),
    )

    def observed(feed, t, due, record, state):
        row = dict(
            day=str(t),
            next=str(due),
            held=[{}, {}],
            sales=[],
            price=100,
            dip=-0.12,
            r20=-0.05,
            breadth=0.1,
            trend=0.1,
        )
        if t > days[0]:
            row.update(dip=0, r20=0.05, breadth=0.8, trend=0.8)
        if record is not None:
            row.update(
                market=[[0.1] * 6] * 2,
                rows=[],
                sectors=[],
                paths={},
                scores={"wave35/p26": {}, "wave35/p52": {}},
                score_day=str(t),
            )
        return row

    monkeypatch.setattr(ddr_refresh, "observation_input", observed)
    assert ddr_refresh.observers(feed, days[3])["targets"] == {}
    with pytest.raises(FeedError, match="主动选股"):
        ddr_refresh.observers(feed, days[5])


def test_premature_or_missing_input():
    from app.infrastructure.wealth_quant.series.ddr import features as ddr_features

    with pytest.raises(ValueError, match="日期不符"):
        ddr_features.infer("2026-12-04", {}, {}, {}, {"day": "2026-12-04"}, ddr_features.history())
    with pytest.raises(ValueError, match="日期不符"):
        ddr_features.infer("2026-12-04", {}, {}, {}, {"day": "2026-12-11"}, ddr_features.history())


def test_name_amendment():
    rows = [
        dict(start_date="20260101", ann_date="20251231", end_date=None, name="甲"),
        dict(start_date="20260601", ann_date="20260601", end_date=None, name="ST甲"),
    ]
    feed = SimpleNamespace(rows=lambda *a, **kw: rows)
    assert rb.eligible_name(feed, "A", date(2026, 6, 1))
    assert not rb.eligible_name(feed, "A", date(2026, 6, 2))


def test_industry_revision(monkeypatch):
    from app.infrastructure.wealth_quant.series.ddr import levels as ddr_levels

    monkeypatch.setattr(ddr_levels, "shenwan_catalog", lambda source: ["一"])
    row = dict(
        ts_code="A", l1_code="一", l2_code="二", l3_code="三", in_date="20250101", out_date=None
    )
    feed = SimpleNamespace(
        source=1, rows=lambda key, **kwargs: [row] if kwargs["is_new"] == "Y" else []
    )
    assert ddr_levels.levels(feed, date(2026, 1, 1))["l3"] == {"A": "三"}
    row.update(l1_code="错误")
    with pytest.raises(FeedError):
        ddr_levels.levels(feed, date(2026, 1, 1))


def test_推断前核对周线及未入选股票():
    import json
    from hashlib import sha256

    from app.infrastructure.wealth_quant.series.ddr.refresh import validate_week_inputs

    panels = {
        f"index_daily/{s}": {t: [10] for t in ("20261209", "20261210", "20261211")}
        for s in ddr_flows.INDEX
    }
    for key in ("etf_share_size", "fund_daily"):
        for symbol in ddr_flows.ETF:
            panels[f"{key}/{symbol}"] = {"20261209": [1, 1]}
    flows = dict(
        panels=panels,
        cut="20261209",
        digest=sha256(json.dumps(panels, sort_keys=True).encode()).hexdigest(),
    )
    prior = {k: {"2026-12-04": {}} for k in ("l2", "wave48", "links")}
    info = dict(
        available="2026-12-10", month_end="2026-11-30", growth=0.1, facts=[1, 2, 3, 4, "2026-09-30"]
    )
    row = dict(stocks={"A": info}, financial_cut="2026-12-10")

    def check():
        validate_week_inputs(date(2026, 12, 11), row, flows, prior, {"day": "2026-12-04"})

    check()
    row["stocks"]["B"] = dict(info, available="2026-12-11")
    with pytest.raises(FeedError, match="财务可用日"):
        check()
    del row["stocks"]["B"]
    prior["l2"]["2026-12-11"] = {}
    with pytest.raises(FeedError, match="网络状态"):
        check()
    del prior["l2"]["2026-12-11"]
    panels["fund_daily/510300.SH"]["20261210"] = [1, 1]
    with pytest.raises(FeedError, match="基金序列"):
        check()


def test_模型生效前拒绝外部替代():
    from app.infrastructure.wealth_quant.series.ddr import models as ddr_models

    with pytest.raises(ValueError, match="年份"):
        ddr_models.activate_vintage(2015, b"{}")


def test_逐日计划拒绝重复候选和缺失目标():
    from app.domain.strategy_kernel import ddr
    from app.infrastructure.wealth_quant.series.ddr.original import decision_frame

    bars = {s: {} for s in [*ddr.FUNDS, "A"]}
    for targets, order in (({"B": 0.4}, []), ({}, ["A", "A"])):
        with pytest.raises(FeedError, match="缺失或重复"):
            decision_frame("2026-12-11", bars, targets, order, True, "test")
