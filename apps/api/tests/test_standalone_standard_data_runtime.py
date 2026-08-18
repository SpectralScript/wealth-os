from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.application.data import (
    SourcePackageRegistration,
    SourcePackageRegistry,
)
from app.domain.data import ConnectorCode
from app.infrastructure.data.standard_data_composition import (
    open_standalone_standard_data,
)

CN_TIMEZONE = ZoneInfo("Asia/Shanghai")


def test_local_runtime_materializes_and_reuses_data_without_http_api(tmp_path: Path) -> None:
    class TuShareFixture:
        def __init__(self) -> None:
            self.calls = 0

        def daily(self, **_parameters: object) -> list[dict[str, object]]:
            self.calls += 1
            return [
                {
                    "ts_code": "000001.SZ",
                    "trade_date": "20260730",
                    "open": 10,
                    "high": 11,
                    "low": 9,
                    "close": 10.5,
                    "vol": 12,
                    "amount": 34,
                }
            ]

    fixture = TuShareFixture()
    packages = _tushare_registry(fixture)
    request = {
        "object_ids": ("000001.SZ",),
        "start": datetime(2026, 7, 1, tzinfo=CN_TIMEZONE),
        "end": datetime(2026, 8, 1, tzinfo=CN_TIMEZONE),
    }
    with open_standalone_standard_data(
        root=tmp_path,
        credentials={"tushare": {"access_token": "test-token"}},
        package_registry=packages,
    ) as runtime:
        first = runtime.standard_data.read("cn_a_daily_bars", **request)

    assert fixture.calls == 1
    assert first[0]["ts_code"] == "000001.SZ"
    assert first[0]["trade_date"] == date(2026, 7, 30)

    class OfflineTuShare:
        def daily(self, **_parameters: object) -> list[dict[str, object]]:
            raise AssertionError("stored_only 不应调用外部来源。")

    with open_standalone_standard_data(
        root=tmp_path,
        credentials={"tushare": {"access_token": "test-token"}},
        package_registry=_tushare_registry(OfflineTuShare()),
    ) as reopened:
        cached = reopened.standard_data.read(
            "cn_a_daily_bars",
            refresh="stored_only",
            **request,
        )

    assert cached == first


def _tushare_registry(client: object) -> SourcePackageRegistry:
    packages = SourcePackageRegistry()
    packages.register(
        SourcePackageRegistration(
            connector_code=ConnectorCode("tushare"),
            package_name="tushare-test",
            package_version="1",
            documentation_url="https://example.com/tushare",
            client_factory=lambda _credentials: client,
        )
    )
    packages.seal()
    return packages
