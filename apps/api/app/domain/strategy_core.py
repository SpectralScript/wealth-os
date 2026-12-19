"""当前可运行策略的唯一分组。研究别名和退役版本不得用于新建实盘。"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from enum import StrEnum
from types import MappingProxyType

from app.domain import ddr_auction, ddr_core, dividend_manual
from app.domain.resonance import BENCHMARKS, CANDIDATES
from app.domain.strategy_kernel import IDENTITIES, FeedError, Row, ddr_dynamic
from app.domain.strategy_release import FORMAL_NAMES, PUBLISHED_CODES


class Family(StrEnum):
    RESONANCE = "resonance"
    DIVIDEND = "dividend"
    ORIGINAL = "DDR-R1"
    WEEKLY = "DDR-A1"

    @property
    def is_ddr(self) -> bool:
        return self in (Family.ORIGINAL, Family.WEEKLY)

    @property
    def requires_preopen(self) -> bool:
        return self.is_ddr or self is Family.DIVIDEND


def bind_families[T](handlers: Mapping[Family, T]) -> Mapping[Family, T]:
    """各运行环境独立装配，新增系列时禁止静默沿用其他系列的实现。"""
    snapshot = dict(handlers)
    if set(snapshot) != set(Family) or any(
        not isinstance(key, Family) or not callable(handler) for key, handler in snapshot.items()
    ):
        raise ValueError(f"策略系列适配器登记不完整或无效：{list(snapshot)}")
    return MappingProxyType(snapshot)


def account_family(code: str) -> Family:
    """只识别历史计算类型。任何账号操作仍须单独检查发布范围。"""
    if code in dividend_manual.ALL_NAMES:
        return Family.DIVIDEND
    if code in BENCHMARKS or code in CANDIDATES:
        return Family.RESONANCE
    if code in ddr_auction.NAMES:
        return Family.WEEKLY
    if code in ddr_core.ORIGINAL:
        return Family.ORIGINAL
    raise FeedError(f"无法识别历史策略：{code}")


def _catalog() -> Mapping[str, Family]:
    result = {}
    for code in FORMAL_NAMES:
        if code not in IDENTITIES or code in dividend_manual.RETIRED:
            raise ValueError(f"无法上架未定义或退役的版本：{code}")
        result[code] = account_family(code)
    return MappingProxyType(result)


STRATEGIES = _catalog()


def published(code: str) -> bool:
    return code in STRATEGIES and code in PUBLISHED_CODES


def published_codes() -> tuple[str, ...]:
    return tuple(code for code in STRATEGIES if published(code))


def codes_for(family: Family) -> tuple[str, ...]:
    return tuple(code for code, item in STRATEGIES.items() if item is family)


def dynamic_risk(code: str) -> bool:
    return code in ddr_core.ORIGINAL and code.removesuffix("-R1") in ddr_dynamic.DYNAMIC


def _resonance_info(code: str) -> Row:
    if code in CANDIDATES:
        entry = CANDIDATES[code]
        _, stock, industry, *_ = BENCHMARKS[entry.source]
        return dict(code=code, name=entry.name, stock=stock, industry=industry)
    name, stock, industry, annual, drawdown, sharpe, stress = BENCHMARKS[code]
    return dict(
        code=code,
        name=name,
        stock=stock,
        industry=industry,
        annual=annual,
        drawdown=drawdown,
        sharpe=sharpe,
        stress=stress,
    )


def _dividend_info(code: str) -> Row:
    stock, industry = dividend_manual.allocation_limits(g4=code in dividend_manual.G4_VARIANTS)
    return dict(
        code=code,
        name=dividend_manual.PRIMARY[code],
        stock=stock,
        industry=industry,
    )


# 保留原有展示顺序，核验分片不依赖展示顺序。
DESCRIPTIONS: Mapping[Family, Callable[[str], Row]] = bind_families(
    {
        Family.RESONANCE: _resonance_info,
        Family.DIVIDEND: _dividend_info,
        Family.WEEKLY: lambda code: dict(
            code=code, name="周线竞价 A1 · " + ddr_auction.NAMES[code]
        ),
        Family.ORIGINAL: lambda code: dict(
            code=code, name="原版信号 R1 · " + ddr_core.ORIGINAL[code]
        ),
    }
)


def naming(code: str) -> Row:
    if code in CANDIDATES:
        candidate = CANDIDATES[code]
        identity = replace(
            IDENTITIES[candidate.source], internal_code=code, internal_name=candidate.name
        )
    else:
        identity = IDENTITIES[code]
    series, title = FORMAL_NAMES.get(code, (None, None)) if published(code) else (None, None)
    return dict(
        internal_code=identity.internal_code,
        internal_name=identity.internal_name,
        internal_series_name=identity.internal_series_name,
        formal_series_name=series,
        formal_name=title,
        name=f"{series} · {title}" if title else identity.internal_name,
    )


def directory(
    existing: Iterable[str], *, dividend: bool, ddr: bool, published_only: bool = False
) -> list[Row]:
    visible = {Family.RESONANCE}
    if published_only:
        families = {STRATEGIES[code] for code in published_codes()}
        if Family.RESONANCE not in families:
            visible.update(families)
    for code in existing:
        if code in dividend_manual.RETIRED:
            dividend = True
        elif code in STRATEGIES:
            visible.add(STRATEGIES[code])
    if dividend:
        visible.add(Family.DIVIDEND)
    if ddr or any(f.is_ddr for f in visible):
        visible.update(f for f in Family if f.is_ddr)
    return [
        describe(code) | naming(code)
        for family, describe in DESCRIPTIONS.items()
        if family in visible
        for code in codes_for(family)
        if not published_only or published(code)
    ]


def family_of(code: str) -> Family:
    try:
        return STRATEGIES[code]
    except KeyError as error:
        raise FeedError(f"未登记的运行策略：{code}") from error
