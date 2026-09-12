from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = (
    REPO_ROOT
    / "apps/api/tests/fixtures/wealth_os/representative_portfolio"
)
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "apps/api"))

class FixtureFxRateError(ValueError):
    pass


def _load_isolated_statement_service() -> ModuleType:
    # 当前宿主机基线缺少 pyarrow；本测试只验证 CSV 纯解析规则，因此用唯一模块名
    # 加载服务，并仅在加载期间隔离会拉起数据平台依赖的 FX/market provider。
    fx_rates_stub = ModuleType("app.services.fx_rates")
    fx_rates_stub.FxRateError = FixtureFxRateError  # type: ignore[attr-defined]
    fx_rates_stub.resolve_fx_rate_selection = (  # type: ignore[attr-defined]
        lambda *_args, **_kwargs: None
    )
    market_stub = ModuleType("app.services.market")
    market_stub.get_instrument_by_market_symbol = (  # type: ignore[attr-defined]
        lambda *_args, **_kwargs: None
    )
    stub_modules = {
        "app.services.fx_rates": fx_rates_stub,
        "app.services.market": market_stub,
    }
    missing = object()
    previous = {name: sys.modules.get(name, missing) for name in stub_modules}
    sys.modules.update(stub_modules)
    module_name = "_wealth_os_fixture_statement_service"
    source = REPO_ROOT / "apps/api/app/services/broker_statement_imports.py"
    spec = importlib.util.spec_from_file_location(module_name, source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        services_package = sys.modules.get("app.services")
        for name, old_value in previous.items():
            if old_value is missing:
                sys.modules.pop(name, None)
                if services_package is not None:
                    attribute = name.rsplit(".", 1)[-1]
                    if getattr(services_package, attribute, None) is stub_modules[name]:
                        delattr(services_package, attribute)
            else:
                sys.modules[name] = cast(ModuleType, old_value)
                if services_package is not None:
                    setattr(
                        services_package,
                        name.rsplit(".", 1)[-1],
                        old_value,
                    )
    return module

from verify_wealth_os_representative_portfolio_fixture import validate  # noqa: E402

statement_service = _load_isolated_statement_service()


def _json(name: str) -> dict[str, Any]:
    return json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))


def _install_parser_fakes(monkeypatch: pytest.MonkeyPatch) -> dict[tuple[str, str], Any]:
    initial = _json("initial-portfolio.json")
    instruments = {
        (item["market"], item["symbol"]): SimpleNamespace(
            id=item["id"],
            symbol=item["symbol"],
            market=SimpleNamespace(
                code=item["market"],
                currency=item["currency"],
            ),
        )
        for item in initial["instruments"]
    }

    def lookup_instrument(
        _db: object,
        market: str,
        symbol: str,
        *,
        as_of: object,
    ) -> object | None:
        del as_of
        return instruments.get((market, symbol))

    monkeypatch.setattr(
        statement_service,
        "get_instrument_by_market_symbol",
        lookup_instrument,
    )
    monkeypatch.setattr(
        statement_service,
        "resolve_fx_rate_selection",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        statement_service,
        "_match_corporate_action_entitlement",
        lambda *_args, **_kwargs: (
            SimpleNamespace(id="entitlement-cn-etf-div-001"),
            "explicit_entitlement_id",
        ),
    )
    return instruments


def _parse(
    relative: str,
    *,
    currency: str,
) -> statement_service.ParsedStatement:
    return statement_service._parse_statement(
        cast(Any, object()),
        account=cast(Any, SimpleNamespace(id="sample-account", currency=currency)),
        portfolio=cast(Any, SimpleNamespace(base_currency="CNY")),
        csv_content=(FIXTURE_ROOT / relative).read_text(encoding="utf-8"),
    )


def test_fixture_contract_is_complete_and_validation_is_read_only() -> None:
    before = {
        path.relative_to(FIXTURE_ROOT).as_posix(): path.read_bytes()
        for path in FIXTURE_ROOT.rglob("*")
        if path.is_file()
    }

    assert validate(FIXTURE_ROOT) == []
    assert validate(FIXTURE_ROOT) == []

    after = {
        path.relative_to(FIXTURE_ROOT).as_posix(): path.read_bytes()
        for path in FIXTURE_ROOT.rglob("*")
        if path.is_file()
    }
    assert after == before


