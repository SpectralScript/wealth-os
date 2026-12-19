"""核验研究谱系、运行登记和发布隔离。"""

from dataclasses import replace

import pytest

from app.domain import strategy_core
from app.domain.dividend_manual import RETIRED
from app.domain.strategy_core import STRATEGIES, published_codes
from app.infrastructure.wealth_quant.series import catalog


def test_所有版本均有唯一归属且上架由运行端控制() -> None:
    rows = catalog.lineage()
    by_code = {row.code: row for row in rows}
    assert len(rows) == len(by_code)
    assert set(by_code) == STRATEGIES.keys() == set(published_codes())
    assert all(row.status == "已上架" for row in rows)
    assert not RETIRED.intersection(by_code)
    assert by_code["DIV-G4-HF"].parent == "DIV-G4-C"
    assert by_code["DIV-G4-J40"].parent == "DIV-G4-C"
    assert "DDR-M-A1" not in by_code and "DIV-G4-B6" not in by_code


def test_研究新增同系列子版不进入账户和上架范围(monkeypatch: pytest.MonkeyPatch) -> None:
    existing = catalog.variants()
    new = replace(existing[0], branch="G4", code="DIV-G4-TEST", parent="DIV-G4-C")
    monkeypatch.setattr(
        strategy_core,
        "IDENTITIES",
        {
            **strategy_core.IDENTITIES,
            new.code: replace(
                existing[0].identity, internal_code=new.code, internal_name="研究测试"
            ),
        },
    )
    monkeypatch.setattr(catalog, "variants", lambda: (*existing, new))
    assert new.code not in {row.code for row in catalog.lineage()}
    assert new.code not in STRATEGIES and new.code not in RETIRED
    assert not strategy_core.published(new.code)


def test_同系列可以只开放单个版本(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(strategy_core, "PUBLISHED_CODES", frozenset({"DIV-G4-C"}))
    assert published_codes() == ("DIV-G4-C",)
    assert not strategy_core.published("DIV-G4-HF")
    rows = strategy_core.directory(STRATEGIES, dividend=True, ddr=True, published_only=True)
    assert [row["code"] for row in rows] == ["DIV-G4-C"]


@pytest.mark.parametrize("parent", ["DIV-G4-HF", "N4", "不存在"])
def test_拒绝循环跨系列及不存在的上级(monkeypatch: pytest.MonkeyPatch, parent: str) -> None:
    broken = tuple(
        replace(row, parent=parent) if row.code == "DIV-G4-C" else row for row in catalog.variants()
    )
    monkeypatch.setattr(catalog, "variants", lambda: broken)
    with pytest.raises(ValueError, match="上级无效"):
        catalog.lineage()


def test_名称与上架状态一致且旧键不变() -> None:
    rows = catalog.lineage()
    assert len({r.internal_code for r in rows}) == len(rows)
    assert len({(r.internal_series_name, r.internal_name) for r in rows}) == len(rows)
    assert len({(r.formal_series_name, r.formal_name) for r in rows if r.formal_name}) == len(
        published_codes()
    )
    for row in rows:
        assert row.internal_code and row.internal_name and row.internal_series_name
        assert (
            bool(row.formal_name) == bool(row.formal_series_name) == (row.code in published_codes())
        )
    labels = {row.code: row for row in rows}
    assert "N稳" not in labels
    assert labels["DIV-G4-HF"].legacy_name == "长青红利 · 融资进取"
    assert labels["DIV-G4-HF"].name == "红利股债配置 · 常入榜股融资"
    assert not strategy_core.published("RES-C1")
