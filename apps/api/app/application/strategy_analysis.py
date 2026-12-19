"""组合分析保留原始分母，不对缺失收益或零波动序列填零。"""

from collections import defaultdict
from itertools import combinations
from math import fsum
from statistics import correlation, mean

from app.domain.strategy_kernel import Row, money


def exposure(rows: tuple[Row, ...], equity: float) -> Row:
    symbols: dict[str, list[float]] = defaultdict(list)
    industries: dict[str, float] = defaultdict(float)
    for r in rows:
        for p in r["positions"]:
            value = p["qty"] * p["close"]
            symbols[p["symbol"]].append(value)
            industries[p.get("industry") or "未知"] += value
    amounts = {s: money(sum(parts)) for s, parts in symbols.items()}
    gross = sum(amounts.values())
    duplicated = sum(sum(v) - max(v) for v in symbols.values())
    return dict(
        symbols=amounts,
        industries={k: money(v) for k, v in industries.items()},
        gross=money(gross),
        overlap_value=money(duplicated),
        overlap_ratio=duplicated / gross if gross else None,
        stock_max=max(amounts.values(), default=0) / equity if equity > 0 else None,
        industry_max=max(industries.values(), default=0) / equity if equity > 0 else None,
        shock=money(-gross * 0.1),
    )


def corr(a: list[float], b: list[float]) -> float | None:
    if len(set(a)) < 2 or len(set(b)) < 2:
        return None
    return correlation(a, b)


def diagnostics(states: dict[str, Row], summary: Row, capital: int) -> Row:
    days = summary["daily"]
    returns: dict[str, list[float]] = {}
    drawdowns: dict[str, list[float]] = {}
    contributions: dict[str, list[float]] = {}
    monthly: dict[str, float] = {}
    total = []
    for i, d in enumerate(days):
        previous = days[i - 1]["equity"] if i else capital
        monthly.setdefault(d["day"][:7], previous)
        if previous > 0:
            total.append(d["change"])
    risk = {}
    variance = 0.0
    if len(total) == len(days) and total:
        avg = mean(total)
        variance = fsum((x - avg) ** 2 for x in total)
    for code, state in states.items():
        prior = state["capital"]
        nav = peak = 1.0
        flows = 0.0
        returns[code] = []
        drawdowns[code] = []
        contributions[code] = []
        for i, r in enumerate(state["days"]):
            v = r["equity"]
            flow = r.get("flow", 0)
            prior += flow
            flows += flow
            if flows:
                r["net_transfers"] = money(flows)
            if prior > 0:
                returns[code].append(v / prior - 1)
                nav *= v / prior
                peak = max(peak, nav)
            drawdowns[code].append(nav / peak - 1)
            base = days[i - 1]["equity"] if i else capital
            if base > 0:
                contributions[code].append((v - prior) / base)
            prior = v
        risk[code] = (
            fsum((x - avg) * y for x, y in zip(total, contributions[code], strict=True)) / variance
            if variance
            else None
        )
    pairs = []
    for a, b in combinations(states, 2):
        pairs.append(
            dict(
                a=a,
                b=b,
                returns=corr(returns[a], returns[b])
                if len(returns[a]) == len(returns[b]) == len(days)
                else None,
                drawdowns=corr(drawdowns[a], drawdowns[b]),
            )
        )
    ends = {d["day"][:7]: d["equity"] for d in days}
    return dict(
        risk=risk,
        pairs=pairs,
        monthly={k: ends[k] / v - 1 if v > 0 else None for k, v in monthly.items()},
    )


def filter_report(states: dict[str, Row]) -> Row:
    before: set[tuple[str, str]] = set()
    after = set()
    cuts = 0
    count = 0
    for state in states.values():
        for d in state["days"]:
            audit = d.get("filter")
            if not audit:
                continue
            raw = {r["symbol"]: r["weight"] for r in audit["before"]}
            before.update((d["day"], s) for s in raw)
            count += len(raw) - len(audit["after"])
            for r in audit["after"]:
                after.add((d["day"], r["symbol"]))
                cuts += int(r["weight"] < raw[r["symbol"]] - 1e-10)
    return dict(before=len(before), after=len(after), removed=count, reduced=cuts)
