"""锁定策略集合、跨版路由及研究与实盘的依赖方向。"""

import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pytest

from app.domain import ddr_auction, ddr_core, dividend_manual
from app.domain.resonance import BENCHMARKS, CANDIDATES, CandidateStrategy, register_candidates
from app.domain.strategy_core import (
    STRATEGIES,
    Family,
    account_family,
    bind_families,
    directory,
    family_of,
)
from app.domain.strategy_kernel import FeedError, dividend_g4_core
from app.infrastructure.wealth_quant.series.ddr import original as ddr_original
from app.infrastructure.wealth_quant.series.replay import g4_replay as dividend_g4_replay
from app.infrastructure.wealth_quant.series.replay import weekly_replay
from app.services.strategy_runtime import production, research
from app.services.strategy_runtime.dividend import reference as dividend_g4


def test_所有在用策略均登记且两个版本共享同一分组() -> None:
    assert set(STRATEGIES) == dividend_manual.PRIMARY.keys()
    assert not STRATEGIES.keys() & (
        BENCHMARKS.keys() | CANDIDATES.keys() | ddr_original.NAMES.keys()
    )
    for code in STRATEGIES:
        family = family_of(code)
        assert account_family(code) is family
        assert family.is_ddr == (code in ddr_original.NAMES)
        assert family.requires_preopen == (code not in BENCHMARKS and code not in CANDIDATES)
        if family.is_ddr:
            assert (family is Family.WEEKLY) == (code in ddr_auction.NAMES)


@pytest.mark.parametrize("code", sorted(dividend_manual.RETIRED))
def test_旧红利可识别但不能重新准入(code: str) -> None:
    assert account_family(code) is Family.DIVIDEND
    assert code not in STRATEGIES
    with pytest.raises(FeedError):
        family_of(code)


def test_历史别名和未知代码不能作为实盘策略() -> None:
    for code in ("DDR-M", "UNKNOWN"):
        with pytest.raises(FeedError):
            account_family(code)
        with pytest.raises(FeedError, match="未登记的竞价策略"):
            ddr_core.plan({}, code, {}, "2025-01-03", {}, 0)


def test_周线模拟仅交付所选历史区间且不可进入原版撮合() -> None:
    w = weekly_replay.WeeklyMarket(
        dates=["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"],
        funds={s: np.array([[100.0, 100.0, 100000.0]] * 4) for s in ddr_auction.FUNDS},
        delist={},
        actions={},
        index={},
        op=[],
        close=[],
        buy=[],
        sell=[],
        valid=[],
        offset=0,
        goals=[(None, None, {})] * 4,
        pool={},
        gate=[False] * 4,
        stock=lambda symbol, t: {},
    )
    for code in ddr_auction.NAMES:
        for capital in (500000, 100000):
            with patch.object(weekly_replay, "replay", wraps=weekly_replay.replay) as replay:
                kwargs = {} if capital == 500000 else {"capital": capital}
                result = research.weekly(w, code, w.dates[1], w.dates[2], period="核验", **kwargs)
                replay.assert_called_once_with(w, (code, "核验", 1, 3, 0, 1, -1), capital=capital)
            assert result["策略"] == code and 0 < result["期末"] <= capital
        for invalid in (0, -1, float("nan"), float("inf")):
            with pytest.raises(ValueError):
                research.weekly(w, code, w.dates[1], w.dates[2], period="核验", capital=invalid)
        with pytest.raises(ValueError):
            research.auction(code, 500000, 0, None, None, 0, None)
    with pytest.raises(ValueError):
        research.weekly(w, "DDR-M-R1", w.dates[0], w.dates[1], period="核验")


def test_运行与回放共享决策计算() -> None:
    assert vars(production)["close_day"] is vars(research)["close_day"]
    assert ddr_original.plan is ddr_core.plan
    assert ddr_original.decision_frame is ddr_core.decision_frame
    for name in ("decision", "settle", "accrue"):
        core = getattr(dividend_g4_core, name)
        assert getattr(dividend_g4_replay, name) is core
        assert getattr(dividend_g4, name) is core


@pytest.mark.parametrize(
    "modules, forbidden",
    [
        (
            ["app.domain.strategy_core", "app.domain.strategy_kernel"],
            ["app.services", "app.infrastructure", "app.application", "app.models"],
        ),
        (
            [
                "app.services.strategy_runtime.research",
                "app.infrastructure.wealth_quant.series.replay",
            ],
            [
                "app.services.strategy_runtime.production",
                "app.services.strategy_runtime.tracking",
                "app.services.strategy_runtime.dividend.reference",
            ],
        ),
        (
            ["app.services.strategy_runtime.production"],
            [
                "app.services.strategy_runtime.research",
                "app.infrastructure.wealth_quant.series.replay",
                "wealth_quant.strategy.series.backtests",
                "wealth_quant.strategy.series.dividend.history",
                "wealth_quant.strategy.series.dividend.replay",
                "wealth_quant.strategy.series.dividend.g4_replay",
            ],
        ),
    ],
)
def test_独立加载策略核心和两种运行环境(modules: list[str], forbidden: list[str]) -> None:
    # 单独解释器可排除其他测试预先导入模块的干扰。
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import importlib, sys
for name in sys.argv[1].split(","):
    importlib.import_module(name)
unexpected = set(sys.argv[2:]).intersection(sys.modules)
if unexpected:
    raise RuntimeError(f"运行环境意外加载了 {sorted(unexpected)}")
