import asyncio
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "datahub" / "akshare"


class FakeDataFrame:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows

    def to_dict(self, orient: str) -> list[dict[str, object]]:
        assert orient == "records"
        return self.rows


def test_akshare_provider_normalizes_supplemental_daily_bars() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    payload = json.loads((FIXTURE_ROOT / "daily.json").read_text(encoding="utf-8"))
    provider = AKShareProvider()

    bars = provider.normalize_daily_bars(
        payload,
        exchange_by_symbol={"600000": "SH", "000001": "SZ"},
    )

    assert provider.provider_code == "akshare"
    assert provider.provider_type == "supplemental"
    assert bars[0].market == "CN_A"
    assert bars[0].symbol == "600000.SH"
    assert bars[0].trade_date == date(2026, 5, 14)
    assert bars[0].open == Decimal("10.01")
    assert bars[0].close == Decimal("10.49")
    assert bars[0].volume == 1_195_000
    assert bars[0].lineage["provider"] == "akshare"
    assert bars[0].lineage["fallback_allowed"] is False


def test_akshare_provider_marks_health_as_supplemental() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    class FakeAKShareClient:
        captured_call: dict[str, str] | None = None

        def tool_trade_date_hist_sina(self) -> FakeDataFrame:
            self.captured_call = {"api": "tool_trade_date_hist_sina"}
            return FakeDataFrame([{"trade_date": "2026-05-21"}])

    client = FakeAKShareClient()

    health = asyncio.run(AKShareProvider(client=client).health_check())

    assert health.provider_code == "akshare"
    assert health.status == "OK"
    assert client.captured_call == {"api": "tool_trade_date_hist_sina"}
    assert health.details["provider_type"] == "supplemental"
    assert health.details["overwrite_policy"] == "requires_explicit_fallback"
    assert health.details["sample_count"] == 1
    assert health.details["probe_api"] == "tool_trade_date_hist_sina"
    assert health.details["suggested_action"] == "适合作为公开补充源、校验源和轻量研究源。"


def test_akshare_provider_health_check_uses_lightweight_probe_when_daily_bar_channel_breaks() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    class PartiallyAvailableAKShareClient:
        def tool_trade_date_hist_sina(self) -> FakeDataFrame:
            return FakeDataFrame([{"trade_date": "2026-05-21"}])

        def stock_zh_a_hist(
            self,
            *,
            symbol: str,
            period: str,
            start_date: str,
            end_date: str,
            adjust: str,
        ) -> FakeDataFrame:
            raise ConnectionError("Remote end closed connection without response")

    health = asyncio.run(AKShareProvider(client=PartiallyAvailableAKShareClient()).health_check())

    assert health.status == "OK"
    assert "Remote end closed connection" not in health.message
    assert health.details["probe_api"] == "tool_trade_date_hist_sina"


def test_akshare_provider_health_check_reports_probe_failure_action() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    class FailingAKShareClient:
        def tool_trade_date_hist_sina(self) -> FakeDataFrame:
            raise RuntimeError("network down")

    health = asyncio.run(AKShareProvider(client=FailingAKShareClient()).health_check())

    assert health.status == "FAILED"
    assert health.details["failure_kind"] == "provider_probe_failed"
    assert health.details["suggested_action"] == "请稍后重试，或改用 TuShare Pro 主源完成同步。"


def test_akshare_provider_bypasses_proxy_for_public_probe_hosts(monkeypatch) -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "localhost")
    monkeypatch.delenv("no_proxy", raising=False)
    observed_no_proxy: str | None = None
    observed_lower_no_proxy: str | None = None

    class FakeAKShareClient:
        def tool_trade_date_hist_sina(self) -> FakeDataFrame:
            nonlocal observed_no_proxy, observed_lower_no_proxy
            observed_no_proxy = os.environ.get("NO_PROXY")
            observed_lower_no_proxy = os.environ.get("no_proxy")
            return FakeDataFrame([{"trade_date": "2026-05-21"}])

    health = asyncio.run(AKShareProvider(client=FakeAKShareClient()).health_check())

    assert health.status == "OK"
    assert observed_no_proxy is not None
    assert "localhost" in observed_no_proxy
    assert "push2his.eastmoney.com" in observed_no_proxy
    assert ".eastmoney.com" in observed_no_proxy
    assert observed_lower_no_proxy == observed_no_proxy
    assert os.environ["NO_PROXY"] == "localhost"
    assert "no_proxy" not in os.environ


