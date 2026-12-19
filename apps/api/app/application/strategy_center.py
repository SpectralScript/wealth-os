"""在共振既有撮合边界外隔离资金。过滤仅作用于新增候选，退出始终由原实例处理。"""

import json
from collections import Counter
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.application.strategy_analysis import diagnostics, exposure, filter_report
from app.application.strategy_registry import METHODS, adapter
from app.domain.strategy_kernel import FeedError, Row, money
from app.infrastructure.wealth_quant.series.resonance.history import VERSION, history_version
from app.infrastructure.wealth_quant.source import verify_source_runtime
from app.services.strategy_runtime.research import window

ENGINE = "portfolio-2"


def implementation_digest() -> str:
    base = Path(__file__).resolve().parents[1]
    files = (
        "domain/resonance.py",
        "services/strategy_runtime/research.py",
        "services/strategy_runtime/resonance/research.py",
        "infrastructure/wealth_quant/series/resonance/history.py",
        "domain/strategy_core.py",
        "services/strategy_runtime/tracking.py",
        "infrastructure/wealth_quant/series/market.py",
        "application/strategy_center.py",
        "application/strategy_registry.py",
        "application/strategy_analysis.py",
        "application/strategy_observations.py",
        "application/strategy_monitor.py",
    )
    return sha256(b"".join((base / f).read_bytes() for f in files)).hexdigest()


IMPLEMENTATION = implementation_digest()
Percent = Annotated[int, Field(strict=True, ge=1, le=100)]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)
    capital: int = Field(strict=True, ge=1000, le=100000000)
    weights: dict[str, Percent] = Field(min_length=1, max_length=7)
    confirmations: int = Field(default=1, strict=True, ge=1)
    cap: int = Field(default=150, strict=True, ge=1, le=150)
    industry_cap: int = Field(default=150, strict=True, ge=1, le=150)
    portfolio_stock: int = Field(default=150, strict=True, ge=1, le=150)
    portfolio_industry: int = Field(default=150, strict=True, ge=1, le=150)
    gross_limit: int = Field(default=150, strict=True, ge=1, le=150)
    trend: bool = False
    financing: bool = False
    start: date
    end: date

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.weights.keys() - METHODS.keys() or sum(self.weights.values()) > 100:
            raise ValueError("仅支持已登记的执行方案，分配合计不能超过 100%")
        if (
            self.confirmations > len(self.weights)
            or min(self.weights.values()) * self.capital < 100000
        ):
            raise ValueError("请核对确认数，每个成员至少分配 1000 元")
        if not self.financing and any(METHODS[c].financing for c in self.weights):
            raise ValueError("融资方案需要明确启用模拟融资")
        return self

    def budget(self, code: str) -> float:
        return self.capital * self.weights[code] / 100

    def entries(self, code: str, pools: dict[str, list[Row]], strong: bool) -> list[Row]:
        if self.trend and not strong:
            return []
        hits = Counter(sym for pool in pools.values() for sym in {r["symbol"] for r in pool})
        selected = [
            dict(r, weight=min(r["weight"], min(self.cap, self.portfolio_stock) / 100))
            for r in pools[code]
            if hits[r["symbol"]] >= self.confirmations
        ]

        # 按原候选比例压缩超限行业，不把释放的预算转给其他行业。
        exposure: dict[str, float] = {}
        for row in selected:
            industry = row.get("industry") or "未知"
            exposure[industry] = exposure.get(industry, 0) + row["weight"]
        for row in selected:
            total = exposure[row.get("industry") or "未知"]
            if total > min(self.industry_cap, self.portfolio_industry) / 100 + 1e-12:
                row["weight"] *= min(self.industry_cap, self.portfolio_industry) / 100 / total
        gross = sum(r["weight"] for r in selected)
        if gross > self.gross_limit / 100 + 1e-12:
            for row in selected:
                row["weight"] *= self.gross_limit / 100 / gross
        return selected


def totals(states: dict[str, Row], capital: int, label: str) -> Row:
    reserve = money(capital - sum(s["capital"] for s in states.values()))
    prior = peak = float(capital)
    drawdown = 0.0
    overlap = opposed = 0
    daily = []
    for rows in zip(*(s["days"] for s in states.values()), strict=True):
        if len({r["day"] for r in rows}) != 1:
            raise FeedError("成员交易日历不一致")
        value = money(reserve + sum(r["equity"] for r in rows))
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
        symbols = Counter(p["symbol"] for r in rows for p in r["positions"])
        overlap += int(any(n > 1 for n in symbols.values()))
        orders = [p for r in rows for p in r["signals"]]
        buys = {p["symbol"] for p in orders if p["side"] == "买入"}
        opposed += int(any(p["symbol"] in buys and p["side"] == "卖出" for p in orders))
        daily.append(
            dict(
                day=rows[0]["day"],
                equity=value,
                drawdown=value / peak - 1,
                change=value / prior - 1 if prior > 0 else None,
                cash=money(reserve + sum(r["cash"] for r in rows)),
                debt=money(sum(r["debt"] for r in rows)),
            )
        )
        prior = value
    fills = [f for s in states.values() for f in s["fills"]]
    return dict(
        label=label,
        equity=prior,
        reserve=reserve,
        net=prior / capital - 1,
        drawdown=drawdown,
        worst=min((r["change"] for r in daily if r["change"] is not None), default=None),
        turnover=sum(f["qty"] * (f["price"] or 0) for f in fills) / capital,
        costs=money(sum(f["fee"] for f in fills) + sum(s["interest"] for s in states.values())),
        overlap=overlap,
        opposed=opposed,
        count=len(daily),
        daily=daily,
    )


