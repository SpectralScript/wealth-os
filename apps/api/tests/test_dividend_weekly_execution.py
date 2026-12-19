"""隔离的周包和行情，核对六基准跨周首批委托，不写实盘账户。"""

from datetime import date, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_kernel import FeedError, initial
from app.infrastructure.wealth_quant.series import close as replay_close
from app.infrastructure.wealth_quant.series.dividend import historical
from app.infrastructure.wealth_quant.series.dividend import manual as manual
from app.infrastructure.wealth_quant.series.dividend import roll as roll
from app.services.strategy_runtime import daily as replay_daily
from app.services.strategy_runtime import tracking as resonance
from app.services.strategy_runtime.dividend import publication as publication

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def weekly(monkeypatch):
    source = SimpleNamespace(key="隔离红利周包")
    monkeypatch.setattr(manual, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(historical, "enabled_tushare_source", lambda: source)
    day = "2026-12-18"
    targets = {}
    for k in dividend_rules.NAMES:
        for n in (1, 2, 3):
            row = manual.weekly_target(k, n)
            row.update(day=day)
            if n == 3:
                row.update(rebalance=day)
            targets[f"{k}/{n}"] = row
    book = roll.g4_seed()
    book["day"] = day
    book["frames"][2]["day"] = day
    book["slots"][2]["seq"].append(day)
    return dict(source=publication.key(source), day=day, rules=roll.RULES, targets=targets, g4=book)


def test_周包缺失因子或跨策略口径冲突时不得发布(weekly):
    frame = weekly["g4"]["frames"][2]
    target = weekly["targets"]["DIV-P16-M/3"]
    with pytest.raises(FeedError, match="股债比例"):
        target["equity"] = 0.3
        publication.pack(weekly)
    target["equity"] = 0.8
    with pytest.raises(FeedError, match="调仓日"):
        frame["day"] = weekly["g4"]["slots"][2]["seq"][-1] = "2026-12-17"
        publication.pack(weekly)
    frame["day"] = weekly["g4"]["slots"][2]["seq"][-1] = weekly["day"]
    frame["weak_flags"][next(iter(frame["weak_flags"]))] = [True]
    with pytest.raises(FeedError, match="选股因子"):
        publication.pack(weekly)


def test_六基准三个周位实盘计划与跨周回放逐单一致(database, weekly, monkeypatch):
    sessions = sessionmaker(database)
    monkeypatch.setattr(publication, "SessionLocal", sessions)
    source = manual.enabled_tushare_source()
    monkeypatch.setattr(replay_daily, "enabled_tushare_source", lambda: source)
    anchor = historical.replay_inputs(
        historical.FILE.with_name("dividend_replay.json.gz").read_bytes()
    )
    base = dict(anchor, anchor_source=sha256(source.key.encode()).hexdigest())
    monkeypatch.setattr(historical, "replay_inputs", lambda _: base)
    g4 = historical.g4_inputs(historical.FILE.with_name("dividend_g4_replay.json.gz").read_bytes())
    _, op, close, vol, quotes = g4["rows"][-1]
    start = date.fromisoformat(weekly["day"])
    now = datetime(2026, 12, 18, 18)
    monkeypatch.setattr(resonance, "now_china", lambda: now)
    monkeypatch.setattr(manual, "read_market_listings", lambda _: [])

    def bars(day, symbols):
        return {
            s: dict(open=quotes[s][0], close=quotes[s][1], lower=quotes[s][2], upper=quotes[s][3])
            for s in symbols
        }

    feed = SimpleNamespace(
        source=source,
        days=[date(2026, 12, d) for d in (17, 18, 21, 22)],
        bars=bars,
        proof=sha256(),
        dividend_events=lambda _: [],
        rows=lambda *args, **kwargs: [dict(close=close, vol=vol)],
    )
    monkeypatch.setattr(replay_daily, "CloseFeed", lambda *_: feed)
    monkeypatch.setattr(replay_daily, "market_data_cutoff", lambda: feed.days[2])
    monkeypatch.setattr(replay_close, "terminated", lambda *_: {})
    monkeypatch.setattr(replay_close, "fund", lambda *_: dict(prices=[op, close, vol], action=None))
    item = publication.pack(weekly)
    version = item.digest
    with sessions.begin() as db:
        db.add(item)
    with sessions() as db:
        assert replay_daily.publish(db, "dividend") == 2
        assert replay_daily.frames(db, "dividend", source.key)[0]["weekly"]["version"] == version
        for code in dividend_rules.PRIMARY:
            for n in (1, 2, 3):
                for capital in (30000, 200000):
                    financed = code in dividend_rules.HF_VERSIONS
                    run = SimpleNamespace(
                        mode="live",
                        strategy=code,
                        account_id="隔离",
                        created_at=now,
                        state=dict(initial(capital), phase=n, financing_pct=100 if financed else 0),
                    )
                    actual = dict(
                        cash=capital,
                        balance=capital,
                        positions=[],
                        debt=0,
                        credit=capital if financed else 0,
                        broker=dict(current=True),
                    )
                    state = resonance.process(run, feed, start, actual)
                    assert state["days"][-1]["target_version"] == version
                    assert not state["positions"] and not state["fills"]
                    planned = [
                        (o["symbol"], o["qty"] if o["side"] == "买入" else -o["qty"], o["limit"])
                        for o in state["signals"]
                    ]
                    replay = historical.recalculate(code, n, capital, start, None, db=db)
                    orders = [(r[2], r[7], r[8]) for r in replay["orders"]]
                    assert planned and sorted(planned) == sorted(orders), (code, n, capital)
