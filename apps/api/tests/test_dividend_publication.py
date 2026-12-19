"""用冻结历史周和独立账本验证红利发布。"""

import gzip
import json
from datetime import date
from hashlib import sha256
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_kernel import FeedError, dividend_roll
from app.infrastructure.wealth_quant.series.dividend import manual as manual
from app.infrastructure.wealth_quant.series.dividend import roll as roll
from app.services.strategy_runtime.dividend import publication as pub
from app.workers.celery_app import celery_app

pytest_plugins = ["tests.test_program_run_execution"]


def test_周榜保留小数分红且缺失同期数据不判增减():
    symbols = [f"{i:06}.SZ" for i in range(1, 17)]
    cash = 200_000_000.75
    prior = [None, cash - 1, cash + 1, cash + 0.01] + [cash] * 12
    seed = {
        "day": "2025-03-21",
        "fy": [(s, y, cash, 0) for s in symbols for y in range(2019, 2024)],
        "cash": [
            (s, day, value)
            for s in symbols
            for day, value in [
                ("2024-03-28", 1_000_000),
                ("2024-06-03", 100_000_000.25),
                ("2024-09-02", 100_000_000.50),
            ]
        ],
        "stocks": {
            s: {
                "facts": [400_000_000, -0.1, 5, 300_000_000, "2024-09-30", None],
                "cash": [value] + [cash] * 51,
                "liquidity": [[50_000_000, 1]] * 3,
                "dates": list(range(129)),
                "pay": [0.5] * 129,
            }
            for s, value in zip(symbols, prior, strict=True)
        },
    }
    result = dividend_roll.rank(
        seed,
        date(2025, 3, 28),
        dict.fromkeys(symbols, (5e9, 50_000_000, 1)),
        dict.fromkeys(symbols, "801780.SI"),
        dict.fromkeys(symbols, date(2010, 1, 1)),
    )
    assert result["top"] == symbols
    assert result["inc"] == [symbols[1]]
    assert result["weak"] == [symbols[2]]
    assert all(info["cash"][-1] == cash for info in seed["stocks"].values())


def test_跨月第三周位维持原权重(monkeypatch):
    monkeypatch.setattr(manual, "enabled_tushare_source", lambda: True)
    seed = roll.load()
    for width in (8, 12, 16):
        weights, weak = dividend_roll.targets(seed["slots"], width)
        fixed = manual.weekly_target(f"DIV-P{width:02}-M", 3)
        assert weights == pytest.approx(fixed["weights"], abs=1e-9)
        assert weak == fixed["weak"]


@pytest.mark.parametrize(
    "close,expected", [(94, [0.75, 0.65, 0.6]), (90, [0.55, 0.3, 0.3]), (106, [0.8] * 3)]
)
def test_防御方向与连续确认(close, expected):
    for n, level in enumerate(expected, 1):
        assert (
            dividend_roll.defense({"nav": [100] * 26 + [close] * n, "marks": range(-n, 1)}) == level
        )


def test_仅按完整交易周更新():
    feed = SimpleNamespace(days=[date(2026, 9, 30), date(2026, 10, 9), date(2026, 10, 12)])
    assert pub.last_week(feed, date(2026, 10, 8)) == feed.days[0]
    assert pub.last_week(feed, feed.days[2]) == feed.days[1]
    assert celery_app.conf.beat_schedule["dividend-weekly"]["task"] == "wealth_os.dividend.weekly"


def test_隔离来源缺失及损坏的周包(database, monkeypatch):
    source = SimpleNamespace(key="test")
    day = roll.ANCHOR
    monkeypatch.setattr(manual, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(pub, "SessionLocal", sessionmaker(database))
    monkeypatch.setattr(roll, "ANCHOR", date(2026, 12, 4))
    rows = {
        f"{code}/{phase}": manual.weekly_target(code, phase)
        for code in dividend_rules.NAMES
        for phase in (1, 2, 3)
    }
    with pytest.raises(FeedError, match="等待最新"):
        pub.current("DIV-P12-M", 1, day)
    with pytest.raises(FeedError, match="等待最新"):
        pub.current("DIV-P12-M", 1, date(2026, 11, 27))
    frame = dict(source=pub.key(source), day=str(day), rules=roll.RULES, targets=rows)
    raw = gzip.compress(json.dumps(frame).encode())
    digest = sha256(raw).hexdigest()
    with pub.SessionLocal() as db:
        item = pub.ResonanceReplayDay(source=pub.key(source), day=day, digest=digest, payload=raw)
        db.add(item)
        db.commit()
        assert pub.current("DIV-P12-M", 1, day)["version"] == digest
        source.key = "other"
        with pytest.raises(FeedError, match="等待最新"):
            pub.current("DIV-P12-M", 1, day)
        source.key = "test"
        item.payload = raw + b"x"
        db.commit()
        with pytest.raises(FeedError, match="指纹"):
            pub.current("DIV-P12-M", 1, day)
    rows.pop("DIV-P08-M/1")
    with pytest.raises(FeedError, match="三个基准"):
        pub.pack(dict(day=str(day), targets=rows))
    monkeypatch.setattr(manual, "enabled_tushare_source", lambda: None)
    with pytest.raises(FeedError, match="未启用"):
        pub.current("DIV-P12-M", 1, day)


def test_退市历史票按各周位换榜时点剔除且不递补():
    seed = roll.load()
    group = ["a", "b", "c"]
    for slot in seed["slots"]:
        slot["lists"] = [group] * 12
    day = date(2026, 12, 4)
    roll.rotate(seed, day, dict(top=group, inc=[], weak=[], sectors={}, inactive=["a"]))
    assert dividend_roll.votes(seed["slots"][0], 2) == {"b": 12}
    assert dividend_roll.votes(seed["slots"][1], 2) == {"a": 12, "b": 12}


def test_起始周第二周位沿用上次调仓时的目标():
    seed = roll.load()
    seed["day"] = "2026-12-04"
    rows = roll.compute_targets(seed, {"sectors": {}})
    for width, count in [(8, 29), (12, 38), (16, 52)]:
        current = rows[f"DIV-P{width:02}-M/2"]
        assert current["rebalance"] == "2026-11-13"
        assert len(current["weights"]) == count
        assert current["weights"] != dividend_roll.targets(seed["slots"], width)[0]
