"""隔离验证五基准周包从入库到实盘读取的边界。"""

from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_kernel import FeedError
from app.infrastructure.wealth_quant.series.dividend import manual as manual
from app.infrastructure.wealth_quant.series.dividend import roll as roll
from app.models.resonance import ResonanceReplayDay
from app.services.strategy_runtime.dividend import publication as pub


def test_周包发布与重度防御(monkeypatch):
    engine = create_engine("sqlite://")
    ResonanceReplayDay.__table__.create(engine)
    sessions = sessionmaker(engine)
    source = SimpleNamespace(key="测试源")
    monkeypatch.setattr(pub, "SessionLocal", sessions)
    monkeypatch.setattr(manual, "enabled_tushare_source", lambda: source)
    day = roll.ANCHOR
    book = roll.g4_seed()
    targets = {
        f"{code}/{n}": dict(manual.weekly_target(code, n), equity=0.55)
        for code in dividend_rules.NAMES
        for n in range(1, 4)
    }
    monkeypatch.setattr(roll, "ANCHOR", date(2026, 12, 4))
    with pytest.raises(FeedError, match="等待最新周度"):
        pub.current("DIV-G4-A", 1, day)
    doc = dict(day=str(day), g4=book, targets=targets, rules=roll.RULES, source=pub.key(source))
    with sessions.begin() as db:
        db.add(pub.pack(doc))
    for code in dividend_rules.G4_VARIANTS:
        for n in range(1, 4):
            row = pub.current(code, n, day)
            assert row["equity"] == pytest.approx(0.44)
            assert row["weights"] == book["frames"][n - 1]["J5" if code == "DIV-G4-A" else "J2"]
    with sessions.begin() as db:
        db.get(ResonanceReplayDay, (doc["source"], day)).payload = b"broken"
    with pytest.raises(FeedError, match="指纹"):
        pub.current("DIV-G4-A", 1, day)
    book["frames"][0]["day"] = "2026-12-12"
    with pytest.raises(FeedError, match="周序"):
        pub.pack(doc)