def test_fixture_hash_drift_is_rejected(tmp_path: Path) -> None:
    copied = tmp_path / "representative_portfolio"
    shutil.copytree(FIXTURE_ROOT, copied)
    statement = copied / "statements/account-cny.csv"
    statement.write_text(statement.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    errors = validate(copied)

    assert "样本文件 hash 漂移：statements/account-cny.csv。" in errors


@pytest.mark.parametrize(
    "relative",
    [
        "statements/account-cny.csv",
        "statements/account-hkd.csv",
        "statements/account-usd.csv",
    ],
)
def test_representative_statements_match_frozen_normalized_results(
    monkeypatch: pytest.MonkeyPatch,
    relative: str,
) -> None:
    _install_parser_fakes(monkeypatch)
    expected = _json("expected-normalized.json")["statements"][relative]

    parsed = _parse(relative, currency=expected["currency"])

    assert parsed["has_blocking"] is False
    assert len(parsed["entries"]) == expected["row_count"]
    assert parsed["snapshot_count"] == expected["snapshot_count"]
    assert parsed["trade_count"] == expected["trade_count"]
    assert parsed["cash_flow_count"] == expected["cash_flow_count"]
    assert parsed["corporate_action_count"] == expected["corporate_action_count"]
    assert parsed["period_start"].isoformat() == expected["period_start"]
    assert parsed["period_end"].isoformat() == expected["period_end"]
    assert sorted({item["code"] for item in parsed["findings"]}) == expected[
        "expected_finding_codes"
    ]

    by_row = {item["row_number"]: item["normalized_data"] for item in parsed["entries"]}
    for assertion in expected["normalized_assertions"]:
        actual = by_row[assertion["row_number"]]
        assert {key: actual[key] for key in assertion["fields"]} == assertion["fields"]

    ending_quantities = {
        str(item["normalized_data"]["instrument_id"]): str(
            item["normalized_data"]["quantity"]
        )
        for item in parsed["entries"]
        if item["record_type"] == "position"
        and item["record_date"] == parsed["period_end"]
    }
    assert ending_quantities == expected["ending_quantities"]


@pytest.mark.parametrize(
    ("relative", "currency", "expected_codes", "expected_entry_count"),
    [
        (
            "anomalies/duplicate-row.csv",
            "CNY",
            ["duplicate_row", "invalid_daily_balance_count"],
            2,
        ),
        ("anomalies/unknown-instrument.csv", "CNY", ["instrument_not_found"], 2),
        ("anomalies/wrong-timezone.csv", "CNY", ["trade_date_mismatch"], 2),
        (
            "anomalies/unbalanced-cash.csv",
            "CNY",
            ["daily_cash_reconciliation_failed"],
            2,
        ),
        (
            "anomalies/unbalanced-quantity.csv",
            "CNY",
            ["daily_position_reconciliation_failed"],
            4,
        ),
        ("anomalies/partial-failure.csv", "CNY", ["instrument_not_found"], 3),
    ],
)
def test_anomaly_variants_fail_closed_with_stable_findings(
    monkeypatch: pytest.MonkeyPatch,
    relative: str,
    currency: str,
    expected_codes: list[str],
    expected_entry_count: int,
) -> None:
    _install_parser_fakes(monkeypatch)

    parsed = _parse(relative, currency=currency)

    assert parsed["has_blocking"] is True
    assert len(parsed["entries"]) == expected_entry_count
    assert sorted({str(item["code"]) for item in parsed["findings"]}) == expected_codes


def test_missing_columns_is_a_parse_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_parser_fakes(monkeypatch)

    with pytest.raises(
        statement_service.BrokerStatementImportError,
        match="CSV 缺少必填字段：currency",
    ):
        _parse("anomalies/missing-columns.csv", currency="CNY")


def test_missing_fx_evidence_blocks_import(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_parser_fakes(monkeypatch)

    def missing_fx(*_args: object, **_kwargs: object) -> None:
        raise statement_service.FxRateError("合成样本故意缺少汇率")

    monkeypatch.setattr(statement_service, "resolve_fx_rate_selection", missing_fx)

    parsed = _parse("anomalies/missing-fx-rate.csv", currency="HKD")

    assert parsed["has_blocking"] is True
    assert [item["code"] for item in parsed["findings"]] == ["fx_evidence_missing"]


def test_target_onboarding_parser_gap_is_explicit() -> None:
    gap = _json("expected-normalized.json")["target_parser_gap"]

    assert gap["status"] == "REFERENCE_OS_P01_P04"
    assert gap["current_parser_support"] == [
        "statements/account-cny.csv",
        "statements/account-hkd.csv",
        "statements/account-usd.csv",
    ]
    assert "documented opening lots" in gap["not_materialized_by_current_parser"]
