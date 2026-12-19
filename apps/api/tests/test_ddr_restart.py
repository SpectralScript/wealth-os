from datetime import date
from types import SimpleNamespace

import pytest

from app.domain.strategy_kernel import FeedError, ddr, ddr_parent
from app.infrastructure.wealth_quant.series.ddr import checkpoint as cp
from app.infrastructure.wealth_quant.series.ddr import refresh as refresh

DAY = date(2026, 12, 10)
NEXT = date(2026, 12, 11)


def test_parent_identity_and_events():
    lot = SimpleNamespace(order={"symbol": "A"}, trigger=True, wave_peak=90.5)
    state = (
        10.0,
        {NEXT: [(lot, {}, 100)]},
        {NEXT: 2.0},
        {NEXT: [(lot, 20)]},
        {"A": lot},
        {NEXT: [{"symbol": "B"}]},
        1,
        120.0,
    )
    raw = ddr_parent.snapshot("test", DAY, NEXT, state, {"A": 40}, {"B": {"date": DAY}})
    new, cool, sales = ddr_parent.resume(raw, "test", DAY, NEXT, SimpleNamespace)
    assert new[1][NEXT][0][0] is new[3][NEXT][0][0] is new[4]["A"]
    assert new[4]["A"] is not lot and new[4]["A"].wave_peak == 90.5
    assert new[2][NEXT] == 2 and new[5][NEXT] == [{"symbol": "B"}]
    assert cool == {"A": 40} and sales["B"]["date"] == DAY
    for payload, key, day in ((raw + b" ", "test", DAY), (raw, "other", DAY), (raw, "test", NEXT)):
        with pytest.raises(ValueError):
            ddr_parent.resume(payload, key, day, NEXT, SimpleNamespace)
    with pytest.raises(ValueError):
        ddr_parent.snapshot("test", DAY, NEXT, (*state[:5], {DAY: []}, 1, 120.0), None, {})


def test_opening_validates_all_five():
    proof = refresh.continuation.certificate()
    assert len(refresh.opening_books(NEXT, proof["accounts"])["balances"]) == 5
    with pytest.raises(FeedError):
        refresh.opening_books(DAY, proof["accounts"])
    with pytest.raises(FeedError):
        refresh.opening_books(NEXT, dict(proof["accounts"], L5={}))
    with pytest.raises(ValueError):
        ddr_parent.advance_books(DAY, NEXT, {}, {})


def test_r1_resume_binds_instruments():
    data = dict(names=["A", "B"], dates=[str(DAY), str(NEXT)], version="fixed")
    code = "DDR-M-R1"
    a = cp.R1Replay(data, code, 500000)
    a.state["days"] = [dict(day=str(DAY))]
    a.stock = {1: ddr.Position(0, 200)}
    a.pending = [ddr.Order(2, 1, 100)]
    raw = cp.freeze(a, 0)
    b = cp.restore(data, code, 1, raw)
    assert b.pending == a.pending and b.stock == a.stock
    for d, k, p in (
        (dict(data, names=["B", "A"]), code, raw),
        (data, "DDR-F-R1", raw),
        (data, code, raw + b" "),
        (dict(data, version="other"), code, raw),
    ):
        with pytest.raises(ValueError):
            cp.restore(d, k, 1, p)


def test_peer_window_and_rank():
    from app.domain.strategy_kernel import ddr_observers

    rows = [
        dict(symbol=s, l2="I", width36=0.5, flow36=1, score36=0.7, liq36=0.9, share36=0.1)
        for s in ("B", "A")
    ]
    prices = {s: list(range(100, 114)) for s in ("A", "B")}
    for role in ("先行", "中军"):
        picks = ddr_observers.select_peers(role, rows, prices, {"I": "主升"})
        assert [r["symbol"] for r in picks] == ["A", "B"]
        assert not ddr_observers.select_peers(role, rows, prices, {"I": "退潮"})
        assert not ddr_observers.select_peers(
            role, rows, {s: [*v, 120] for s, v in prices.items()}, {"I": "主升"}
        )


