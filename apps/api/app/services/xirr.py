from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from math import exp, log1p

RATE_QUANT = Decimal("0.00000001")
SECONDS_PER_YEAR = 365 * 24 * 60 * 60
_MIN_LOG_RATE = -16.0
_MAX_LOG_RATE = 16.0
_SCAN_STEPS = 4096
_BISECTION_STEPS = 120


@dataclass(frozen=True)
class TimedCashFlow:
    occurred_at: datetime
    amount: Decimal


@dataclass(frozen=True)
class XirrSolution:
    rate: Decimal | None
    root_count: int


def solve_xirr(cash_flows: list[TimedCashFlow]) -> XirrSolution:
    """求解非等间隔现金流年化内部收益率，并拒绝多解结果。"""

    if len(cash_flows) < 2:
        return XirrSolution(rate=None, root_count=0)
    ordered = sorted(cash_flows, key=lambda item: item.occurred_at)
    if ordered[0].occurred_at >= ordered[-1].occurred_at:
        return XirrSolution(rate=None, root_count=0)
    if not any(item.amount < 0 for item in ordered) or not any(item.amount > 0 for item in ordered):
        return XirrSolution(rate=None, root_count=0)

    origin = ordered[0].occurred_at
    years = [(item.occurred_at - origin).total_seconds() / SECONDS_PER_YEAR for item in ordered]
    amounts = [float(item.amount) for item in ordered]
    scale = max(sum(abs(amount) for amount in amounts), 1.0)
    zero_tolerance = scale * 1e-12

    def npv(log_rate: float) -> float:
        total = 0.0
        for amount, year_fraction in zip(amounts, years, strict=True):
            exponent = max(min(-log_rate * year_fraction, 700.0), -700.0)
            total += amount * exp(exponent)
        return total

    brackets: list[tuple[float, float]] = []
    exact_roots: list[float] = []
    previous_log_rate = _MIN_LOG_RATE
    previous_value = npv(previous_log_rate)
    for index in range(1, _SCAN_STEPS + 1):
        current_log_rate = _MIN_LOG_RATE + ((_MAX_LOG_RATE - _MIN_LOG_RATE) * index / _SCAN_STEPS)
        current_value = npv(current_log_rate)
        if abs(previous_value) <= zero_tolerance:
            exact_roots.append(previous_log_rate)
        if previous_value * current_value < 0:
            brackets.append((previous_log_rate, current_log_rate))
        previous_log_rate = current_log_rate
        previous_value = current_value
    if abs(previous_value) <= zero_tolerance:
        exact_roots.append(previous_log_rate)

    roots = list(exact_roots)
    for lower, upper in brackets:
        lower_value = npv(lower)
        for _ in range(_BISECTION_STEPS):
            midpoint = (lower + upper) / 2
            midpoint_value = npv(midpoint)
            if abs(midpoint_value) <= zero_tolerance:
                lower = midpoint
                upper = midpoint
                break
            if lower_value * midpoint_value <= 0:
                upper = midpoint
            else:
                lower = midpoint
                lower_value = midpoint_value
        roots.append((lower + upper) / 2)

    unique_roots: list[float] = []
    for root in sorted(roots):
        if not unique_roots or abs(root - unique_roots[-1]) > 1e-7:
            unique_roots.append(root)
    if len(unique_roots) != 1:
        return XirrSolution(rate=None, root_count=len(unique_roots))

    rate = exp(unique_roots[0]) - 1.0
    return XirrSolution(
        rate=Decimal(str(rate)).quantize(RATE_QUANT),
        root_count=1,
    )


def xirr_npv(
    cash_flows: list[TimedCashFlow],
    *,
    rate: Decimal,
) -> Decimal:
    """用于测试和审计给定 XIRR 解的剩余净现值。"""

    if not cash_flows or rate <= Decimal("-1"):
        raise ValueError("现金流不能为空，且 XIRR 必须大于 -100%。")
    ordered = sorted(cash_flows, key=lambda item: item.occurred_at)
    origin = ordered[0].occurred_at
    log_rate = log1p(float(rate))
    total = 0.0
    for item in ordered:
        year_fraction = (item.occurred_at - origin).total_seconds() / SECONDS_PER_YEAR
        total += float(item.amount) * exp(-log_rate * year_fraction)
    return Decimal(str(total))
