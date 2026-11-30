"""按独立来源缓存 WealthQuant 宏观行情，单源故障保留可用数据。"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from xml.etree.ElementTree import ParseError

from pydantic import TypeAdapter
from wealth_quant.features.global_macro import (
    CurveMarket,
    MacroSeries,
    SovereignCurve,
    TreasuryContract,
    curve_comparison,
    macro_points,
    same_day_spread,
    tenor_series,
    treasury_structure,
)
from wealth_quant.providers.global_macro import (
    GlobalQuote,
    read_ecb_balance,
    read_ecb_fx,
    read_ecb_policy_rate,
    read_fed_balance,
    read_global_quotes,
    read_ny_fed_rates,
    read_sovereign_curve,
)
from wealth_quant.providers.macro_energy import read_oil_history
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.treasury_futures import read_treasury_contracts

from app.core.time import now_china
from app.infrastructure.managed_data import standard_data_admission
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_monitor import _enabled_source
from app.schemas.global_macro import (
    GlobalMacroIssueRead,
    GlobalMacroRead,
    GlobalMacroSection,
    GlobalQuoteRead,
    MacroSeriesRead,
    SovereignCurveRead,
    TreasuryStructureRead,
)

_QUOTE = TypeAdapter(tuple[GlobalQuote, ...])
_SERIES = TypeAdapter(tuple[MacroSeries, ...])
_CURVE = TypeAdapter(SovereignCurve)
_FUTURES = TypeAdapter(tuple[date, tuple[TreasuryContract, ...]])
_COOLDOWN = TypeAdapter(bool)
_LAST_GOOD_TTL = 86_400 * 7


def _cached[T](
    item_code: str,
    variant: str,
    label: str,
    schema: TypeAdapter[T],
    read: Callable[[], T | None],
    valid: Callable[[T], bool],
    ttl: int,
) -> tuple[T | None, GlobalMacroIssueRead | None]:
    admission = standard_data_admission(item_code)
    if admission is None:
        return None, GlobalMacroIssueRead(source=label, status="unconfigured")
    key = f"wealth-os:global-macro:v2:{admission.cache_key}:{variant}"
    fresh_key = f"{key}:fresh"
    failure_key = f"{key}:retry"
    if (fresh := _read_cache(fresh_key, schema)) is not None:
        return fresh, None
    with refresh_lock(key, wait=2) as acquired:
        if (fresh := _read_cache(fresh_key, schema)) is not None:
            return fresh, None
        if acquired and not _read_cache(failure_key, _COOLDOWN):
            try:
                value = read()
                if value is not None and valid(value):
                    content = schema.dump_json(value)
                    _write_cache(key, content, _LAST_GOOD_TTL)
                    _write_cache(fresh_key, content, ttl)
                    return value, None
            except (
                OSError,
                ValueError,
                TypeError,
                AttributeError,
                KeyError,
                ParseError,
                TushareProviderError,
            ):
                # 公共源错误独立降级，避免一个市场阻断整页。
                pass
            _write_cache(failure_key, b"true", 90)
    fallback = _read_cache(key, schema)
    return fallback, GlobalMacroIssueRead(
        source=label, status="delayed" if fallback is not None else "unavailable"
    )


def _series(
    item_code: str,
    label: str,
    read: Callable[[], tuple[MacroSeries, ...]],
    ttl: int = 3600,
    *,
    variant: str = "series",
) -> tuple[tuple[MacroSeries, ...] | None, GlobalMacroIssueRead | None]:
    return _cached(
        item_code, variant, label, _SERIES, read, lambda rows: any(row.points for row in rows), ttl
    )


def _quotes() -> tuple[tuple[GlobalQuote, ...] | None, GlobalMacroIssueRead | None]:
    return _cached(
        "global_market_quotes",
        "latest",
        "新浪财经公开行情",
        _QUOTE,
        read_global_quotes,
        lambda rows: any(row.price is not None for row in rows),
        50,
    )


def _curve(
    market: CurveMarket, end: date
) -> tuple[SovereignCurve | None, GlobalMacroIssueRead | None]:
    item_code, label = {
        "CN": ("cn_sovereign_curve", "财政部／中债"),
        "US": ("us_nominal_curve", "美国财政部"),
        "US_REAL": ("us_real_curve", "美国财政部实际收益率"),
        "JP": ("jp_sovereign_curve", "日本财务省"),
    }[market]
    return _cached(
        item_code,
        "latest",
        label,
        _CURVE,
        lambda: read_sovereign_curve(market, end),
        lambda curve: bool(curve.frames),
        1800,
    )


def _futures() -> tuple[
    tuple[date, tuple[TreasuryContract, ...]] | None, GlobalMacroIssueRead | None
]:
    source = _enabled_source()
    if source is None:
        return None, GlobalMacroIssueRead(source="TuShare 国债期货", status="unconfigured")
    end = market_data_cutoff()
    return _cached(
        "cn_treasury_futures_observations",
        source.key,
        "TuShare 国债期货",
        _FUTURES,
        lambda: read_treasury_contracts(source.provider(), end),
        lambda result: bool(result[1]),
        600,
    )


def _curve_series(curves: dict[CurveMarket, SovereignCurve]) -> list[MacroSeries]:
    result = []
    for market, curve in curves.items():
        long, short = tenor_series(curve, 120), tenor_series(curve, 24)
        if long:
            result.append(
                MacroSeries(
                    f"{market}10Y",
                    f"{curve.name} 10 年期",
                    "%",
                    "日频",
                    curve.source,
                    curve.source_url,
                    macro_points(long),
                )
            )
        if spread := same_day_spread(long, short):
            result.append(
                MacroSeries(
                    f"{market}10Y2Y",
                    f"{curve.name} 10Y−2Y",
                    "bp",
                    "日频",
                    curve.source,
                    curve.source_url,
                    macro_points(spread),
                )
            )
    if (us := curves.get("US")) and (cn := curves.get("CN")):
        spread = same_day_spread(tenor_series(cn, 120), tenor_series(us, 120))
        result.append(
            MacroSeries(
                "CN-US10Y",
                "中美 10 年期利差",
                "bp",
                "日频",
                "中债／美国财政部",
                cn.source_url,
                macro_points(spread),
            )
        )
    if (us := curves.get("US")) and (real := curves.get("US_REAL")):
        spread = same_day_spread(tenor_series(us, 120), tenor_series(real, 120))
        result.append(
            MacroSeries(
                "US10YBE",
                "美债 10 年期盈亏平衡通胀率",
                "bp",
                "日频",
                us.source,
                us.source_url,
                macro_points(spread),
            )
        )
    return result


def read_global_macro(section: GlobalMacroSection) -> GlobalMacroRead:
    end = now_china().date()
    issues: list[GlobalMacroIssueRead] = []
    with ThreadPoolExecutor(max_workers=5) as pool:

        def accept[T](result: tuple[T | None, GlobalMacroIssueRead | None]) -> T | None:
            data, issue = result
            if issue is not None:
                issues.append(issue)
            return data

        quotes: tuple[GlobalQuote, ...] = ()
        curve_map: dict[CurveMarket, SovereignCurve] = {}
        history: list[MacroSeries] = []
        structure = None

        if section == "assets":
            exchange = pool.submit(
                _series, "ecb_reference_fx", "欧洲央行参考汇率", lambda: read_ecb_fx(end)
            )
            bonds = pool.submit(_curve, "US", end)
            wti = pool.submit(
                _series,
                "eia_oil_spot",
                "EIA WTI 现货",
                lambda: (read_oil_history("RWTC", end),),
                variant="RWTC",
            )
            brent = pool.submit(
                _series,
                "eia_oil_spot",
                "EIA 布伦特现货",
                lambda: (read_oil_history("RBRTE", end),),
                variant="RBRTE",
            )
            quotes = accept(_quotes()) or ()
            history.extend(accept(exchange.result()) or ())
            if curve := accept(bonds.result()):
                history.extend(_curve_series({"US": curve})[:1])
            history.extend(accept(wti.result()) or ())
            history.extend(accept(brent.result()) or ())
        elif section == "rates":
            markets: tuple[CurveMarket, ...] = ("US", "CN", "JP", "US_REAL")
            curves = {market: pool.submit(_curve, market, end) for market in markets}
            us_rates = pool.submit(
                _series, "ny_fed_reference_rates", "纽约联储", lambda: read_ny_fed_rates(end)
            )
            eu_rates = pool.submit(
                _series,
                "ecb_policy_rates",
                "欧洲央行政策利率",
                lambda: (read_ecb_policy_rate(end),),
            )
            for market in markets:
                if curve := accept(curves[market].result()):
                    curve_map[market] = curve
            history.extend(accept(us_rates.result()) or ())
            history.extend(accept(eu_rates.result()) or ())
            history.extend(_curve_series(curve_map))
        elif section == "futures":
            cash = pool.submit(_curve, "CN", end)
            entries = accept(_futures())
            if china := accept(cash.result()):
                curve_map["CN"] = china
            if entries:
                structure = treasury_structure(*entries, china)
        else:
            euro = pool.submit(
                _series,
                "ecb_balance_sheet",
                "欧洲央行资产负债表",
                lambda: (read_ecb_balance(end),),
                7200,
            )
            history.extend(
                accept(
                    _series(
                        "fed_balance_sheet",
                        "美联储 H.4.1",
                        lambda: read_fed_balance(end),
                        7200,
                    )
                )
                or ()
            )
            history.extend(accept(euro.result()) or ())

    has_data = bool(quotes or curve_map or structure or any(row.points for row in history))
    return GlobalMacroRead(
        section=section,
        status=("partial" if issues else "ok") if has_data else "unavailable",
        quotes=[GlobalQuoteRead.model_validate(row) for row in quotes],
        series=[MacroSeriesRead.model_validate(row) for row in history],
        curves=[
            SovereignCurveRead.model_validate(replace(curve, frames=curve_comparison(curve.frames)))
            for curve in curve_map.values()
        ],
        treasury=TreasuryStructureRead.model_validate(structure) if structure else None,
        issues=issues,
    )
