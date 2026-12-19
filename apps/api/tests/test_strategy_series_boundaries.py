"""系列与版本只登记一次，运行和研究保持独立。"""

import ast
from pathlib import Path

import pytest

from app.domain import dividend_manual as dividend_rules
from app.domain.strategy_core import Family, family_of
from app.infrastructure.wealth_quant.series.catalog import lineage
from app.infrastructure.wealth_quant.series.replay import weekly_replay
from app.services.strategy_runtime import production, research

APP = Path(__file__).resolve().parents[1] / "app"


def test_周线直接使用历史数据无需导入旧脚本() -> None:
    day = "2025-01-02"
    data = weekly_replay.WeeklyMarket(
        dates=[day],
        funds={},
        delist={},
        actions={},
        index={},
        op=[],
        close=[],
        buy=[],
        sell=[],
        valid=[],
        offset=0,
        goals=[],
        pool={},
        gate=[False],
        stock=lambda symbol, t: {},
    )
    summary = research.weekly(data, "DDR-M-A1", day, day, period="单日", capital=12345)
    assert summary["期末"] == 12345
    with pytest.raises(ValueError, match="漏单"):
        research.weekly(data, "DDR-M-A1", day, day, period="单日", missed=5)


def test_系列目录与两端装配一致() -> None:
    families = set()
    for row in lineage():
        if row.status in ("退役兼容", "仅研究"):
            continue
        family = family_of(row.code)
        families.add(family)
        root = f"app.services.strategy_runtime.{row.series}"
        assert production.ADAPTERS[family].__module__ == f"{root}.production"
        assert research.ADAPTERS[family].__module__ == f"{root}.research"
    assert families == {Family.DIVIDEND}


def test_运行与研究均不得恢复旧转发模块() -> None:
    removed = (
        {
            "app.domain." + name
            for name in (
                "ddr",
                "ddr_candidates",
                "ddr_dynamic",
                "ddr_observers",
                "ddr_overlay",
                "ddr_parent",
                "ddr_recovery",
                "ddr_stream",
                "dividend_credit",
                "dividend_fees",
                "dividend_g4",
                "dividend_g4_core",
                "dividend_replay",
                "dividend_roll",
            )
        }
        | {
            "app.services." + name
            for name in (
                "resonance",
                "resonance_journal",
                "resonance_history",
                "resonance_live",
                "dividend_g4",
                "dividend_publication",
                "dividend_g4_replay",
                "replay_daily",
                "replay_updates",
            )
        }
        | {
            "app.infrastructure.wealth_quant.replay_close",
            "app.infrastructure.wealth_quant.series.resonance.feed",
            "app.infrastructure.wealth_quant.series.dividend.instruments",
        }
    )
    flat = tuple(
        "app.infrastructure.wealth_quant." + prefix
        for prefix in ("ddr", "dividend_", "resonance_", "series_replay")
    )

    def check(name: str, path: Path) -> None:
        assert not name.startswith(flat), (path, name)
        assert name not in removed, (path, name)

    for folder in (APP, APP.parent / "tests", APP.parents[2] / "scripts"):
        for path in folder.rglob("*.py"):
            if folder == APP:
                check(".".join(path.relative_to(APP.parent).with_suffix("").parts), path)
            text = path.read_text()
            if "app." not in text:
                continue
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.ImportFrom) and node.module:
                    check(node.module, path)
                    for alias in node.names:
                        check(f"{node.module}.{alias.name}", path)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        check(alias.name, path)


def test_回放数据读取不依赖任务和发布服务() -> None:
    root = APP / "infrastructure/wealth_quant/series"
    for name in (
        "ddr/history23",
        "ddr/history86",
        "dividend/manual",
        "dividend/historical",
        "history",
    ):
        path = root / f"{name}.py"
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("app.services"), path
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith("app.services") for a in node.names), path


