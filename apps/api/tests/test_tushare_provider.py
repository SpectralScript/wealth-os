import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "datahub" / "tushare"


def load_payload(name: str) -> dict[str, object]:
    return json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))


def test_tushare_provider_normalizes_instruments_calendar_bars_and_adj_factors() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    provider = TushareProvider(token="test-token")

    instruments = provider.normalize_instruments(load_payload("stock_basic.json"))
    calendars = provider.normalize_trade_calendar(load_payload("trade_cal.json"), market="CN_A")
    bars = provider.normalize_daily_bars(load_payload("daily.json"))
    factors = provider.normalize_adj_factors(load_payload("adj_factor.json"))

    assert [instrument.symbol for instrument in instruments] == ["600000.SH", "000001.SZ"]
    assert instruments[0].market == "CN_A"
    assert instruments[0].exchange == "SSE"
    assert instruments[0].name == "浦发银行"
    assert instruments[0].listing_status == "listed"
    assert instruments[0].lineage["provider"] == "tushare"

    assert calendars[0].market == "CN_A"
    assert calendars[0].trade_date == date(2026, 5, 14)
    assert calendars[0].is_open is True
    assert calendars[1].is_open is False

    assert bars[0].market == "CN_A"
    assert bars[0].symbol == "600000.SH"
    assert bars[0].trade_date == date(2026, 5, 14)
    assert bars[0].close == Decimal("10.50")
    assert bars[0].volume == 1_200_000
    assert bars[0].amount == Decimal("12345678.90")

    assert factors[0].market == "CN_A"
    assert factors[0].symbol == "600000.SH"
    assert factors[0].adj_factor == Decimal("1.2345")
    assert factors[0].lineage["dataset"] == "cn_a_adj_factors"


def test_tushare_provider_normalizes_finance_basic() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    provider = TushareProvider(token="test-token")

    records = provider.normalize_finance_basic(load_payload("finance_basic.json"))

    assert records[0].market == "CN_A"
    assert records[0].symbol == "600000.SH"
    assert records[0].period_end == date(2026, 3, 31)
    assert records[0].announcement_date == date(2026, 4, 30)
    assert records[0].eps == Decimal("0.42")
    assert records[0].bps == Decimal("12.34")
    assert records[0].roe == Decimal("3.21")
    assert records[0].gross_profit_margin == Decimal("35.10")
    assert records[0].debt_to_assets == Decimal("64.50")
    assert records[0].lineage["dataset"] == "cn_a_finance_basic"


def test_tushare_provider_reports_missing_token_as_degraded_health() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    health = asyncio.run(TushareProvider(token=None).health_check())

    assert health.provider_code == "tushare"
    assert health.status == "DEGRADED"
    assert "token" in health.message.lower()
    assert health.details["provider_type"] == "primary"
    assert health.details["failure_kind"] == "missing_credentials"
    assert (
        health.details["suggested_action"]
        == "请在数据源管理中保存 TuShare Pro Token 后重新测试连接。"
    )


def test_tushare_provider_health_check_sends_daily_probe_request() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    class FakeProClient:
        def __init__(self) -> None:
            self.queries: list[tuple[str, dict[str, object]]] = []

        def query(self, api_name: str, **params: object) -> dict[str, object]:
            self.queries.append((api_name, params))
            return {
                "fields": ["ts_code", "trade_date", "close"],
                "items": [["000001.SZ", "20200102", 16.87]],
            }

    client = FakeProClient()
    health = asyncio.run(TushareProvider(token="test-token", pro_client=client).health_check())

    assert health.status == "OK"
    assert client.queries[0][0] == "daily"
    assert client.queries[0][1]["ts_code"] == "000001.SZ"
    assert client.queries[0][1]["start_date"] == "20200102"
    assert health.details["suggested_action"] == "可作为数据项主源或备用源。"


def test_tushare_provider_health_check_reports_probe_failure_action() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    class FailingProClient:
        def query(self, api_name: str, **params: object) -> dict[str, object]:
            raise RuntimeError("network down")

    health = asyncio.run(
        TushareProvider(token="test-token", pro_client=FailingProClient()).health_check()
    )

    assert health.status == "FAILED"
    assert health.details["failure_kind"] == "provider_probe_failed"
    assert (
        health.details["suggested_action"]
        == "请检查 TuShare Token、网络和上游服务状态后重新测试连接。"
    )


