"""冻结因子展示允许的候选集、输出区间和预热预算。"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

ObservationProfile = Literal["history", "cross_section"]


@dataclass(frozen=True, slots=True)
class ObservationLimits:
    max_days: int
    max_symbols: int
    preparation_days: int
    raw_slices: int
    partitions: int

    @property
    def price_rows(self) -> int:
        """按日历天保守限制最坏物理输入量，覆盖预热。"""
        return self.preparation_days * self.max_symbols


_LIMITS = {
    None: ObservationLimits(31, 2, 124, 12, 4),
    "history": ObservationLimits(366, 1, 490, 18, 18),
    "cross_section": ObservationLimits(1, 20, 124, 120, 120),
}


def observation_limits(profile: ObservationProfile | None) -> ObservationLimits:
    try:
        return _LIMITS[profile]
    except KeyError as error:
        raise ValueError("请选择已准入的固定历史或单日截面读取范围。") from error


def validate_observation_scope(
    symbols: tuple[str, ...],
    start: date,
    end: date,
    profile: ObservationProfile | None,
    *,
    allow_beijing: bool = False,
) -> None:
    """核对闭市日历范围。旧配置仍限制在一个自然月。"""
    limit = observation_limits(profile)
    venues = "SH|SZ|BJ" if allow_beijing and profile is None else "SH|SZ"
    if (
        not 1 <= len(symbols) <= limit.max_symbols
        or len(set(symbols)) != len(symbols)
        or any(not re.fullmatch(rf"\d{{6}}\.({venues})", symbol) for symbol in symbols)
    ):
        raise ValueError(f"请选择 1 至 {limit.max_symbols} 个不同的合格证券代码。")
    if (
        type(start) is not date
        or type(end) is not date
        or not 0 < (end - start).days <= limit.max_days
        or end > date.today()
    ):
        raise ValueError(f"输入须为已结束、左闭右开的区间，至多 {limit.max_days} 天。")
    last = end - timedelta(days=1)
    if profile is None and (start.year, start.month) != (last.year, last.month):
        raise ValueError("旧输入范围须为已结束、左闭右开的单月区间，至多 31 天。")