def test_akshare_provider_accepts_dataframe_like_payloads() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    class FakeAKShareClient:
        def stock_info_a_code_name(self) -> FakeDataFrame:
            return FakeDataFrame([{"code": "600000", "name": "浦发银行"}])

        def stock_zh_a_hist(
            self,
            *,
            symbol: str,
            period: str,
            start_date: str,
            end_date: str,
            adjust: str,
        ) -> FakeDataFrame:
            return FakeDataFrame(
                [
                    {
                        "日期": "2026-05-14",
                        "股票代码": symbol,
                        "开盘": "10.01",
                        "最高": "10.50",
                        "最低": "9.98",
                        "收盘": "10.49",
                        "成交量": "1195000",
                        "成交额": "12550000.12",
                    }
                ]
            )

    provider = AKShareProvider(client=FakeAKShareClient())

    instruments = asyncio.run(provider.fetch_instruments())
    bars = asyncio.run(
        provider.fetch_daily_bars(
            symbols=["600000.SH"],
            start=date(2026, 5, 14),
            end=date(2026, 5, 14),
        )
    )

    assert instruments[0].symbol == "600000.SH"
    assert instruments[0].name == "浦发银行"
    assert bars[0].symbol == "600000.SH"
    assert bars[0].close == Decimal("10.49")


def test_akshare_provider_fetches_daily_bars_through_injected_client() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    payload = json.loads((FIXTURE_ROOT / "daily.json").read_text(encoding="utf-8"))
    captured_calls: list[dict[str, str]] = []

    class FakeAKShareClient:
        def stock_zh_a_hist(
            self,
            *,
            symbol: str,
            period: str,
            start_date: str,
            end_date: str,
            adjust: str,
        ) -> list[dict[str, object]]:
            captured_calls.append(
                {
                    "symbol": symbol,
                    "period": period,
                    "start_date": start_date,
                    "end_date": end_date,
                    "adjust": adjust,
                }
            )
            return payload

    provider = AKShareProvider(client=FakeAKShareClient())

    bars = asyncio.run(
        provider.fetch_daily_bars(
            symbols=["600000.SH"],
            start=date(2026, 5, 14),
            end=date(2026, 5, 15),
            exchange_by_symbol={"600000": "SH"},
        )
    )

    assert captured_calls == [
        {
            "symbol": "600000",
            "period": "daily",
            "start_date": "20260514",
            "end_date": "20260515",
            "adjust": "",
        }
    ]
    assert bars[0].symbol == "600000.SH"
    assert bars[0].lineage["client"] == "akshare"


def test_akshare_provider_supports_core_ashare_datasets_through_injected_client() -> None:
    from app.datahub.providers.akshare_provider import AKShareProvider

    captured_calls: list[str] = []

    class FakeAKShareClient:
        def stock_info_a_code_name(self) -> list[dict[str, object]]:
            captured_calls.append("stock_info_a_code_name")
            return [{"code": "600000", "name": "浦发银行"}]

        def tool_trade_date_hist_sina(self) -> list[dict[str, object]]:
            captured_calls.append("tool_trade_date_hist_sina")
            return [{"trade_date": "2026-05-14"}, {"trade_date": "2026-05-15"}]

        def stock_zh_a_daily(
            self,
            *,
            symbol: str,
            start_date: str,
            end_date: str,
            adjust: str,
        ) -> list[dict[str, object]]:
            captured_calls.append(f"stock_zh_a_daily:{adjust}")
            return FakeDataFrame(
                [
                    {
                        "date": "2026-05-14",
                        "qfq_factor": "1.2345",
                    }
                ]
            )

        def stock_financial_analysis_indicator(self, symbol: str) -> list[dict[str, object]]:
            captured_calls.append("stock_financial_analysis_indicator")
            return [
                {
                    "股票代码": symbol,
                    "报告期": "2026-03-31",
                    "公告日期": "2026-04-30",
                    "摊薄每股收益": "0.42",
                    "每股净资产": "12.34",
                    "净资产收益率": "3.21",
                    "总资产报酬率": "2.10",
                    "销售毛利率": "35.10",
                    "销售净利率": "18.20",
                    "资产负债率": "64.50",
                }
            ]

    provider = AKShareProvider(client=FakeAKShareClient())

    instruments = asyncio.run(provider.fetch_instruments())
    calendars = asyncio.run(
        provider.fetch_trade_calendar(start=date(2026, 5, 14), end=date(2026, 5, 15))
    )
    factors = asyncio.run(
        provider.fetch_adj_factors(
            symbols=["600000.SH"],
            start=date(2026, 5, 14),
            end=date(2026, 5, 15),
        )
    )
    finance = asyncio.run(provider.fetch_finance_basic(symbols=["600000.SH"]))

    assert captured_calls == [
        "stock_info_a_code_name",
        "tool_trade_date_hist_sina",
        "stock_zh_a_daily:qfq-factor",
        "stock_financial_analysis_indicator",
    ]
    assert provider.supported_datasets == {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }
    assert instruments[0].symbol == "600000.SH"
    assert instruments[0].name == "浦发银行"
    assert instruments[0].lineage["client"] == "akshare"
    assert calendars[0].trade_date == date(2026, 5, 14)
    assert factors[0].adj_factor == Decimal("1.2345")
    assert finance[0].eps == Decimal("0.42")