""",
            ",".join(modules),
            *forbidden,
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )


def test_全部系列必须提供有效的适配器() -> None:
    assert research.ADAPTERS.keys() == production.ADAPTERS.keys() == set(Family)
    handlers = dict(production.ADAPTERS)
    snapshot = bind_families(handlers)
    for family in Family:
        with pytest.raises(ValueError, match="适配器"):
            bind_families({k: v for k, v in handlers.items() if k != family})
        with pytest.raises(ValueError, match="适配器"):
            bind_families({**handlers, family: None})
    handlers.clear()
    assert snapshot == production.ADAPTERS


def test_所有策略在加载历史数据前拒绝错配输入和无效资金() -> None:
    resonance = research.Resonance({}, 0, 1)
    dividend = research.Dividend(1, None, None)
    for code, family in STRATEGIES.items():
        wrong = dividend if family is Family.RESONANCE else resonance
        with pytest.raises(ValueError, match="不匹配"):
            research.run(code, 100000, wrong)
    for capital in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="本金"):
            research.run("N4", capital, resonance)


def test_竞价回放别名仅覆盖当前原版() -> None:
    assert set(research.AUCTION_CODES.values()) == set(ddr_core.ORIGINAL)
    for code in ddr_core.ORIGINAL:
        alias = code.removesuffix("-R1")
        assert research.AUCTION_CODES[alias] == research.AUCTION_CODES[code] == code
        with pytest.raises(FeedError):
            account_family(alias)
    assert research.AUCTION_CODES.keys().isdisjoint(ddr_auction.NAMES)


def test_策略目录覆盖全部在用策略且不展示别名与退役版本() -> None:
    all_rows = directory([], dividend=True, ddr=True)
    assert len(all_rows) == len(STRATEGIES)
    assert {row["code"] for row in all_rows if row["name"]} == STRATEGIES.keys()
    assert directory(dividend_manual.RETIRED, dividend=False, ddr=False) == directory(
        [], dividend=True, ddr=False
    )


def test_注册校验和核心输出不能越过受管候选范围() -> None:
    rule = CandidateStrategy("TEST", "测试", "N4", lambda day, rows: {})
    with pytest.raises(ValueError):
        register_candidates(rule, rule)
    with pytest.raises(ValueError):
        register_candidates(CandidateStrategy("TEST", "测试", "UNKNOWN", rule.decide))
    for weights in ({"other": 0.1}, {"a": 0.7}, {"a": -0.1}, {"a": float("nan")}):

        def decide(
            day: str, rows: list[dict[str, object]], result: dict[str, float] = weights
        ) -> dict[str, float]:
            return result

        with pytest.raises(FeedError):
            CandidateStrategy("TEST", "测试", "N4", decide).targets(
                "2025-01-02", [dict(symbol="a", weight=0.5)]
            )


def test_仅新增研究核心不登记到平台且可离线复核() -> None:
    # 在独立解释器装配临时策略，确保无需修改任何环境的适配器或生产目录。
    root = Path(__file__).resolve().parents[3]
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
sys.path.insert(0, "apps/api")
from datetime import date
from unittest.mock import Mock
from app.domain.strategy_kernel import initial
from app.services.strategy_runtime.context import ProductionDay
from app.services.strategy_runtime.resonance.production import _resonance
from app.services.strategy_runtime.resonance.research import Resonance
from app.domain import resonance as core
from app.domain.strategy_kernel import ddr_recovery

ddr_recovery.RECOVERY["DDR-VXR-HT-TEST"] = "研究样例"
code = "F-TEST-CASH"
seen = []

def decide(day, rows):
    seen.append(day)
    rows[0]["close"] = 1
    return {rows[0]["symbol"]: rows[0]["weight"] / 2}

core.CANDIDATES = core.register_candidates(core.CandidateStrategy(code, "半仓核验", "N4", decide))
from app.domain.strategy_core import STRATEGIES, directory
from app.infrastructure.wealth_quant.series.catalog import lineage

assert "DDR-VXR-HT-TEST-R1" not in STRATEGIES
assert not core.uses_margin(code)
assert code not in STRATEGIES and code not in {entry.code for entry in lineage()}
assert code not in {x["code"] for x in directory([], dividend=False, ddr=False)}
days = ["2025-01-02", "2025-01-03"]
row = dict(symbol="600000.SH", name="测试证券", industry="测试行业", close=10, weight=1)
data = dict(dates=days, signals={"N4": {days[0]: [row]}}, bars={}, events={})
history = Resonance(data, 0, 1).execute(code, 500000)
state = initial(500000)
feed = Mock()
feed.bars.return_value = {}
feed.select.return_value = ([row], "冻结信号")
feed.proof.hexdigest.return_value = "test"
day = date.fromisoformat(days[0])
_resonance(state, ProductionDay(code, feed, day, days[1], "", {}))
feed.select.assert_called_once_with("N4", day)
assert seen == [days[0], days[0]]
assert row["close"] == 10
assert state["signals"] == history["signals"]
order, = state["signals"]
assert order["qty"] == 23800 and order["limit"] == 10.5
""",
        ],
        cwd=root,
        check=True,
    )


@pytest.mark.parametrize("code", sorted(dividend_manual.HF_VERSIONS))
def test_融资策略零借款时也拒绝普通账户重算(code: str) -> None:
    with pytest.raises(FeedError, match="融资策略仅支持信用账户"):
        production.transition_day(
            code,
            "ordinary",
            Mock(),
            date(2026, 12, 14),
            {"debt": 0, "positions": []},
            history=[],
            settings={"fee_account": "ordinary", "financing_pct": 0},
        )