def test_observation_clock_stops_future(monkeypatch):
    from pathlib import Path

    import numpy as np

    monkeypatch.syspath_prepend(
        str(
            Path(__file__).resolve().parents[4]
            / "wealth-quant/var/archive/strategy-series/wealth-os-20261219/scripts"
        )
    )
    from ddr23_clock import restrict

    clock = SimpleNamespace(week={DAY: 0, NEXT: 1}, week_values=np.array([[1.0], [2.0]]), sector={})
    source = SimpleNamespace(clock=clock, plans={DAY: [], NEXT: []})

    def probe(name, signals, days, quotes, dividends, exits):
        for _d in days:
            assert clock.week_values[0, 0] == 1
            for action in (
                lambda: clock.week_values[1, 0],
                lambda: clock.week_values[-1, 0],
                lambda: clock.week_values[:2, 0],
                lambda: source.plans[NEXT],
                lambda: clock.sector.get(("l2", NEXT, "I")),
                lambda: quotes.get(NEXT),
                lambda: dividends.get(NEXT),
            ):
                with pytest.raises(ValueError):
                    action()
            assert exits.get("A") is None
            break

    restrict(probe)("test", source, [DAY, NEXT], {}, {}, {"A": dict(trade_date=NEXT)})
    assert clock.week_values[1, 0] == 2


def test_path_disclosure_and_priority():
    from app.domain.strategy_kernel import ddr_candidates

    def candidate(symbol):
        return dict.fromkeys("growth l1 l2 l3 industry cid phase hot8 breakout".split()) | dict(
            date=NEXT,
            symbol=symbol,
            month_end=DAY,
            published=DAY,
            ratio=0.5,
            month=True,
            slope=True,
            near=0.9,
            distance=0.1,
            width=0.3,
            q=0.2,
            tail=0.94,
        )

    rows = [candidate(s) for s in "BA"]
    paths = {s: [1.0] * 27 for s in "AB"}
    pool = ddr_candidates.primary(
        NEXT,
        "结构",
        rows,
        paths,
        {},
        [candidate("B"), candidate("C"), dict(candidate("D"), tail=0.93)],
    )
    assert [r["symbol"] for r in pool] == list("ABC")
    for bad in [
        dict(published=NEXT),
        dict(published=None, growth=0.1),
        dict(month_end=date(2026, 12, 12)),
    ]:
        with pytest.raises(ValueError, match="披露"):
            ddr_candidates.primary(NEXT, "结构", [rows[0] | bad], paths, {}, [])


def test_mutual_link_expires_and_rejects_future():
    from app.infrastructure.wealth_quant.series.ddr.links import enrich

    rows = {k: dict(money=100, l1=k, q=0.2, r4=0.1, heat=1) for k in "AB"}
    links = {"A": {"B"}, "B": {"A"}}
    for t, count in [("2026-10-30", 0), ("2026-10-31", 1)]:
        prior = {t: ["A B"]}
        enrich(str(NEXT), rows, links, prior)
        assert rows["A"]["peers35"] == count
        with pytest.raises(ValueError, match="日期"):
            enrich(str(NEXT), rows, links, prior)


def test_frozen_model_role_contracts():
    from app.infrastructure.wealth_quant.series.ddr import models as models

    a, b, c = models.registry(), models.extra_registry(), models.path_registry()
    assert len(a | b | c) == 156
    assert len({m[0] for r in (a, b, c) for m in r.values()}) == 162
    for key in a.keys() & b.keys():
        import numpy as np

        assert a[key][1:3] == b[key][1:3]
        for left, right in zip(a[key][3:], b[key][3:], strict=True):
            np.testing.assert_array_equal(left, right)


def test_projection_rejects_modified_continuation():
    import json
    from hashlib import sha256

    payload = dict(
        day=str(NEXT),
        source="test",
        scores={str(k): {"A": 0.2} for k in range(27)},
        stats=dict(l2={}, wave48={}, links=[]),
    )
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    row = dict(payload, digest=digest, n=27)
    refresh.check_projection(row, NEXT, "test")
    with pytest.raises(FeedError, match="不完整"):
        refresh.check_projection(dict(row, n=28), NEXT, "test")
    row["stats"]["links"].append("A B")
    with pytest.raises(FeedError, match="指纹"):
        refresh.check_projection(row, NEXT, "test")
