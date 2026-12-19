"""盘后回放发布及空仓重算的边界。"""

from datetime import date
from hashlib import sha256
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session

from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_kernel import FeedError, ddr_dynamic
from app.infrastructure.wealth_quant.series import close as replay_close
from app.infrastructure.wealth_quant.series.ddr import daily as ddr_daily
from app.infrastructure.wealth_quant.series.ddr import history as ddr_history
from app.infrastructure.wealth_quant.series.ddr import history23 as ddr23_history
from app.infrastructure.wealth_quant.series.ddr import history86 as ddr86_history
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.dividend import historical
from app.infrastructure.wealth_quant.series.dividend import manual as dividend_manual
from app.models.resonance import ResonanceReplayDay
from app.services.strategy_runtime import daily as daily

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def feed(monkeypatch):
    source = SimpleNamespace(key=ddr23_history.decode(ddr23_history.FILE.read_bytes())["source"])
    calendar = SimpleNamespace(
        source=source, days=[date(2026, 12, d) for d in (16, 17, 18, 21, 22)], proof=sha256()
    )
    for mod in (daily, ddr_history, dividend_manual, historical):
        monkeypatch.setattr(mod, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(daily, "CloseFeed", lambda *_: calendar)
    monkeypatch.setattr(daily, "market_data_cutoff", lambda: date(2026, 12, 18))
    return calendar


def test_分日补齐与独立重试(database, feed, monkeypatch):
    def build(feed, day):
        if day.day == 18:
            raise FeedError("尚未就绪")
        return dict(depth={})

    monkeypatch.setattr(replay_close, "auction_day", build)
    with Session(database) as db:
        with pytest.raises(FeedError, match="尚未就绪"):
            daily.publish(db, "auction")
        source = feed.source.key
        assert [r["day"] for r in daily.frames(db, "auction", source)] == ["2026-12-17"]
        assert not daily.frames(db, "ddr", source)
        assert not daily.frames(db, "auction", "已变更")
        monkeypatch.setattr(replay_close, "auction_day", lambda *_: dict(depth={}))
        assert daily.publish(db, "auction") == 1
        assert daily.publish(db, "auction") == 0
        item = db.get(ResonanceReplayDay, (daily.identity("auction", source), feed.days[1]))
        item.payload = b"x"
        db.commit()
        with pytest.raises(FeedError, match="指纹"):
            daily.frames(db, "auction", source)


def test_深跌反弹跟随收盘并受竞价覆盖约束(database, feed, monkeypatch):
    source = feed.source.key
    base = ddr_daily.anchor(source)
    data = ddr23_history.decode(ddr23_history.FILE.read_bytes())
    h = dict(
        bars=dict(zip(data["names"], base["bars"].tolist(), strict=True)),
        sector=dict(zip(data["names"], base["sector"].tolist(), strict=True)),
        pools={"DDR-V16": [], "DDR-Q20": []},
        targets={},
        gate=False,
        order=[],
        funds=base["funds"].tolist(),
    )
    monkeypatch.setattr(replay_close, "ddr_day", lambda *_: h)
    monkeypatch.setattr(replay_close, "auction_day", lambda *_: dict(depth={}))
    with Session(database) as db:
        assert daily.publish(db, "ddr") == 1
        for code in ddr_original.ORIGINAL:
            run = ddr23_history.replay(code, 500000, 0, "2026-12-15", None, 0, None, db)
            assert run["daily"][-1]["day"] == "2026-12-18"
        code = sorted(ddr_dynamic.UNLIMITED)[0]

        def end():
            return ddr86_history.replay(code, 500000, 0, "2026-12-15", None, 0, None, "E1", db)[
                "coverage"
            ]["end"]

        assert end() == "2026-12-16"
        assert daily.publish(db, "auction") == 2
        assert end() == "2026-12-18"
        assert data["dates"][-1] == "2026-12-16"


def test_红利跨周复用已核验目标且不污染冻结版本(database, feed, monkeypatch):
    g = historical.g4_inputs(historical.FILE.with_name("dividend_g4_replay.json.gz").read_bytes())
    old = historical.replay_inputs(
        historical.FILE.with_name("dividend_replay.json.gz").read_bytes()
    )
    prior = g["rows"][-1]
    week = max(old["weekly"])
    day = "2026-12-18"
    h = dict(
        quotes=prior[4],
        fund=prior[1:4],
        events=[],
        bond=None,
        weekly=dict(
            equities=old["weekly"][week][0],
            sectors=old["weekly"][week][1],
            targets={k: v[max(v)] for k, v in old["targets"].items()},
            g4=[dict(v[max(v)], day=day) for v in g["frames"].values()],
        ),
    )
    monkeypatch.setattr(daily, "market_data_cutoff", lambda: date(2026, 12, 21))
    with Session(database) as db:
        monkeypatch.setattr(
            replay_close,
            "dividend_day",
            lambda db, f, d, rows: h if not rows else dict(h, weekly=None),
        )
        assert daily.publish(db, "dividend") == 2
        for code in dividend_rules.PRIMARY:
            result = historical.recalculate(code, 1, 200000, date(2026, 12, 17), None, db=db)
            assert result["daily"][-1][0] == "2026-12-21"
            fixed = historical.recalculate(
                code, 1, 200000, date(2026, 12, 17), date(2026, 12, 17), db=db
            )
            assert len(fixed["daily"]) == 1
    assert all(x["rows"][-1][0] == "2026-12-17" and day not in x["weekly"] for x in (g, old))


def test_共振固定五日量比并复用市场成交额(monkeypatch):
    from datetime import timedelta

    from app.infrastructure.wealth_quant.series import market as market

    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(125)]
    source = SimpleNamespace(key="test", provider=lambda: None)
    monkeypatch.setattr(market, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market, "read_market_calendar", lambda *_: days)
    feed = market.CloseFeed(days[0], days[-2])
    symbols = {f"60{i:04}.SH": str(i) for i in range(60)}
    sectors = [SimpleNamespace(code=k, name="行业" + k) for k in symbols.values()]
    members = [
        SimpleNamespace(symbol=s, level_two=k, effective_from=days[0], effective_to=None)
        for s, k in symbols.items()
    ]
    monkeypatch.setattr(market, "read_shenwan_level_two", lambda _: sectors)
    monkeypatch.setattr(market, "shenwan_catalog", lambda _: ["测试"])
    monkeypatch.setattr(market, "read_shenwan_memberships", lambda *_: members)
    calls = []

    def panel(d):
        calls.append(d)
        return {s: dict(amount=1 if d >= days[-20] else 2, vol=100) for s in symbols}

    monkeypatch.setattr(feed, "panel", panel)
    for code in ("N4", "F攻"):
        assert feed.select(code, days[-1]) == ([], "行业0量比 1.00，未超过 1.20")
    assert calls.count(days[0]) == 1