def test_tushare_provider_supports_cn_a_daily_bar_contract() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    provider = TushareProvider(token="test-token")

    assert provider.provider_code == "tushare"
    assert provider.provider_type == "primary"
    assert provider.supported_datasets == {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_daily_bars",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }


def test_tushare_provider_fetches_daily_bars_through_tushare_sdk_client() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    captured_queries: list[tuple[str, dict[str, object]]] = []

    class FakeProClient:
        def query(self, api_name: str, **params: object) -> dict[str, object]:
            captured_queries.append((api_name, params))
            return load_payload("daily.json")

    provider = TushareProvider(
        token="secret-token",
        pro_client=FakeProClient(),
    )

    bars = asyncio.run(
        provider.fetch_daily_bars(
            symbols=["600000.SH"],
            start=date(2026, 5, 14),
            end=date(2026, 5, 15),
        )
    )

    assert captured_queries == [
        (
            "daily",
            {
                "fields": "ts_code,trade_date,open,high,low,close,vol,amount",
                "ts_code": "600000.SH",
                "start_date": "20260514",
                "end_date": "20260515",
            },
        )
    ]
    assert bars[0].symbol == "600000.SH"
    assert bars[0].lineage["sdk"] == "tushare"


def test_tushare_provider_accepts_tushare_sdk_dataframe_payload() -> None:
    import pandas as pd

    from app.datahub.providers.tushare_provider import TushareProvider

    class FakeProClient:
        def query(self, api_name: str, **params: object) -> object:
            assert api_name == "daily"
            return pd.DataFrame(
                [
                    {
                        "ts_code": "600000.SH",
                        "trade_date": "20260514",
                        "open": 10.1,
                        "high": 10.8,
                        "low": 9.9,
                        "close": 10.5,
                        "vol": 1200000,
                        "amount": 12345678.9,
                    }
                ]
            )

    provider = TushareProvider(token="secret-token", pro_client=FakeProClient())

    bars = asyncio.run(
        provider.fetch_daily_bars(
            symbols=["600000.SH"],
            start=date(2026, 5, 14),
            end=date(2026, 5, 15),
        )
    )

    assert bars[0].symbol == "600000.SH"
    assert bars[0].close == Decimal("10.5")


def test_tushare_provider_fetches_ashare_master_datasets_through_tushare_sdk_client() -> None:
    from app.datahub.providers.tushare_provider import TushareProvider

    captured_api_names: list[str] = []

    class FakeProClient:
        def query(self, api_name: str, **params: object) -> dict[str, object]:
            captured_api_names.append(api_name)
            payload_by_api = {
                "stock_basic": load_payload("stock_basic.json"),
                "trade_cal": load_payload("trade_cal.json"),
                "adj_factor": load_payload("adj_factor.json"),
                "fina_indicator": load_payload("finance_basic.json"),
            }
            return payload_by_api[api_name]

    provider = TushareProvider(
        token="secret-token",
        pro_client=FakeProClient(),
    )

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

    assert captured_api_names == ["stock_basic", "trade_cal", "adj_factor", "fina_indicator"]
    assert instruments[0].symbol == "600000.SH"
    assert instruments[0].lineage["sdk"] == "tushare"
    assert calendars[0].trade_date == date(2026, 5, 14)
    assert factors[0].adj_factor == Decimal("1.2345")
    assert finance[0].eps == Decimal("0.42")


def test_tushare_provider_builds_from_env_settings(monkeypatch) -> None:
    from app.core.config import Settings
    from app.datahub.providers.tushare_provider import TushareProvider

    monkeypatch.setenv("TUSHARE_TOKEN", "env-token")
    monkeypatch.setenv("TUSHARE_BASE_URL", "https://example.test/tushare")

    provider = TushareProvider.from_settings(Settings())

    assert provider.token == "env-token"
    assert provider.base_url == "https://example.test/tushare"


def test_tushare_registry_client_uses_settings_token_for_default_env_name(monkeypatch) -> None:
    from app.core.config import Settings
    from app.datahub import registry
    from app.datahub.providers.tushare_provider import TushareProvider
    from app.models import DataProviderRecord

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.setattr(
        registry,
        "get_settings",
        lambda: Settings(
            tushare_token="settings-token",
            tushare_base_url="https://example.test/tushare",
        ),
    )
    provider_record = DataProviderRecord(
        code="tushare",
        name="TuShare Pro",
        provider_type="primary",
        config={"api_token_env": "TUSHARE_TOKEN"},
        is_active=True,
    )

    provider = registry.build_provider_client(provider_record)

    assert isinstance(provider, TushareProvider)
    assert provider.token == "settings-token"
    assert provider.base_url == "https://example.test/tushare"


def test_tushare_registry_client_prefers_dynamic_token_over_env(monkeypatch) -> None:
    from app.core.config import Settings
    from app.datahub import registry
    from app.datahub.providers.tushare_provider import TushareProvider
    from app.models import DataProviderRecord

    monkeypatch.setenv("TUSHARE_TOKEN", "env-token")
    monkeypatch.setattr(
        registry,
        "get_settings",
        lambda: Settings(
            tushare_token="settings-token",
            tushare_base_url="https://example.test/tushare",
        ),
    )
    provider_record = DataProviderRecord(
        code="tushare",
        name="TuShare Pro",
        provider_type="primary",
        config={"api_token": "dynamic-token", "api_token_env": "TUSHARE_TOKEN"},
        is_active=True,
    )

    provider = registry.build_provider_client(provider_record)

    assert isinstance(provider, TushareProvider)
    assert provider.token == "dynamic-token"


def test_tushare_default_config_initializes_dynamic_token_from_settings(monkeypatch) -> None:
    from app.api.v1 import data as data_api
    from app.core.config import Settings
    from app.datahub import registry

    monkeypatch.setattr(
        registry,
        "get_settings",
        lambda: Settings(tushare_token="settings-token"),
    )

    config = data_api.default_config_from_catalog("tushare")

    assert config["api_token"] == "settings-token"
    assert "api_token_env" not in config
