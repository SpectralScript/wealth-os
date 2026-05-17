from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.datahub.providers.common import NormalizedDailyBar


@dataclass(frozen=True)
class DataQualityFinding:
    dataset: str
    check_code: str
    severity: str
    market: str | None
    symbol: str | None
    issue_date: date | None
    message: str
    evidence: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DailyBarQualityContext:
    expected_trade_dates_by_symbol: dict[str, list[date]]
    previous_volume_by_symbol: dict[str, int]
    previous_close_by_symbol: dict[str, Decimal]
    price_limit_pct_by_symbol: dict[str, Decimal]
    suspended_symbols_by_date: dict[date, set[str]]
    previous_adj_factor_by_symbol: dict[str, Decimal]
    adj_factor_by_symbol: dict[str, Decimal]
    cross_provider_close_by_symbol_date: dict[tuple[str, date], dict[str, Decimal]]
    freshness_date: date | None = None


def validate_daily_bars(
    bars: list[NormalizedDailyBar],
    context: DailyBarQualityContext,
) -> list[DataQualityFinding]:
    findings: list[DataQualityFinding] = []
    bars_by_key = {(bar.symbol, bar.trade_date): bar for bar in bars}
    key_counts = Counter((bar.symbol, bar.trade_date) for bar in bars)
    bars_by_symbol: dict[str, list[NormalizedDailyBar]] = defaultdict(list)
    for bar in bars:
        bars_by_symbol[bar.symbol].append(bar)
        findings.extend(validate_single_bar(bar, context))

    for (symbol, trade_date), count in key_counts.items():
        if count > 1:
            bar = bars_by_key[(symbol, trade_date)]
            findings.append(
                build_finding(
                    "DUPLICATE_BAR",
                    bar,
                    "同一证券同一交易日存在重复日 K。",
                    {"duplicate_count": count},
                )
            )

    for symbol, expected_dates in context.expected_trade_dates_by_symbol.items():
        actual_dates = {bar.trade_date for bar in bars_by_symbol.get(symbol, [])}
        for expected_date in expected_dates:
            if expected_date in actual_dates:
                continue
            findings.append(
                DataQualityFinding(
                    dataset="cn_a_daily_bars",
                    check_code="MISSING_TRADE_DATE",
                    severity="error",
                    market="CN_A",
                    symbol=symbol,
                    issue_date=expected_date,
                    message="缺少预期开市日行情。",
                    evidence={"expected_trade_date": expected_date.isoformat()},
                )
            )

    if context.freshness_date is not None:
        for symbol, expected_dates in context.expected_trade_dates_by_symbol.items():
            due_dates = [day for day in expected_dates if day <= context.freshness_date]
            if not due_dates:
                continue
            latest_expected = max(due_dates)
            latest_actual = max(
                (bar.trade_date for bar in bars_by_symbol.get(symbol, [])),
                default=None,
            )
            if latest_actual is not None and latest_actual < latest_expected:
                findings.append(
                    DataQualityFinding(
                        dataset="cn_a_daily_bars",
                        check_code="STALE_DATA",
                        severity="warning",
                        market="CN_A",
                        symbol=symbol,
                        issue_date=latest_expected,
                        message="最新日 K 早于预期交易日。",
                        evidence={
                            "latest_actual": latest_actual.isoformat(),
                            "latest_expected": latest_expected.isoformat(),
                        },
                    )
                )

    return findings


def validate_single_bar(
    bar: NormalizedDailyBar,
    context: DailyBarQualityContext,
) -> list[DataQualityFinding]:
    findings = []
    if not (bar.low <= bar.open <= bar.high and bar.low <= bar.close <= bar.high):
        findings.append(
            build_finding(
                "OHLC_VALID",
                bar,
                "OHLC 价格关系非法。",
                {
                    "open": str(bar.open),
                    "high": str(bar.high),
                    "low": str(bar.low),
                    "close": str(bar.close),
                },
            )
        )

    previous_volume = context.previous_volume_by_symbol.get(bar.symbol)
    if previous_volume is not None and previous_volume > 0:
        volume_ratio = Decimal(bar.volume) / Decimal(previous_volume)
        if volume_ratio >= Decimal("20") or volume_ratio <= Decimal("0.05"):
            findings.append(
                build_finding(
                    "VOLUME_AMOUNT_ANOMALY",
                    bar,
                    "成交量相对前值异常。",
                    {
                        "volume": bar.volume,
                        "previous_volume": previous_volume,
                        "ratio": str(volume_ratio),
                    },
                    severity="warning",
                )
            )

    previous_close = context.previous_close_by_symbol.get(bar.symbol)
    price_limit_pct = context.price_limit_pct_by_symbol.get(bar.symbol)
    if previous_close is not None and previous_close > 0 and price_limit_pct is not None:
        max_close = previous_close * (Decimal("1") + price_limit_pct)
        min_close = previous_close * (Decimal("1") - price_limit_pct)
        if bar.close > max_close or bar.close < min_close:
            findings.append(
                build_finding(
                    "PRICE_LIMIT_BREACH",
                    bar,
                    "收盘价超过涨跌停约束。",
                    {
                        "previous_close": str(previous_close),
                        "close": str(bar.close),
                        "limit_pct": str(price_limit_pct),
                    },
                )
            )

    if bar.symbol in context.suspended_symbols_by_date.get(bar.trade_date, set()):
        findings.append(
            build_finding(
                "SUSPENSION_MISMATCH",
                bar,
                "停牌证券存在日 K 数据。",
                {"suspended": True},
            )
        )

    previous_adj_factor = context.previous_adj_factor_by_symbol.get(bar.symbol)
    adj_factor = context.adj_factor_by_symbol.get(bar.symbol)
    if previous_adj_factor is not None and previous_adj_factor > 0 and adj_factor is not None:
        factor_ratio = adj_factor / previous_adj_factor
        if factor_ratio >= Decimal("1.2") or factor_ratio <= Decimal("0.8"):
            findings.append(
                build_finding(
                    "ADJ_FACTOR_JUMP",
                    bar,
                    "复权因子相对前值跳变过大。",
                    {
                        "previous_adj_factor": str(previous_adj_factor),
                        "adj_factor": str(adj_factor),
                        "ratio": str(factor_ratio),
                    },
                    severity="warning",
                )
            )

    provider_closes = context.cross_provider_close_by_symbol_date.get((bar.symbol, bar.trade_date))
    if provider_closes:
        for provider_code, provider_close in provider_closes.items():
            if bar.close == 0:
                continue
            diff_pct = abs(provider_close - bar.close) / bar.close
            if diff_pct >= Decimal("0.01"):
                findings.append(
                    build_finding(
                        "CROSS_PROVIDER_PRICE_DIFF",
                        bar,
                        "跨数据源收盘价差异超过阈值。",
                        {
                            "other_provider": provider_code,
                            "other_close": str(provider_close),
                            "close": str(bar.close),
                            "diff_pct": str(diff_pct),
                        },
                        severity="warning",
                    )
                )

    return findings


def build_finding(
    check_code: str,
    bar: NormalizedDailyBar,
    message: str,
    evidence: dict[str, object],
    *,
    severity: str = "error",
) -> DataQualityFinding:
    return DataQualityFinding(
        dataset="cn_a_daily_bars",
        check_code=check_code,
        severity=severity,
        market=bar.market,
        symbol=bar.symbol,
        issue_date=bar.trade_date,
        message=message,
        evidence=evidence,
    )
