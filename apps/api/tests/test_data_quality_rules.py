from datetime import date
from decimal import Decimal


def build_bar(
    *,
    symbol: str = "600000.SH",
    trade_date: date = date(2026, 5, 14),
    open_price: str = "10.00",
    high: str = "10.60",
    low: str = "9.90",
    close: str = "10.50",
    volume: int = 1_200_000,
    amount: str = "12345678.90",
    provider: str = "tushare",
):
    from app.datahub.providers.tushare_provider import NormalizedDailyBar

    return NormalizedDailyBar(
        market="CN_A",
        symbol=symbol,
        trade_date=trade_date,
        open=Decimal(open_price),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=volume,
        amount=Decimal(amount),
        lineage={"provider": provider},
    )


def test_daily_bar_quality_rules_report_required_issue_codes() -> None:
    from app.datahub.validators.daily_bars import DailyBarQualityContext, validate_daily_bars

    primary_bar = build_bar(high="9.80", low="10.20", volume=50_000_000)
    duplicate_bar = build_bar(close="10.51")
    stale_bar = build_bar(symbol="000001.SZ", trade_date=date(2026, 5, 13))
    provider_bar = build_bar(provider="akshare", close="11.80")

    context = DailyBarQualityContext(
        expected_trade_dates_by_symbol={
            "600000.SH": [date(2026, 5, 14), date(2026, 5, 15)],
            "000001.SZ": [date(2026, 5, 14)],
        },
        previous_volume_by_symbol={"600000.SH": 1_000_000},
        previous_close_by_symbol={"600000.SH": Decimal("10.00")},
        price_limit_pct_by_symbol={"600000.SH": Decimal("0.10")},
        suspended_symbols_by_date={date(2026, 5, 14): {"600000.SH"}},
        previous_adj_factor_by_symbol={"600000.SH": Decimal("1.0000")},
        adj_factor_by_symbol={"600000.SH": Decimal("1.5000")},
        cross_provider_close_by_symbol_date={
            ("600000.SH", date(2026, 5, 14)): {"akshare": Decimal("11.80")}
        },
        freshness_date=date(2026, 5, 15),
    )

    findings = validate_daily_bars([primary_bar, duplicate_bar, stale_bar, provider_bar], context)

    assert {finding.check_code for finding in findings} == {
        "OHLC_VALID",
        "MISSING_TRADE_DATE",
        "DUPLICATE_BAR",
        "VOLUME_AMOUNT_ANOMALY",
        "PRICE_LIMIT_BREACH",
        "SUSPENSION_MISMATCH",
        "ADJ_FACTOR_JUMP",
        "CROSS_PROVIDER_PRICE_DIFF",
        "STALE_DATA",
    }
    assert all(finding.dataset == "cn_a_daily_bars" for finding in findings)


def test_daily_bar_quality_rules_return_no_findings_for_clean_data() -> None:
    from app.datahub.validators.daily_bars import DailyBarQualityContext, validate_daily_bars

    bar = build_bar()
    context = DailyBarQualityContext(
        expected_trade_dates_by_symbol={"600000.SH": [date(2026, 5, 14)]},
        previous_volume_by_symbol={"600000.SH": 1_100_000},
        previous_close_by_symbol={"600000.SH": Decimal("10.30")},
        price_limit_pct_by_symbol={"600000.SH": Decimal("0.10")},
        suspended_symbols_by_date={},
        previous_adj_factor_by_symbol={"600000.SH": Decimal("1.0000")},
        adj_factor_by_symbol={"600000.SH": Decimal("1.0100")},
        cross_provider_close_by_symbol_date={},
        freshness_date=date(2026, 5, 14),
    )

    assert validate_daily_bars([bar], context) == []