def filtered(plan: Plan, data: Row, code: str, left: int, right: int) -> Row:
    days = data["dates"][left:right]
    signals = {}
    audit: dict[str, Row] = {}
    for i, day in enumerate(days, left):
        pools = {c: adapter(c).candidates(c, data, day) for c in plan.weights}
        allowed = not plan.trend or data["index"][i + 1] > data["index"][i - 19]
        signals[day] = plan.entries(code, pools, allowed)
        if pools[code]:
            audit[day] = dict(before=pools[code], after=signals[day], market_allowed=allowed)
    account = adapter(code).simulate(
        code, {**data, "signals": {code: signals}}, plan.budget(code), left, right
    )
    for record in account["days"]:
        if record["day"] in audit:
            record["filter"] = audit[record["day"]]
    return account


def experiment(plan: Plan, data: Row, left: int, right: int, label: str) -> Row:
    if plan.confirmations > len(plan.weights):
        return dict(label=label, blocked="剩余方案不足入选门槛")
    states = {code: filtered(plan, data, code, left, right) for code in plan.weights}
    result = totals(states, plan.capital, label)
    result.pop("daily")
    return result


def backtest(plan: Plan) -> Row:
    data = history_version()
    left, right = window(data, str(plan.start), str(plan.end))
    days = data["dates"][left:right]
    if plan.trend and left < 19:
        raise FeedError("市场过滤需要 20 个交易日的指数历史，请推迟起点")
    fixed = {}
    fused = {}
    comparisons = []
    for code in plan.weights:
        solo = adapter(code).simulate(code, data, plan.capital, left, right)
        comparisons.append(totals({code: solo}, plan.capital, code))
        fixed[code] = adapter(code).simulate(code, data, plan.budget(code), left, right)
        fused[code] = filtered(plan, data, code, left, right)
    comparisons.append(totals(fixed, plan.capital, "固定预算"))
    if len(fixed) > 1:
        for code in fixed:
            comparisons.append(
                totals({c: s for c, s in fixed.items() if c != code}, plan.capital, "移除 " + code)
            )
    comparisons.append(totals(fused, plan.capital, "应用过滤"))
    report = filter_report(fused)
    report["sources"] = len({METHODS[c].source for c in plan.weights})
    report["first_difference"] = next(
        (
            d["day"]
            for d, f in zip(comparisons[-1]["daily"], comparisons[len(fixed)]["daily"], strict=True)
            if d["equity"] != f["equity"] or d["cash"] != f["cash"]
        ),
        None,
    )
    experiments = []
    if plan.trend:
        experiments.append(
            experiment(plan.model_copy(update={"trend": False}), data, left, right, "取消趋势过滤")
        )
    if plan.confirmations > 1:
        experiments.append(
            experiment(
                plan.model_copy(update={"confirmations": 1}), data, left, right, "取消共同入选"
            )
        )
    if len(plan.weights) > 1:
        for remove in plan.weights:
            subset = {k: v for k, v in plan.weights.items() if k != remove}
            experiments.append(
                experiment(
                    plan.model_copy(update={"weights": subset}),
                    data,
                    left,
                    right,
                    "融合移除 " + remove,
                )
            )
    enrich(fused, comparisons[-1], plan)
    regimes: Row = {}
    for i, row in enumerate(comparisons[-1]["daily"], left):
        # 当日损益只按上一个收盘已知的市场状态分组。
        label = (
            "历史不足"
            if i < 20
            else "上证近20日上涨"
            if data["index"][i] > data["index"][i - 20]
            else "上证近20日未涨"
        )
        regime = regimes.setdefault(label, dict(count=0, total=0.0, positive=0))
        if row["change"] is not None:
            regime["count"] += 1
            regime["total"] += row["change"]
            regime["positive"] += int(row["change"] > 0)

    for item in comparisons[:-1]:
        item.pop("daily")
    return dict(
        start=days[0],
        end=days[-1],
        benchmark=data["index"][right] / data["index"][left] - 1,
        filters=report,
        experiments=experiments,
        regimes=regimes,
        comparisons=comparisons,
        accounts=fused,
    )


def enrich(states: dict[str, Row], summary: Row, plan: Plan) -> None:
    summary["analysis"] = diagnostics(states, summary, plan.capital)
    for i, d in enumerate(summary["daily"]):
        positions = tuple(s["days"][i] for s in states.values())
        risk = exposure(positions, d["equity"])
        risk["breaches"] = [
            title
            for title, value, limit in (
                ("单股", risk["stock_max"], plan.portfolio_stock),
                ("行业", risk["industry_max"], plan.portfolio_industry),
                (
                    "总市值",
                    risk["gross"] / d["equity"] if d["equity"] > 0 else None,
                    plan.gross_limit,
                ),
            )
            if value is None or value > limit / 100 + 1e-9
        ]
        d["risk"] = risk
        if i >= 20 and summary["daily"][i - 20]["equity"] > 0:
            d["rolling"] = d["equity"] / summary["daily"][i - 20]["equity"] - 1
    summary["breach_days"] = sum(bool(d["risk"]["breaches"]) for d in summary["daily"])


def frozen(plan: Plan) -> Row:
    config = plan.model_dump(mode="json")
    try:
        quant = verify_source_runtime()["execution_environment_id"]
    except (OSError, ValueError, KeyError, ImportError) as exc:
        raise FeedError("量化源码身份核验失败，请检查开发环境") from exc
    rules = dict(
        quant=quant,
        engine=ENGINE,
        history=VERSION,
        implementation=IMPLEMENTATION,
        members=[METHODS[c].describe() for c in sorted(plan.weights)],
    )
    rule_id = sha256(
        json.dumps(
            [rules, {k: v for k, v in config.items() if k not in ("name", "start", "end")}],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return dict(plan=config, rule_id=rule_id, **rules)