def test_研究适配不导入实盘实现且不能反向依赖() -> None:
    root = APP / "services/strategy_runtime"
    for role, forbidden in (("production", "research"), ("research", "production")):
        for path in root.rglob(f"{role}.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    assert (node.module or "").split(".")[-1] != forbidden, path
                if isinstance(node, ast.Import | ast.ImportFrom):
                    assert all(n.name.split(".")[-1] != forbidden for n in node.names), path


def test_账户服务和系列适配不得绕过统一入口() -> None:
    root = APP / "infrastructure/wealth_quant/series"
    for path in APP.rglob("*.py"):
        source = path.read_text()
        if not any(key in source for key in ("app.services", "wealth_quant")):
            continue
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{a.name}" for a in node.names]
            else:
                continue
            for name in names:
                if root in path.parents:
                    assert not name.startswith("app.services."), (path, name)
                    if name.startswith("wealth_quant.strategy.series."):
                        assert name.split(".")[3] in {
                            "api",
                            "backtests",
                            "catalog",
                            "research_names",
                        }, (path, name)


def test_输入适配和周位轮换共用量化接口() -> None:
    from app.domain import strategy_kernel
    from app.infrastructure.wealth_quant.series import market
    from app.infrastructure.wealth_quant.series.ddr import network
    from app.infrastructure.wealth_quant.series.dividend import roll
    from app.services.strategy_runtime.dividend import reference

    assert roll.rotate is strategy_kernel.dividend_roll.rotate
    assert roll.compute_targets is strategy_kernel.dividend_roll.compute_targets
    assert vars(reference)["kernel"] is strategy_kernel.dividend_g4_core
    assert (
        vars(market)["selection"].select.__module__
        == "wealth_quant.strategy.series.resonance.selection"
    )
    assert vars(network)["kernel"].update.__module__ == "wealth_quant.strategy.series.ddr.network"


def test_共用财务与趋势计算只保留一份实现() -> None:
    from app.domain import strategy_kernel
    from app.infrastructure.wealth_quant.series import statements
    from app.infrastructure.wealth_quant.series.ddr import live, rebound, refresh
    from app.infrastructure.wealth_quant.series.dividend import roll

    assert vars(refresh)["financials"] is statements.financials
    assert vars(roll)["statements"] is statements
    assert vars(live)["signals"] is vars(rebound)["signals"]
    assert vars(live)["signals"].screen is strategy_kernel.ddr_stream.screen
    assert refresh.market_width is vars(refresh)["regime_kernel"].market_width
    assert (
        vars(statements)["fundamentals"].update.__module__
        == "wealth_quant.strategy.series.fundamentals"
    )


def test_融资子版沿用核心组合基础上限并保留原周包范围() -> None:
    from app.domain import strategy_core

    rows = {
        row["code"]: (row["stock"], row["industry"])
        for row in strategy_core.directory([], dividend=True, ddr=False, published_only=True)
    }
    assert rows["DIV-P16-M"] == rows["DIV-P12-M"] == (0.14, 0.20)
    assert rows["DIV-G4-HF"] == rows["DIV-G4-J40"] == rows["DIV-G4-C"] == (0.22, 0.25)
    assert len(dividend_rules.G4_NAMES) == 5
    assert (
        set(dividend_rules.G4_VARIANTS)
        == dividend_rules.G4_NAMES.keys() | dividend_rules.HF_VERSIONS.keys()
    )


def test_红利结转权益与历史回放各有唯一计算入口() -> None:
    from app.domain import strategy_kernel
    from app.infrastructure.wealth_quant.series import replay
    from app.infrastructure.wealth_quant.series.dividend import extension, manual, roll
    from app.services.strategy_runtime.dividend import reference

    assert roll.kernel.settle_week is strategy_kernel.dividend_roll.settle_week
    assert reference.kernel.distributions is strategy_kernel.dividend_g4_core.distributions
    assert manual.dividend_g4_core.entitlement_value is vars(replay.g4_replay)["entitlement_value"]
    assert replay.dividend_history.__name__ == "wealth_quant.strategy.series.dividend.history"
    assert not hasattr(strategy_kernel, "dividend_replay")
    assert not hasattr(extension, "append")
    assert not hasattr(extension, "classic_quotes")


def test_实盘不再转发历史重算和旧异常模块() -> None:
    from app.infrastructure.wealth_quant.series.dividend import historical, manual

    for name in ("bundle", "decode", "recalculate", "replay_inputs", "g4_inputs", "history"):
        assert callable(getattr(historical, name))
        assert not hasattr(manual, name)
    assert not (APP / "domain/feed_error.py").exists()
    assert not (APP / "infrastructure/wealth_quant/feed_error.py").exists()


def test_盘前数据与实盘编排各自独立() -> None:
    from app.domain import strategy_kernel
    from app.infrastructure.wealth_quant.series import auction
    from app.infrastructure.wealth_quant.series.dividend import manual
    from app.services.strategy_runtime import preopen

    assert not hasattr(manual, "auction_check")
    assert vars(preopen)["read_stocks"] is auction.read_stocks
    assert vars(preopen)["execution"] is strategy_kernel.execution
    for folder in (
        APP / "services/strategy_runtime/dividend",
        APP / "infrastructure/wealth_quant/series/dividend",
    ):
        for module in folder.glob("*.py"):
            for node in ast.walk(ast.parse(module.read_text())):
                if isinstance(node, ast.ImportFrom):
                    assert node.module != "app.domain.resonance", module
